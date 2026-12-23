#!/usr/bin/env bash
# UX-R3 owner preview: opens the notebook on this machine with a throwaway farm service.
#
#   bash owner_preview.sh            a farm with three plots, synthetic readings, and three accounts
#   bash owner_preview.sh empty      no farm at all: the first visit, from setup onwards
#
# Open the address it prints. Ctrl+C removes everything it made.
#
# It creates its own empty allocation in a new temporary folder, so it never reads or writes an
# existing farm, database, schedule or browser session. Both services listen on 127.0.0.1 only.
# The password is made for this run, shown once and never saved. No device, pump or window exists.
#
# Needs: Node 22+, and a Python with this workspace's requirements.txt plus python-multipart.
# Optional: PYTHON=/path/to/python  FARM_PORT=8199  WEB_PORT=8198
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../../../../../../.." && pwd)
KIND=${1:-farm}; case "$KIND" in farm|empty) ;; *) echo "Use: owner_preview.sh [empty]"; exit 1;; esac
PYTHON=${PYTHON:-python3}; FARM_PORT=${FARM_PORT:-8199}; WEB_PORT=${WEB_PORT:-8198}
[ -d "$ROOT/user_web" ] || { echo "user_web was not found under $ROOT"; exit 1; }
for port in "$FARM_PORT" "$WEB_PORT"; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then echo "Port $port is already in use. Set FARM_PORT or WEB_PORT."; exit 1; fi
done

BOX=$(mktemp -d); chmod 700 "$BOX"; FARM_PID=; WEB_PID=
finish() { [ -z "$WEB_PID" ] || kill "$WEB_PID" 2>/dev/null || true; [ -z "$FARM_PID" ] || kill "$FARM_PID" 2>/dev/null || true; wait 2>/dev/null || true; rm -rf "$BOX"; }
trap finish EXIT; trap 'exit 130' INT TERM

secret() { "$PYTHON" -c "import secrets; print(secrets.token_hex($1))"; }
export PYTHONPATH="$ROOT" PYTHONDONTWRITEBYTECODE=1 TF_CPP_MIN_LOG_LEVEL=3
export AGRISENCE_G01_DB="$BOX/authority.sqlite3" AGRISENSE_DB_PATH="$BOX/agrisense_state.sqlite3"
export AGRISENSE_G02_ROOT="$BOX" AGRISENSE_G02_ENV=broker AGRISENSE_TENANT_ID=tenant-ux-r3-preview
AGRISENCE_G01_BOOTSTRAP_TOKEN=$(secret 24); AGRISENCE_TRUSTED_ADAPTER_TOKEN=$(secret 24); CP06_PASSWORD=$(secret 8)
export AGRISENCE_G01_BOOTSTRAP_TOKEN AGRISENCE_TRUSTED_ADAPTER_TOKEN CP06_PASSWORD CP06_OWNER=owner.preview

cd "$ROOT"
if [ "$KIND" = empty ]; then echo "Making one owner account, and no farm…"; SETUP="$HERE/../ux_r2/empty_farm.py"; else echo "Making a test farm…"; SETUP="$HERE/../cp05/cp06_bootstrap.py"; fi
"$PYTHON" "$SETUP" "$BOX" >"$BOX/setup.log" 2>&1 || { tail -20 "$BOX/setup.log"; exit 1; }
[ "$KIND" = empty ] || "$PYTHON" "$HERE/sample_farm.py" >>"$BOX/setup.log" 2>&1 || { tail -20 "$BOX/setup.log"; exit 1; }
"$PYTHON" -m uvicorn api.app:app --host 127.0.0.1 --port "$FARM_PORT" >"$BOX/farm.log" 2>&1 & FARM_PID=$!
for _ in $(seq 60); do (exec 3<>"/dev/tcp/127.0.0.1/$FARM_PORT") 2>/dev/null && break; kill -0 "$FARM_PID" 2>/dev/null || { tail -20 "$BOX/farm.log"; exit 1; }; sleep 1; done
[ "$KIND" = empty ] || "$PYTHON" scripts/ux_cp03/demo_feed.py --farm farm-a --plot plot-1 --base "http://127.0.0.1:$FARM_PORT" --hours 30 >"$BOX/feed.log" 2>&1 || { tail -5 "$BOX/feed.log"; exit 1; }

cd "$ROOT/user_web"
# The packages must be the ones in package-lock.json; an older install is replaced.
npm ls --all >/dev/null 2>&1 || npm ci
npm run build >"$BOX/build.log" 2>&1 || { tail -20 "$BOX/build.log"; exit 1; }
NOTEBOOK_UPSTREAM="http://127.0.0.1:$FARM_PORT" NOTEBOOK_HOST=127.0.0.1 NOTEBOOK_PORT="$WEB_PORT" node server/main.mjs >"$BOX/web.log" 2>&1 & WEB_PID=$!
sleep 2; kill -0 "$WEB_PID" 2>/dev/null || { tail -20 "$BOX/web.log"; exit 1; }

echo
echo "  Open      http://127.0.0.1:$WEB_PORT"
echo "  Username  $CP06_OWNER"
echo "  Password  $CP06_PASSWORD"
if [ "$KIND" = farm ]; then
  echo
  echo "  Same password:  viewer.house1 (may only look)   manager.farm (runs the farm)"
  echo "  Every reading is synthetic. Windows A and B of House 1 start as closed, and the farm lets them"
  echo "  move from $(date -d '+5 minutes' +%H:%M 2>/dev/null || echo 'five minutes from now'). See UX_R3_PACKET.md, \"What to click\"."
fi
echo "  Press Ctrl+C to stop and remove it."
wait "$WEB_PID"
