# CP02-R1 Recovery Bundle and Resume Manifest

**Purpose.** A Central reviewer must be able to reconstruct the exact CP02 candidate from the
authorized entry without this session, without the Arena allocation, and without re-running
anything. Everything needed is here.

**Publication status: WITHHELD.** Nothing in this bundle has been pushed. No remote ref was
created or modified. `PUSH_AUTHORIZED=false` was honoured for this turn.

---

## 1. Candidate identity

| Fact | Value |
|---|---|
| Local HEAD | `d83d25b7f03b2364aff37a5a1902e82146e9f5bf` |
| Local HEAD tree | `a22973c86b81441e23e4b621cb56a90feb9537be` |
| Local execution branch | `arena/803721a2-agrisence` (Arena-generated; **not** a publication target) |
| Authorized publication target | `refs/heads/arena/b7904c38-agrisence` |
| Authorized entry (remote, re-verified unchanged) | `9c7f748259ee19f7634b79a1fe3b891a67b5bbf0` |
| Merge base HEAD / authorized entry | `9c7f7482…` — **exact** |
| Commits from authorized entry to candidate | **7** |
| Worktree at handoff | **clean** (0 modified, 0 untracked) |
| Executable candidate commit | `6d66f706` (last commit that changes **production** code) |
| Test/evidence commits after it | `cea62253` (test fixes + resumption suite), `59f12513` (evidence packet), `d83d25b7` (item K control + conftest fixture + R1 evidence) |

Full parent chain, oldest first:

```
3767eba5  <- 9c7f7482   stage A: authority ordering, projection, issue_command, framing
5afe09e2  <- 3767eba5   stage C: broker harness + MQTT adapter
8b3d2b2d  <- 5afe09e2   stages A1/A2/A4/D: ordering, TLS/ACL, reuse predicates
6d66f706  <- 8b3d2b2d   stage E: P1-P10, R1-R8 vs real broker     [EXECUTABLE CANDIDATE]
cea62253  <- 6d66f706   stage E2: resumption, 3.1.1 connect path, ACL flush
59f12513  <- cea62253   evidence packet
d83d25b7  <- 59f12513   CP02-R1: item K chain, conftest verifier isolation, R1 evidence
```

## 2. The bundle

Produced locally with `git bundle`; **not** published.

```
path    : /tmp/cp02-final.bundle             (outside the repository; regenerable)
bytes   : 157192
sha256  : 503908e18290429100b61dc3979c44e3eac8a06539478fe0881be63ba2361626
contains: d83d25b7f03b2364aff37a5a1902e82146e9f5bf
requires: 9c7f748259ee19f7634b79a1fe3b891a67b5bbf0   (the authorized entry)
verify  : git bundle verify /tmp/cp02-final.bundle
```

`git bundle verify` output at handoff:

```
The bundle contains this ref:
d83d25b7f03b2364aff37a5a1902e82146e9f5bf HEAD
The bundle requires this ref:
9c7f748259ee19f7634b79a1fe3b891a67b5bbf0
```

The "requires" line is the important one: the bundle is a **delta against the authorized
entry**, so it cannot be used to smuggle in ancestors and it cannot apply to any other base.

**Regeneration — the bundle is disposable, the commits are not.** It is reproducible at any
time from the repository as long as the local branch survives:

```
git bundle create /tmp/cp02-final.bundle 9c7f7482..HEAD
```

No credentials, private keys, owner data, temporary databases or consumed authorizations are
in the bundle: it contains Git objects only. Broker TLS material is generated per-test-run into
`tmp_path` and never committed; the A3 freeze file contains package names and versions only.

## 3. Portable recovery — reconstructing the candidate elsewhere

```bash
# 1. Start from the authorized entry.
git clone <repository> agrisence-cp02
cd agrisence-cp02
git checkout -b cp02-review 9c7f748259ee19f7634b79a1fe3b891a67b5bbf0

# 2. Apply the candidate.
git fetch /path/to/cp02-final.bundle HEAD:cp02-candidate
#    -- or, with the local branch reachable:
git fetch origin arena/803721a2-agrisence

git log --oneline 9c7f7482..cp02-candidate      # expect exactly 7 commits
git rev-parse cp02-candidate^{tree}             # expect a22973c86b81441e23e4b621cb56a90feb9537be
```

If the tree hash matches `a22973c8…`, the reconstruction is byte-identical to the reviewed
candidate. Nothing else needs to be trusted.

## 4. Portable runtime recovery

The candidate requires **the qualified A3 runtime**, unchanged. It was never rebuilt and never
received `paho-mqtt` or Mosquitto.

```
interpreter : /home/user/agrisence-a3/runtime/venv/bin/python   (CPython 3.12.12)
identity    : pip freeze --all -> 123 entries
              sha256 75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
pip check   : clean
paho/mqtt   : absent   (verified: `import paho` -> ModuleNotFoundError)
```

`paho-mqtt` and Mosquitto live **outside** that runtime and are injected by path only:

```
CLIENT  : paho-mqtt 2.1.0
          /home/user/f04-broker-venv/lib/python3.12/site-packages
BROKER  : mosquitto version 2.0.23
          /tmp/mqbuild/mosquitto-2.0.23/src/mosquitto   (via env F04_MOSQUITTO)
```

Rebuild of the broker, if the `/tmp` build is gone, follows the upstream Mosquitto 2.0.23
source build; the binary's SHA-256 is captured per run in `BrokerRun.binary_sha256` so a
different binary cannot silently be used for acceptance.

### 4.1 Exact commands

```bash
R=<repo>/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
RT=/home/user/agrisence-a3/runtime/venv/bin/python
SP=/home/user/f04-broker-venv/lib/python3.12/site-packages

# Isolated F04 population — 153 nodes, zero skips, no paho on the path
cd "$R"
TMPDIR=/tmp/a3-tmp PYTHONPATH="$R" "$RT" -m pytest \
  tests/test_f04_gateway.py tests/test_f04_transport.py tests/test_f04_authority.py \
  tests/test_f04_causal_controls.py tests/test_f04_connected_lifecycle.py \
  tests/test_f04_connected_authority.py tests/test_f04_broker_verifier.py \
  tests/test_f04_mqtt_principal.py tests/test_f04_reuse_predicates.py \
  -q --no-header -p no:cacheprovider

# Real-broker population — 39 nodes, zero skips
cd "$R"
TMPDIR=/tmp/a3-tmp PYTHONPATH="$R:$SP" F04_MOSQUITTO=/tmp/mqbuild/mosquitto-2.0.23/src/mosquitto \
  "$RT" -m pytest tests/test_f04_mqtt_adapter.py tests/test_f04_mqtt_tls_acl.py \
  tests/test_f04_broker_integration.py tests/test_f04_mqtt_reconnect.py \
  -q --no-header -p no:cacheprovider

# F02 affected population — 53 nodes, 53 passed under the assigned-store contract
cd "$R"
TMPDIR=/tmp/a3-tmp AGRISENSE_DB_PATH=/tmp/a3-tmp/f02-assigned.sqlite3 PYTHONPATH="$R" \
  "$RT" -m pytest tests/test_f02_b3_2_s3_r18_a06.py tests/test_f02_b4_ingest.py \
  -q --no-header -p no:cacheprovider

# F03 population — 225 nodes
cd "$R"
TMPDIR=/tmp/a3-tmp PYTHONPATH="$R" "$RT" -m pytest \
  tests/test_f03_b07_matrix.py tests/test_f03_cp02_isolated.py \
  tests/test_f03_cp03_connected.py tests/test_f03_cp03_entry.py \
  -q --no-header -p no:cacheprovider
```

**`AGRISENSE_DB_PATH` is not a workaround invented for these tests.** It is the project's own
documented database-path override (`API_GUIDE_AR.md:186`, `V1.2.1_CHANGELOG_AR.md:29`,
`api/app.py:416`), and the project's own controls already use it to assign a store
(`tests/test_f02_b3_2_s3_c01_scratch_controls.py:698,733,786`). See
`02_F02_FAILURE_ROOT_CAUSE.md` for why it is the correct contract.

## 5. Accepted non-claim

The combined-process run **without** the assigned-store override fails one node. That failure
is retained as historical evidence in `junit-f02.xml` and analysed in
`02_F02_FAILURE_ROOT_CAUSE.md`. It is not hidden, not reordered away, and not relabelled PASS.
