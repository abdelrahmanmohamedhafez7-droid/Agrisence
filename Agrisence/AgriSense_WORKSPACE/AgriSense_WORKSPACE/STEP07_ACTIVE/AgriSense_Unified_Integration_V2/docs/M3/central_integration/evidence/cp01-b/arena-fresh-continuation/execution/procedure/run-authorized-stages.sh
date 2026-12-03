#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
W=$ATTEMPT_ROOT
unset AGRISENSE_DB_PATH AGRISENCE_DB_PATH
export R2_ATTEMPT_NONCE="$(cat "$W/orchestration/attempt-nonce.txt")"
export CP01B_APPLICATION_AUTHORITY_NONCE="$(cat "$W/orchestration/fresh-execution-authority.nonce")"
python3 "$W/orchestration/assert-fresh-execution-authority.py" > "$W/gates/just-in-time-authority-pass.log" 2>&1
cat "$W/gates/just-in-time-authority-pass.log"
export CENTRAL_CP01_B_R2_AUTHORIZED=APPLICATION_CAPABLE_EXECUTION_APPROVED
export CENTRAL_CP01_B_AUTHORIZED=APPLICATION_CAPABLE_EXECUTION_APPROVED
export PYTHONDONTWRITEBYTECODE=1
set +e
bash "$W/orchestration/r2_application_stages.sh" > "$W/evidence/application-stages-enclosing.log" 2>&1
rc=$?
printf '%s\n' "$rc" > "$W/evidence/application-stages-enclosing.exit"
set -e
printf 'APPLICATION_STAGES_ENCLOSING_EXIT=%s\n' "$rc"
exit "$rc"
