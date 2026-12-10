#!/usr/bin/env bash
# Forced command for the model reviewer's SSH key (hermes, osaf-reviewer).
#
# authorized_keys entry, one line:
#   command="/opt/osaf/deploy/reviewer-gate.sh",restrict,from="100.113.196.10" ssh-ed25519 AAAA... osaf-reviewer@hermes
#
# `restrict` drops port, agent and X11 forwarding and the pty. Whatever the client
# asks to run arrives in SSH_ORIGINAL_COMMAND, and only these verbs pass.
# See backend/scripts/reviewer_gate.py for what each does.
set -euo pipefail

cd "${OSAF_DEPLOY_DIR:-/opt/osaf}"
verb="${SSH_ORIGINAL_COMMAND:-}"
client="${SSH_CLIENT:-local}"
logger -t osaf-reviewer-gate "verb=${verb:-<none>} from=${client%% *}"

gate() { exec docker compose exec -T backend python -m scripts.reviewer_gate "$@"; }

case "$verb" in
  export)        gate export ;;
  apply)         gate apply ;;
  apply-dry-run) gate apply --dry-run ;;
  *)
    echo "reviewer-gate: refused: ${verb:-<no command>}" >&2
    exit 64
    ;;
esac
