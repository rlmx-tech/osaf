"""Review the live OSAF queue and act on it. Runs hourly on hermes.

    python3 -m osaf_reviewer.live [--dry-run] [--max-judge N]

One run:
  1. Asks the VPS gate for the queue and the incident record (`export`).
  2. Judges each candidate it has not judged before: OSAF matches, web search,
     model verdict, then policy.action_for turns the verdict into an action.
  3. Sends every decision still open to the gate (`apply`), which rejects,
     escalates, or publishes if the auto-publisher's rule also passes.
  4. Records what the gate did.

State lives in two append-only files. verdicts.jsonl holds each judgement, keyed
by candidate and observation, so nothing is judged twice. outcomes.jsonl holds
what the gate did; a decision with a final outcome is never sent again. A
candidate that gains a newer observation is judged afresh.

The gate is reached over SSH with a key that can only run the gate, so this
process never holds a shell on the VPS.
"""

import argparse
import json
import logging
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from osaf_reviewer import records, websearch
from osaf_reviewer.backtest import (
    DEFAULT_OLLAMA,
    DEFAULT_SEARXNG,
    JUDGE_WORKERS,
    match_dict,
    parse_rows,
)
from osaf_reviewer.judge import (
    DUPLICATE,
    NEW,
    RETROSPECTIVE,
    ModelClient,
    Verdict,
    judge,
)
from osaf_reviewer.policy import ESCALATE, action_for

log = logging.getLogger("osaf_reviewer.live")

DEFAULT_HOST = "100.85.38.39"
DEFAULT_KEY = Path.home() / ".ssh" / "osaf_reviewer"
DEFAULT_STATE = Path.home() / "osaf-reviewer" / "state"
DEFAULT_ENV_FILE = Path.home() / ".hermes" / ".env"
# Judging is the slow, paid part. A first run over a backlog spreads across hours.
DEFAULT_MAX_JUDGE = 40
GATE_TIMEOUT_S = 600

# Gate outcomes after which a decision is never resent. Deferred, stale and failed
# are retried; stale by judging the newer observation. Held is final on purpose:
# the gate defers the holds that clear by themselves, so a held candidate needs a
# person. A systemd oneshot never overlaps itself, so no lock file is needed.
FINAL = frozenset({"published", "rejected", "escalated", "held", "already_reviewed"})

GateRunner = Callable[[str, str], str]


def read_env_key(path: Path, name: str) -> str:
    """One value from a KEY=VALUE env file, without loading or echoing the rest."""
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return ""
    for line in lines:
        line = line.strip()
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, sep, value = line.partition("=")
        if sep and key.strip() == name:
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            return value
    return ""


def ssh_gate(host: str, key: Path) -> GateRunner:
    if not host or host.startswith("-"):
        raise ValueError(f"refusing host {host!r}")

    def run(verb: str, stdin: str = "") -> str:
        cmd = [
            "ssh", "-i", str(key), "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
            "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=20", f"root@{host}", verb,
        ]
        proc = subprocess.run(
            cmd, input=stdin, capture_output=True, text=True, timeout=GATE_TIMEOUT_S, check=False
        )
        if proc.returncode != 0:
            raise RuntimeError(f"gate {verb} exited {proc.returncode}: {proc.stderr.strip()[:500]}")
        return proc.stdout
    return run


def _key(cid: str, oid: str) -> tuple[str, str]:
    return (cid, oid)


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


_WRITE_LOCK = Lock()


def _append(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    text = "".join(json.dumps(r) + "\n" for r in rows)
    with _WRITE_LOCK, path.open("a") as fh:
        fh.write(text)


def note_for(verdict: dict, action: str, model: str, event_type: str) -> str:
    """The review note a person reads on the candidate and in the audit trail."""
    what = verdict["verdict"]
    if what == DUPLICATE and verdict.get("matched_case"):
        what = f"duplicate of {verdict['matched_case']}"
    elif what == RETROSPECTIVE and verdict.get("event_date"):
        what = f"retrospective (event {verdict['event_date']})"
    elif what == NEW and event_type == "sighting":
        what = "new sighting, " + (
            "beach closure or warning reported" if verdict.get("closure_or_warning") is True
            else "no closure or warning, below the bar for sightings"
        )
    parts = [f"Reviewer ({model}): {what}.", verdict.get("reason") or ""]
    if verdict.get("downgraded"):
        parts.append(f"[{verdict['downgraded']}]")
    if action == ESCALATE:
        parts.append("Needs a person.")
    return " ".join(p for p in parts if p).strip()


def decide(cand: dict, verdict: dict, model: str) -> dict:
    obs = cand["observation"]
    event_type = obs.get("event_type") or "attack"
    action = action_for(
        verdict["verdict"], obs["payload"], event_type=event_type,
        closure_or_warning=verdict.get("closure_or_warning") is True,
    )
    return {
        "candidate_id": cand["id"], "observation_id": obs["id"], "action": action,
        "note": note_for(verdict, action, model, event_type),
    }


def judge_one(client: ModelClient, searxng: str, cand: dict, incidents: list[records.Incident]) -> Verdict:
    payload = cand["observation"]["payload"]
    matches = [match_dict(m) for m in records.related_incidents(payload, incidents, as_of=None)]
    hits = websearch.gather(searxng, payload, cand["source"].get("title"))
    return judge(client, cand, matches, hits)


def run_once(
    gate: GateRunner,
    judge_fn: Callable[[dict, list[records.Incident]], Verdict],
    *,
    state: Path,
    model: str,
    dry_run: bool = False,
    max_judge: int = DEFAULT_MAX_JUDGE,
    workers: int = JUDGE_WORKERS,
) -> Counter:
    """One pass over the queue. Returns a count of what happened, for the log."""
    state.mkdir(parents=True, exist_ok=True)
    verdicts_path, outcomes_path = state / "verdicts.jsonl", state / "outcomes.jsonl"
    tally: Counter = Counter()

    candidates, incidents = parse_rows(gate("export", "").splitlines())
    tally["queue"] = len(candidates)
    final = {
        _key(o["candidate_id"], o["observation_id"])
        for o in _read_jsonl(outcomes_path) if o["outcome"] in FINAL
    }
    verdicts = {_key(v["candidate_id"], v["observation_id"]): v for v in _read_jsonl(verdicts_path)}
    open_ = [c for c in candidates if _key(c["id"], c["observation"]["id"]) not in final]
    unjudged = [c for c in open_ if _key(c["id"], c["observation"]["id"]) not in verdicts]
    tally["already_decided"] = len(candidates) - len(open_)
    tally["left_for_next_run"] = max(len(unjudged) - max_judge, 0)

    lock = Lock()

    def work(cand: dict) -> None:
        v = judge_fn(cand, incidents)
        row = {
            "candidate_id": cand["id"], "observation_id": cand["observation"]["id"],
            "judged_at": datetime.now(UTC).isoformat(), "model": model, **asdict(v),
        }
        _append(verdicts_path, [row])
        with lock:
            verdicts[_key(cand["id"], cand["observation"]["id"])] = row

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(work, c): c["id"] for c in unjudged[:max_judge]}
        for fut in as_completed(futures):
            try:
                fut.result()
                tally["judged"] += 1
            except Exception as exc:  # noqa: BLE001 - one bad candidate must not stop the run
                tally["judge_failed"] += 1
                log.error("judging %s failed: %s", futures[fut][:8], exc)

    decisions = [
        decide(c, verdicts[k], verdicts[k].get("model", model))
        for c in open_ if (k := _key(c["id"], c["observation"]["id"])) in verdicts
    ]
    for d in decisions:
        tally[f"decided_{d['action']}"] += 1
    if not decisions:
        return tally

    verb = "apply-dry-run" if dry_run else "apply"
    reply = gate(verb, "".join(json.dumps(d) + "\n" for d in decisions))
    outcomes = [json.loads(line) for line in reply.splitlines() if line.strip()]
    now = datetime.now(UTC).isoformat()
    for o in outcomes:
        tally[o["outcome"]] += 1
        level = logging.INFO if o["outcome"] in FINAL or o["outcome"] == "deferred" else logging.WARNING
        log.log(level, "%s %s %s %s", o["outcome"], o["candidate_id"][:8], o.get("case_number") or "", o.get("detail") or "")
    if not dry_run:
        _append(outcomes_path, [{**o, "at": now} for o in outcomes if o["candidate_id"]])
    return tally


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser(prog="osaf_reviewer.live", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dry-run", action="store_true", help="judge and ask the gate what it would do; change nothing")
    p.add_argument("--max-judge", type=int, default=DEFAULT_MAX_JUDGE)
    p.add_argument("--host", default=DEFAULT_HOST)
    p.add_argument("--ssh-key", type=Path, default=DEFAULT_KEY)
    p.add_argument("--state", type=Path, default=DEFAULT_STATE)
    p.add_argument("--env-file", type=Path, default=DEFAULT_ENV_FILE)
    p.add_argument("--searxng", default=DEFAULT_SEARXNG)
    p.add_argument("--ollama", default=DEFAULT_OLLAMA)
    p.add_argument("--model", default="glm-5.4")
    p.add_argument("--workers", type=int, default=JUDGE_WORKERS)
    args = p.parse_args(argv)

    api_key = os.environ.get("OLLAMA_API_KEY", "").strip() or read_env_key(args.env_file, "OLLAMA_API_KEY")
    if not api_key:
        log.error("no OLLAMA_API_KEY in the environment or %s", args.env_file)
        return 2
    client = ModelClient(args.ollama, api_key, args.model)

    try:
        tally = run_once(
            ssh_gate(args.host, args.ssh_key),
            lambda cand, incidents: judge_one(client, args.searxng, cand, incidents),
            state=args.state, model=args.model, dry_run=args.dry_run,
            max_judge=args.max_judge, workers=args.workers,
        )
    except (RuntimeError, subprocess.TimeoutExpired, ValueError) as exc:
        log.error("run failed: %s", exc)
        return 1
    log.info("run done%s: %s", " (dry run)" if args.dry_run else "", dict(sorted(tally.items())))
    return 1 if tally["judge_failed"] or tally["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
