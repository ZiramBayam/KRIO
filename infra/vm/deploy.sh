#!/usr/bin/env bash
# Deploy KRIO on the VPS. Run as an admin user: ~krio/KRIO/infra/vm/deploy.sh [branch]
# Pulls the branch, updates the backend, migrates, rebuilds the dashboard,
# installs systemd units and the Caddy site, then restarts. Safe to run repeatedly.
set -euo pipefail
[ "$(id -u)" = 0 ] || exec sudo "$0" "$@"
as_krio() { runuser -u krio -- "$@"; }
cd /home/krio/KRIO

# Update the checkout first, then restart this script so the rest of the
# deploy always runs the version that was just pulled.
if [ -z "${KRIO_DEPLOY_PULLED:-}" ]; then
  as_krio git fetch --quiet origin
  as_krio git checkout --quiet "${1:-main}"
  as_krio git pull --quiet --ff-only
  KRIO_DEPLOY_PULLED=1 exec "$0" "$@"
fi
as_krio .venv/bin/pip install --quiet -r requirements.txt
as_krio bash -c 'set -a; . /etc/krio/krio.env; set +a; .venv/bin/python -m alembic -c services/ingest/alembic.ini upgrade head'
as_krio bash -c 'cd apps/web && npm ci --silent && npm run build --silent'
mkdir -p /var/www/krio
# Caddy runs as its own user, so the published files must be world-readable.
rsync -a --delete --chmod=D755,F644 apps/web/out/ /var/www/krio/

install -m 644 infra/vm/*.service infra/vm/*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --quiet krio-api krio-emulator
systemctl enable --quiet --now krio-backup.timer krio-partitions.timer
systemctl restart krio-api
health_url=http://127.0.0.1:8000/api/health
health_started=$SECONDS
for _ in $(seq 20); do curl -fsS --max-time 2 "$health_url" >/dev/null 2>&1 && break; sleep 1; done
health=$(curl -fsS --max-time 2 "$health_url")
echo "$health api ok"

freshness_status() {
  .venv/bin/python -c 'import json, sys; print(json.load(sys.stdin)["models"]["freshness"])' <<<"$1"
}
readiness=$(freshness_status "$health" 2>/dev/null || true)
while [ "$readiness" = "loading" ] && (( SECONDS - health_started < 120 )); do
  sleep 1
  remaining=$((120 - (SECONDS - health_started)))
  (( remaining > 0 )) || break
  if health=$(curl -fsS --max-time "$((remaining < 2 ? remaining : 2))" "$health_url" 2>/dev/null); then
    readiness=$(freshness_status "$health" 2>/dev/null || true)
  fi
done
if [ "$readiness" != "loaded" ]; then
  echo "WARNING: Fish freshness model is ${readiness:-unknown}. See docs/demo/runbook.md (Model kesegaran ikan)." >&2
fi
systemctl restart krio-emulator

# Caddy is shared with other sites on this VPS: validate before reloading.
host=$(set -a; . /etc/krio/krio.env; echo "${KRIO_HOST:-}")
if [ -n "$host" ]; then
  sed "s/^KRIO_HOST {/$host {/" infra/vm/krio.caddy > /etc/caddy/sites/krio.caddy
  if ! caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null; then
    rm -f /etc/caddy/sites/krio.caddy
    echo "Caddy config is invalid; KRIO site removed, other sites untouched" >&2
    exit 1
  fi
  systemctl reload caddy
  echo "caddy ok: https://$host"
else
  echo "KRIO_HOST is not set in /etc/krio/krio.env; Caddy site skipped"
fi
