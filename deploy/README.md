# Deploying OSAF

`deploy.sh` deploys the Docker Compose stack behind a reverse proxy that already
terminates TLS. It clones or fast-forwards the checkout, builds, starts the stack,
runs the Alembic migrations and finishes with a health check through nginx.

```bash
OSAF_REPOSITORY_URL=git@github.com:rlmx-tech/osaf.git ./deploy/deploy.sh
```

| Variable | Default | Purpose |
|---|---|---|
| `OSAF_REPOSITORY_URL` | required | Git remote to clone from |
| `OSAF_DEPLOY_DIR` | `$HOME/projects/osaf` | Checkout and Compose project directory |
| `OSAF_BIND_ADDRESS` | `127.0.0.1` | Address the final health check calls |
| `OSAF_BIND_PORT` | `80` | Port the final health check calls |

The checkout needs a `.env` built from `deploy/.env.example` (the script refuses to run
without one and sets it to mode 600).

The script restarts nginx after every rebuild. nginx resolves the backend's
container IP once at startup, so after a rebuild it keeps proxying to the old
address and every request returns 502 while the stack still reports healthy.

`monitor/` holds the external site monitor that runs every 15 minutes on the
production host. See [monitor/README.md](monitor/README.md).

## Model reviewer gate

The candidate reviewer runs hourly on hermes (`reviewer/`, units in
`reviewer/deploy/`) and reaches production through one SSH key. That key's
`authorized_keys` entry forces `deploy/reviewer-gate.sh`, so the key can run the
gate's three verbs (`export`, `apply`, `apply-dry-run`) and nothing else:

```
command="/opt/osaf/deploy/reviewer-gate.sh",restrict,from="100.113.196.10" ssh-ed25519 AAAA... osaf-reviewer@hermes
```

The gate acts as the `osaf-reviewer` service account (create it with
`python -m scripts.create_auto_publisher`). It rejects on the reviewer's verdict,
and publishes only what also passes the auto-publisher's rule. The old
`osaf-autopublish.timer` is disabled; the gate replaced it. To stop publishing,
deactivate `auto-publisher`. To stop the reviewer acting at all, deactivate
`osaf-reviewer` or remove the key line.
