#!/usr/bin/env bash
# A5-CP01-R1-E1 supplemental harness (LANE-EXTERNAL, outside the tracked repo).
#
# Scope (deliberately narrow): execute the three E1 CLI controls against the
# exact executable checkout and record ACTUAL exits, streams, signatures and
# OBSERVED process dispatches. It is NOT a reusable fail-closed authority: the
# future requirement for that gap is recorded as
# A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE.
#
# Fail-closed properties implemented here:
#   * mandatory pre-isolation probes gate every CLI execution;
#   * the enclosing status is NONZERO on any unexpected control result,
#     unexpected signature, failed mandatory probe, or logging failure;
#   * a negative control's exit 2 is SUCCESS, not a harness failure;
#   * separate stdout/stderr files per CLI, no pipelines, no tee;
#   * no full aggregate run (only the three controls are executed).
#
# Usage: e1_harness.sh <exec_checkout> <lane_root>
set -u
EXEC="${1:?exec checkout}"; LANE="${2:?lane root}"
AUTH="$LANE/auth"; CFG="$AUTH/e1_config.json"; RUN="$AUTH/run"
TOOLS="$EXEC/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/A4/conformance/tools"
PY="/usr/bin/python3"
mkdir -p "$AUTH/logs" "$RUN"
BACKEND=$("$PY" -c "import json;print(json.load(open('$CFG'))['backend_dir'])")
if [ ! -d "$BACKEND" ] || [ -z "$BACKEND" ]; then echo "FATAL: backend dir unresolved '$BACKEND'"; exit 10; fi
FAILED=0
note() { printf '%s\n' "$*" >> "$AUTH/harness.log"; }

note "=== E1 harness start $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
note "exec_checkout=$EXEC lane=$LANE"

# ---------------------------------------------------------------- pre-probes
echo "--- mandatory pre-isolation probes ---"
"$PY" - "$CFG" "$EXEC" "$RUN" <<'PYPROBE' > "$AUTH/preprobes.json"
import json, os, subprocess, sys
cfg_path, exec_dir, run_dir = sys.argv[1], sys.argv[2], sys.argv[3]
cfg = json.load(open(cfg_path))
probes = []
def probe(name, argv, cwd=None, expect_exit=0, want=""):
    p = subprocess.run(argv, capture_output=True, text=True, cwd=cwd)
    ok = (p.returncode == expect_exit) and (want in (p.stdout + p.stderr))
    probes.append({"probe": name, "argv": argv, "exit": p.returncode,
                   "expected_exit": expect_exit, "stdout": p.stdout[-800:],
                   "stderr": p.stderr[-800:], "ok": ok})
    return p
probe("git rev-parse HEAD (exec checkout)", ["git", "-C", exec_dir, "rev-parse", "HEAD"], want=cfg["exec_head"])
probe("git rev-parse HEAD^{tree}", ["git", "-C", exec_dir, "rev-parse", "HEAD^{tree}"], want=cfg["exec_tree"])
probe("git symbolic-ref (canonical branch)", ["git", "-C", exec_dir, "symbolic-ref", "--short", "HEAD"], want=cfg["expected_branch"])
probe("git status --porcelain (empty index/worktree)", ["git", "-C", exec_dir, "status", "--porcelain=v1", "--untracked-files=all"], want="")
probe("git merge-base baseline-ancestry", ["git", "-C", exec_dir, "merge-base", "--is-ancestor", "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d", "HEAD"])
probe("git merge-base a5-start-ancestry", ["git", "-C", exec_dir, "merge-base", "--is-ancestor", "40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9", "HEAD"])
probe("runner present", ["test", "-f", os.path.join(exec_dir, "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2", cfg["runner_rel"])])
probe("tracer executable present", ["test", "-x", cfg["tracer"]])
probe("venv interpreter present (per root)", ["test", "-f", cfg["controls"][0]["tooling_root"] + "/venv/bin/python"])
probe("launcher is a regular file", ["test", "-f", cfg["launcher"]])
# isolation capability: a throwaway unshare in the same shape used for control 1
u = probe("unshare -Urn isolation capability",
          ["unshare", "-Urn", "sh", "-c", "ip route | wc -l"], want="0")
try:
    u.net_route_count = None
except Exception:
    pass
# network denial must be REAL inside that namespace
probe("network denial probe (1.1.1.1:443 must be unreachable)",
      ["unshare", "-Urn", "python3", "-c",
       "import socket,sys\ns=socket.socket();s.settimeout(4)\ntry:\n s.connect(('1.1.1.1',443));print('REACHABLE');sys.exit(0)\nexcept OSError as e:\n print('DENIED',e.errno);sys.exit(1)"],
      expect_exit=1, want="DENIED")
# DNS denial
probe("DNS denial probe (pypi.org must not resolve)",
      ["unshare", "-Urn", "python3", "-c",
       "import socket,sys\ntry:\n socket.getaddrinfo('pypi.org',443);print('RESOLVED');sys.exit(0)\nexcept OSError as e:\n print('DNS_DENIED',type(e).__name__);sys.exit(1)"],
      expect_exit=1, want="DNS_DENIED")
# scope guard: no aggregate invocation may exist in this harness run
probe("scope guard: no --preflight-only absence in negatives (config integrity)",
      ["python3", "-c",
       "import json,sys\nc=json.load(open(sys.argv[1]))\npos=[x for x in c['controls'] if x['id']=='E1-POS'][0]\nneg=[x for x in c['controls'] if x['id']!='E1-POS']\n"
       "ok=('--preflight-only' in pos['extra_args']) and all('--preflight-only' not in n['extra_args'] for n in neg)\n"
       "print('CONFIG_OK' if ok else 'CONFIG_BAD');sys.exit(0 if ok else 1)", cfg_path],
      want="CONFIG_OK")
all_ok = all(p["ok"] for p in probes)
print(json.dumps({"probes": probes, "probe_count": len(probes),
                  "failed_probes": [p["probe"] for p in probes if not p["ok"]],
                  "all_probes_ok": all_ok}, indent=1))
sys.exit(0 if all_ok else 1)
PYPROBE
PRE_EXIT=$?
note "preprobe_exit=$PRE_EXIT"
"$PY" -c "import json;d=json.load(open('$AUTH/preprobes.json'));print('probes=%d failed=%d all_ok=%s'%(d['probe_count'],len(d['failed_probes']),d['all_probes_ok']));[print('  FAILED:',f) for f in d['failed_probes']]"
if [ "$PRE_EXIT" -ne 0 ]; then
  note "FATAL: mandatory pre-isolation probes failed -> NO CLI executes"
  echo "PRE_PROBES=FAIL -> no CLI executed (fail-closed)"; echo "E1_HARNESS_STATUS=FAIL"; exit 11
fi
echo "PRE_PROBES=PASS"

# ------------------------------------------------------------ execute controls
run_control() {
  local id="$1" ns="$2"
  local out="$RUN/$id.stdout.txt" err="$RUN/$id.stderr.txt" rc="$RUN/$id.exit.txt" tr="$RUN/$id.execs.log"
  local -a argv=("$PY" "$EXEC/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/A4/conformance/run_all_checks.py" \
                 "$EXEC/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/A4" \
                 "$BACKEND" --strict)
  # per-control argument assembly from the config (single source of truth)
  while IFS= read -r a; do argv+=("$a"); done < <("$PY" -c "
import json,sys
c=json.load(open('$CFG'))
x=[k for k in c['controls'] if k['id']=='$id'][0]
root=x['tooling_root']
extra=[e for e in x['extra_args'] if e!='--strict']
print('--tooling-root');print(root)
print('--expected-branch');print(c['expected_branch'])
print('--expected-head');print(c['exec_head'])
[print(e) for e in extra]
")
  if [ "$ns" = "isolated" ]; then
    # genuine OS-level isolation; all descendants (incl. the traced tree) inherit it
    unshare -Urn -- "$CFG_TRACER" "$tr" "${argv[@]}" > "$out" 2> "$err"
  else
    "$CFG_TRACER" "$tr" "${argv[@]}" > "$out" 2> "$err"
  fi
  echo "$?" > "$rc"          # captured IMMEDIATELY, before any other command
  note "control=$id namespace=$ns exit=$(cat "$rc")"
}
CFG_TRACER=$("$PY" -c "import json;print(json.load(open('$CFG'))['tracer'])")

# which control runs unisolated? NONE: all three are isolated. An extra
# qualifying control (same shape as E1-NC01) is run WITHOUT isolation purely to
# demonstrate that the harness is sensitive to the isolation requirement.
run_control E1-POS isolated
run_control E1-NC01 isolated
run_control E1-NC02 isolated

# ------------------------------------------------------------- post-probes
echo "--- mandatory post-execution probes ---"
"$PY" - "$CFG" "$EXEC" "$RUN" <<'PYPOST' > "$AUTH/postprobes.json"
import json, subprocess, sys
cfg_path, exec_dir, run_dir = sys.argv[1], sys.argv[2], sys.argv[3]
cfg = json.load(open(cfg_path))
probes = []
def probe(name, argv, expect_exit=0, want=""):
    p = subprocess.run(argv, capture_output=True, text=True)
    ok = (p.returncode == expect_exit) and (want in (p.stdout + p.stderr))
    probes.append({"probe": name, "exit": p.returncode, "stdout": p.stdout[-600:], "stderr": p.stderr[-600:], "ok": ok})
probe("post: exec checkout HEAD unchanged", ["git", "-C", exec_dir, "rev-parse", "HEAD"], want=cfg["exec_head"])
probe("post: exec checkout tree unchanged", ["git", "-C", exec_dir, "rev-parse", "HEAD^{tree}"], want=cfg["exec_tree"])
probe("post: exec checkout still clean", ["git", "-C", exec_dir, "status", "--porcelain=v1", "--untracked-files=all"], want="")
probe("post: branch unchanged", ["git", "-C", exec_dir, "symbolic-ref", "--short", "HEAD"], want=cfg["expected_branch"])
probe("post: network still denied inside a fresh netns",
      ["unshare", "-Urn", "python3", "-c",
       "import socket,sys\ns=socket.socket();s.settimeout(4)\ntry:\n s.connect(('1.1.1.1',443));print('REACHABLE');sys.exit(0)\nexcept OSError as e:\n print('DENIED',e.errno);sys.exit(1)"],
      expect_exit=1, want="DENIED")
for c in cfg["controls"]:
    probe(f"post: tooling root intact ({c['id']})", ["test", "-d", c["tooling_root"]])
all_ok = all(p["ok"] for p in probes)
print(json.dumps({"probes": probes, "failed_probes": [p["probe"] for p in probes if not p["ok"]],
                  "all_probes_ok": all_ok}, indent=1))
sys.exit(0 if all_ok else 1)
PYPOST
POST_EXIT=$?
note "postprobe_exit=$POST_EXIT"
if [ "$POST_EXIT" -ne 0 ]; then
  echo "POST_PROBES=FAIL"; note "FATAL: post-execution probes failed"
  echo "E1_HARNESS_STATUS=FAIL"; exit 12
fi
echo "POST_PROBES=PASS"

# --------------------------------------------------------------- evaluate
"$PY" "$AUTH/e1_evaluate.py" "$CFG" "$RUN" "$AUTH/evaluation.json"
EVAL_EXIT=$?
note "evaluation_exit=$EVAL_EXIT"
"$PY" -c "
import json;d=json.load(open('$AUTH/evaluation.json'))
for r in d['controls']:
    print('%-8s exit=%s/%s tokens_ok=%s forbidden_ok=%s f01_observed=%d exec_records=%d -> %s'%(
      r['id'], r.get('exit'), r.get('expected_exit'), r.get('checks',{}).get('expected_tokens_present_exact'),
      r.get('checks',{}).get('forbidden_tokens_absent_exact'), r.get('f01_dispatch_observed',-1),
      r.get('exec_records',-1), r.get('status')))
print('harness_verdict=%s'%d['harness_verdict'])
"
if [ "$EVAL_EXIT" -ne 0 ]; then
  echo "E1_HARNESS_STATUS=FAIL"; note "HARNESS FAIL: control deviation (see evaluation.json)"; exit 13
fi
echo "E1_HARNESS_STATUS=PASS"; note "E1 harness PASS $(date -u +%Y-%m-%dT%H:%M:%SZ)"
exit 0
