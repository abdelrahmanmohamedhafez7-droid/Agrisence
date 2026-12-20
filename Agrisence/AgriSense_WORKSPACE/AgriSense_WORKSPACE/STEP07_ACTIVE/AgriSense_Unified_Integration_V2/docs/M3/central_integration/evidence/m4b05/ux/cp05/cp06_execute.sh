#!/usr/bin/env bash
# CP06 — build the whole stack from zero on a clean Debian 12 host and prove it answers.
#
#   bash cp06_execute.sh /opt/agrisense-term1
#
# It stops after both processes answer /health and /, prints their PIDs, and leaves them running
# for the human walkthrough. It does not touch a browser, does not simulate anything, and does not
# enable any physical path.
set -euo pipefail

BASE="${1:-/opt/agrisense-term1}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../../../.." && pwd)"
PORT_FARM="${CP06_FARM_PORT:-8099}"
PORT_BFF="${CP06_BFF_PORT:-8098}"

say() { printf '\n== %s\n' "$*"; }

if [ "$(id -u)" -eq 0 ]; then
  echo "refusing to run as root: the notebook's Term-1 profile is an unprivileged user's" >&2
  exit 2
fi
if [ ! -f "$REPO/user_web/package.json" ]; then
  echo "not in the repository: $REPO does not hold user_web/package.json" >&2
  exit 2
fi
if [ -e "$BASE/alloc/authority.sqlite3" ]; then
  echo "refusing: $BASE already holds a farm database. CP06 is a run from zero." >&2
  echo "         move it aside deliberately if that is really what you want." >&2
  exit 2
fi

say "base $BASE"
install -d -m 700 "$BASE" "$BASE/alloc" "$BASE/logs"

say "python environment"
python3 -m venv "$BASE/venv"
"$BASE/venv/bin/python" -m pip install --quiet --upgrade pip
if [ -n "${CP06_REQUIREMENTS:-}" ]; then
  # A lighter install is allowed only when it is named out loud, and it must still be a real one.
  "$BASE/venv/bin/python" -m pip install --quiet -r "$REPO/$CP06_REQUIREMENTS"
else
  # The disease runtime needs its torch wheels before requirements.txt resolves; see the comment
  # at the head of requirements-unified.txt. This is a large install (several GB) by design: the
  # notebook is not a mock of the stack, it is a client of it.
  "$BASE/venv/bin/python" -m pip install --quiet -r "$REPO/requirements.txt"
  "$BASE/venv/bin/python" -m pip install --quiet -r "$REPO/requirements-unified.txt" --no-deps
  "$BASE/venv/bin/python" -m pip install --quiet "python-multipart>=0.0.20,<1" "Pillow>=12,<14"
fi

say "notebook bundle"
(cd "$REPO/user_web" && npm ci --silent && npm run build --silent)

say "the farm's authority, through its own routes"
export PYTHONPATH="$REPO"
export AGRISENCE_G01_DB="$BASE/alloc/authority.sqlite3"
export AGRISENSE_DB_PATH="$BASE/alloc/agrisense_state.sqlite3"
export AGRISENSE_G02_ROOT="$BASE/alloc"
export AGRISENSE_G02_ENV=broker
export AGRISENSE_TENANT_ID="tenant-cp06"
export AGRISENCE_G01_BOOTSTRAP_TOKEN="cp06-bootstrap-once"
export AGRISENCE_NOTEBOOK_SESSION_SECRET="$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')"
export AGRISENCE_TRUSTED_ADAPTER_TOKEN="$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))')"
(cd "$REPO" && "$BASE/venv/bin/python" \
  docs/M3/central_integration/evidence/m4b05/ux/cp05/cp06_bootstrap.py "$BASE/alloc")

say "the farm"
(cd "$REPO" && nohup "$BASE/venv/bin/python" -m uvicorn api.app:app \
  --host 127.0.0.1 --port "$PORT_FARM" >"$BASE/logs/farm.log" 2>&1 &)
FARM_PID=$!

say "the notebook's BFF"
(cd "$REPO/user_web" && NOTEBOOK_UPSTREAM="http://127.0.0.1:$PORT_FARM" \
  NOTEBOOK_PORT="$PORT_BFF" nohup node server/main.mjs >"$BASE/logs/bff.log" 2>&1 &)
BFF_PID=$!

say "prove both answer"
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$PORT_FARM/health" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS "http://127.0.0.1:$PORT_FARM/health" | head -c 400; echo
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$PORT_BFF/" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS -o /dev/null -w 'bff / -> %{http_code}\n' "http://127.0.0.1:$PORT_BFF/"

say "running"
printf 'farm pid %s · http://127.0.0.1:%s\nbff  pid %s · http://127.0.0.1:%s\n' \
  "$FARM_PID" "$PORT_FARM" "$BFF_PID" "$PORT_BFF"
printf 'logs: %s/logs/farm.log, %s/logs/bff.log\n' "$BASE" "$BASE"
printf 'sign in as owner.cp06 / cp06-owner-password (change it first on a real host)\n'
printf 'nothing is enabled: TERM1_ACCEPTED=FALSE GATE_SW_ACCEPTED=FALSE GATE_FULL_ACCEPTED=FALSE PHYSICAL_ENABLEMENT=FALSE\n'
