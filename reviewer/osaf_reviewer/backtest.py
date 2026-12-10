"""Replay past human decisions through the reviewer and count the disagreements.

    python3 -m osaf_reviewer.backtest evidence --data data/backtest.jsonl
    python3 -m osaf_reviewer.backtest judge    --data data/backtest.jsonl --model glm-5.4
    python3 -m osaf_reviewer.backtest score    --data data/backtest.jsonl --model glm-5.4

Evidence is gathered once and cached, so every model is judged on identical search
results. Judging is resumable: verdicts already written are skipped on a rerun.

Nothing here writes to OSAF.
"""

import argparse
import json
import logging
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path
from threading import Lock
from typing import Any

from osaf_reviewer import records, websearch
from osaf_reviewer.judge import ModelClient, judge
from osaf_reviewer.policy import ESCALATE, PUBLISH, REJECT, action_for

log = logging.getLogger("osaf_reviewer.backtest")

DEFAULT_SEARXNG = "https://search.home.rlmx.tech"
DEFAULT_OLLAMA = "https://ollama.com"
JUDGE_WORKERS = 4
HUMAN_ACTION = {"published": PUBLISH, "rejected": REJECT}


def parse_rows(lines: list[str]) -> tuple[list[dict], list[records.Incident]]:
    """Candidates and incidents from JSON lines, as the export SQL or the gate writes them."""
    rows = [json.loads(line) for line in lines if line.strip()]
    candidates = [r for r in rows if r["kind"] == "candidate"]
    incidents = [records.incident_from_row(r) for r in rows if r["kind"] == "incident"]
    return candidates, incidents


def load(path: Path) -> tuple[list[dict], list[records.Incident]]:
    return parse_rows(path.read_text().splitlines())


def _evidence_path(root: Path, cid: str) -> Path:
    return root / "evidence" / f"{cid}.json"


def match_dict(m: records.Match) -> dict:
    inc = asdict(m.incident)
    inc["incident_date"] = str(inc["incident_date"]) if inc["incident_date"] else None
    inc["submitted_at"] = str(inc["submitted_at"]) if inc["submitted_at"] else None
    return {"incident": inc, "reason": m.reason, "days_apart": m.days_apart, "km_apart": m.km_apart}


def cmd_evidence(args: argparse.Namespace) -> int:
    candidates, incidents = load(args.data)
    root = args.data.parent
    (root / "evidence").mkdir(exist_ok=True)
    todo = [c for c in candidates if not _evidence_path(root, c["id"]).exists()][: args.limit]
    for n, cand in enumerate(todo, 1):
        payload = cand["observation"]["payload"]
        matches = records.related_incidents(
            payload, incidents,
            as_of=records.parse_datetime(cand["reviewed_at"]),
            exclude_id=cand.get("canonical_incident_id"),
        )
        hits = websearch.gather(args.searxng, payload, cand["source"].get("title"))
        evidence = {"matches": [match_dict(m) for m in matches], "hits": hits}
        _evidence_path(root, cand["id"]).write_text(json.dumps(evidence))
        log.info("evidence %d/%d %s: %d incidents, %d web hits", n, len(todo), cand["id"][:8], len(matches), len(hits))
    return 0


def _verdicts_path(root: Path, model: str) -> Path:
    return root / f"verdicts-{model.replace('/', '_').replace(':', '_')}.jsonl"


def _done_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(line)["id"] for line in path.read_text().splitlines() if line.strip()}


def cmd_judge(args: argparse.Namespace) -> int:
    api_key = os.environ.get("OLLAMA_API_KEY", "").strip()
    if not api_key:
        log.error("OLLAMA_API_KEY is not set")
        return 2
    client = ModelClient(args.ollama, api_key, args.model)
    candidates, _ = load(args.data)
    root = args.data.parent
    out = _verdicts_path(root, args.model)
    done = _done_ids(out)
    todo = [
        c for c in candidates
        if c["id"] not in done and _evidence_path(root, c["id"]).exists()
    ][: args.limit]
    lock = Lock()

    def run(cand: dict) -> str:
        ev = json.loads(_evidence_path(root, cand["id"]).read_text())
        v = judge(client, cand, ev["matches"], ev["hits"])
        with lock, out.open("a") as fh:
            fh.write(json.dumps({"id": cand["id"], **asdict(v)}) + "\n")
        return v.verdict

    failures = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(run, c): c["id"] for c in todo}
        for n, fut in enumerate(as_completed(futures), 1):
            try:
                log.info("judged %d/%d %s: %s", n, len(todo), futures[fut][:8], fut.result())
            except Exception as exc:  # noqa: BLE001 - one bad call must not stop the run; a rerun retries it
                failures += 1
                log.error("judge failed for %s: %s", futures[fut][:8], exc)
    return 1 if failures else 0


def score(candidates: list[dict], verdicts: dict[str, dict]) -> dict[str, Any]:
    """Compare reviewer actions with the human's, split the ways that matter."""
    rows: list[dict[str, Any]] = []
    for c in candidates:
        v = verdicts.get(c["id"])
        if v is None:
            continue
        payload = c["observation"]["payload"]
        rows.append({
            "cand": c, "verdict": v, "human": HUMAN_ACTION[c["status"]],
            "reviewer": action_for(
                v["verdict"], payload,
                event_type=c["observation"].get("event_type") or "attack",
                closure_or_warning=v.get("closure_or_warning") is True,
            ),
            "fatal": payload.get("fatal") is True,
        })
    decided = [r for r in rows if r["reviewer"] != ESCALATE]
    return {
        "rows": rows,
        "total": len(rows),
        "confusion": Counter((r["human"], r["reviewer"]) for r in rows),
        "verdicts": Counter(r["verdict"]["verdict"] for r in rows),
        "downgrades": Counter(r["verdict"]["downgraded"] for r in rows if r["verdict"]["downgraded"]),
        "agree": sum(r["human"] == r["reviewer"] for r in decided),
        "decided": len(decided),
        "false_publish": [r for r in rows if r["reviewer"] == PUBLISH and r["human"] == REJECT],
        "false_reject": [r for r in rows if r["reviewer"] == REJECT and r["human"] == PUBLISH],
    }


def _line(r: dict) -> str:
    c, v = r["cand"], r["verdict"]
    note = (c.get("review_notes") or "").replace("\n", " ")[:120]
    return (
        f"- **{v['verdict']}**{' (fatal)' if r['fatal'] else ''} — {c['source'].get('title')}\n"
        f"  {c['source'].get('url')}\n"
        f"  Reviewer: {v['reason']}\n"
        f"  Your note: {note or '(none)'}"
    )


def pct(a: int, b: int) -> str:
    return f"{100 * a / b:.0f}%" if b else "n/a"


def _lines(rows: list[dict]) -> list[str]:
    return [_line(r) for r in rows] or ["(none)"]


def render(model: str, s: dict[str, Any]) -> str:
    conf = s["confusion"]
    lines = [
        f"# Reviewer backtest: {model}", "",
        f"{s['total']} human decisions replayed.", "",
        "| You \\ Reviewer | publish | reject | escalate |", "|---|---|---|---|",
        *(f"| {h} | {conf[(h, PUBLISH)]} | {conf[(h, REJECT)]} | {conf[(h, ESCALATE)]} |" for h in (PUBLISH, REJECT)),
        "",
        f"- Handled without you: {s['decided']} of {s['total']} ({pct(s['decided'], s['total'])})",
        f"- Agreement on those: {s['agree']} of {s['decided']} ({pct(s['agree'], s['decided'])})",
        f"- **Would have published what you rejected: {len(s['false_publish'])}**",
        f"- Would have rejected what you published: {len(s['false_reject'])}",
        f"- Verdicts: {dict(s['verdicts'])}",
        f"- Downgraded to unsure by validation: {dict(s['downgrades']) or 'none'}", "",
        "## Would have published, you rejected", *_lines(s["false_publish"]), "",
        "## Would have rejected, you published", *_lines(s["false_reject"]),
    ]
    return "\n".join(lines) + "\n"


def cmd_score(args: argparse.Namespace) -> int:
    candidates, _ = load(args.data)
    path = _verdicts_path(args.data.parent, args.model)
    verdicts = {}
    for line in path.read_text().splitlines():
        if line.strip():
            v = json.loads(line)
            verdicts[v["id"]] = v
    report = render(args.model, score(candidates, verdicts))
    out = path.with_name(path.stem.replace("verdicts-", "report-") + ".md")
    out.write_text(report)
    print(report)
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser(prog="osaf_reviewer.backtest")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("evidence", "judge", "score"):
        sp = sub.add_parser(name)
        sp.add_argument("--data", type=Path, required=True)
        sp.add_argument("--limit", type=int, default=None)
        sp.add_argument("--searxng", default=DEFAULT_SEARXNG)
        sp.add_argument("--ollama", default=DEFAULT_OLLAMA)
        sp.add_argument("--model", default="glm-5.4")
        sp.add_argument("--workers", type=int, default=JUDGE_WORKERS)
    args = p.parse_args(argv)
    return {"evidence": cmd_evidence, "judge": cmd_judge, "score": cmd_score}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
