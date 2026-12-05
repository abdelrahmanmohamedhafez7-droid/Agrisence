import json, os, subprocess, sys, time
# argv[1] is a path to a JSON spec file inside the run directory, not the spec itself. The namespace
# worker's command contract permits exactly one JSON spec-file argument, which is what keeps the
# spawnable command finite; an inline JSON blob is indistinguishable from a free-form argument.
spec = json.load(open(sys.argv[1], encoding="utf-8"))
started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
# The wrapper is itself spawned by the namespace supervisor, so its own namespace identity is the
# authoritative statement of where the producer ran. Recording it here (rather than in the harness,
# which is deliberately elsewhere) is what makes the isolation claim falsifiable.
def _ns(kind):
    try:
        return os.readlink(f"/proc/self/ns/{kind}")
    except OSError:
        return None
proc = subprocess.Popen(spec["argv"], cwd=spec["cwd"], env=spec["env"],
                        stdout=open(spec["stdout"], "wb"), stderr=subprocess.STDOUT)
# A child-written exit file is deliberately NOT the authority; it exists only so that a
# contradiction between it and the real observed status is detectable.
open(spec["child_exit_path"], "w").write(str(proc.wait()))
record = {
    "wrapper_pid": os.getpid(),
    "producer_pid": proc.pid,
    "producer_exit": proc.returncode,
    "started_utc": started,
    "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "wrapper_netns": _ns("net"),
    "wrapper_pidns": _ns("pid"),
    "producer_netns": _ns("net"),
    "host_netns_env": spec["env"].get("A7_HOST_NETNS"),
    "toolchain_env": {k: spec["env"].get(k) for k in
                      ("A7_MOSQ_PREFIX", "A7_OPENSSL_PREFIX", "A7_PLUGIN_SO")},
}
open(spec["observation_path"], "w").write(json.dumps(record, indent=2))
sys.exit(proc.returncode if proc.returncode is not None else 70)
