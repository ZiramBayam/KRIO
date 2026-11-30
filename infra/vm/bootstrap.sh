#!/usr/bin/env bash
# One-time setup of KRIO on a shared Ubuntu VPS. Run as an admin with sudo:
#   curl -fsSL https://raw.githubusercontent.com/ZiramBayam/KRIO/main/infra/vm/bootstrap.sh | sudo bash
# or copy the file and run: sudo bash bootstrap.sh
# Creates the krio user, PostgreSQL database, secrets in /etc/krio/krio.env and
# the repository checkout, then hands over to deploy.sh. Existing secrets are
# never overwritten, and secret values are never printed.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo" >&2; exit 1; }
REPO=${KRIO_REPO:-https://github.com/ZiramBayam/KRIO.git}
BRANCH=${1:-main}

apt-get update -qq
DEBIAN_FRONTEND=noninteractive # libgomp1: OpenMP runtime that LightGBM (anomaly detection) loads at import.
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq postgresql rsync python3-venv libgomp1 >/dev/null
id krio >/dev/null 2>&1 || useradd --create-home --shell /bin/bash krio

secret() { python3 -c 'import secrets; print(secrets.token_urlsafe(48))'; }
install -d -m 750 -o root -g krio /etc/krio
install -d -m 700 -o krio -g krio /var/backups/krio
if [ ! -f /etc/krio/krio.env ]; then
  db_password=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
  (umask 027; cat > /etc/krio/krio.env <<ENV
DATABASE_URL=postgresql://krio_app:${db_password}@127.0.0.1:5432/krio
JWT_SECRET_KEY=$(secret)
KRIO_DEVICE_SECRET=$(secret)
KRIO_DEMO_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_urlsafe(12))')
KRIO_CORS_ORIGINS=
# Public hostname served by Caddy, for example krio.example.com
KRIO_HOST=
ENV
  )
  chown root:krio /etc/krio/krio.env
  chmod 640 /etc/krio/krio.env
  runuser -u postgres -- psql -v ON_ERROR_STOP=1 -q <<SQL
CREATE ROLE krio_app LOGIN PASSWORD '${db_password}';
CREATE DATABASE krio OWNER krio_app;
SQL
  unset db_password
  echo "created /etc/krio/krio.env and database krio"
fi

if [ ! -d /home/krio/KRIO/.git ]; then
  runuser -u krio -- git clone --quiet --branch "$BRANCH" "$REPO" /home/krio/KRIO
fi
[ -x /home/krio/KRIO/.venv/bin/python ] || runuser -u krio -- python3 -m venv /home/krio/KRIO/.venv

# Caddy on this VPS serves other sites too; KRIO only adds a file under sites/.
mkdir -p /etc/caddy/sites
if ! grep -q '^import /etc/caddy/sites/\*.caddy' /etc/caddy/Caddyfile; then
  cp /etc/caddy/Caddyfile "/etc/caddy/Caddyfile.before-krio-$(date -u +%Y%m%dT%H%M%SZ)"
  printf '\nimport /etc/caddy/sites/*.caddy\n' >> /etc/caddy/Caddyfile
fi

/home/krio/KRIO/infra/vm/deploy.sh "$BRANCH"

# Seed demo data once, using the generated demo password.
if [ "$(runuser -u krio -- bash -c 'set -a; . /etc/krio/krio.env; psql "$DATABASE_URL" -tAc "SELECT count(*) FROM tenants"')" = 0 ]; then
  runuser -u krio -- bash -c 'cd /home/krio/KRIO; set -a; . /etc/krio/krio.env; set +a; .venv/bin/python -m scripts.seed'
fi
echo "bootstrap done. Set KRIO_HOST in /etc/krio/krio.env, point DNS at this server, then run deploy.sh again."
