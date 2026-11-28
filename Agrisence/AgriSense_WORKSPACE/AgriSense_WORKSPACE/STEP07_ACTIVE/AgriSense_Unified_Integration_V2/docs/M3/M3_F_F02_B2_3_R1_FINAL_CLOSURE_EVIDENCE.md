# F02-B2.3-R1 — supported migration boundary and runtime hardening

2026-11-26. Starting reviewed remote commit `30f8738caabf5c953149e3296318c397fc70a9ab`, on the authorized branch. This candidate is for bounded independent review; no B3/B4 implementation or physical/production work was started. Policy and exclusions: [supported migration policy](M3_F_F02_B2_SUPPORTED_MIGRATION_POLICY.md); proposed dispositions: [acceptance candidate](M3_F_F02_B2_FINAL_ACCEPTANCE_CANDIDATE.md).

## Targeted findings

* **B23-R01:** Before the change, an actual executor operation was paused while its returned Future was given a callback that submitted work and waited with a 0.3-second timeout. The callback ran on the owner and reported `callback blocked owner until timeout`. Without a timeout that dependency can deadlock. The replacement `ResultHandle` exposes result, cancellation and done state, not callback registration. Cancellation succeeds only before owner execution; once running it fails and cannot cancel an uncertain SQLite commit. A timed wait raises `concurrent.futures.TimeoutError`; cancelled work raises `CancelledError`; operation exceptions propagate to the caller. A cancelled queued job still occupies its bounded slot until dequeued. Owner-thread submit, wait, and shutdown are rejected, with shutdown rejection before acceptance changes. Queued jobs are drained on ordinary shutdown; fatal errors complete pending work exceptionally and do not publish clean state. Tests deterministically cover paused owner, timeout, saturation, cancellation, reentrant calls and further submissions, failures and concurrent existing regressions. This removes arbitrary completion callbacks rather than running them on a different dispatcher.
* **B23-R02:** One managed lease gate checks ownership PID/thread, active runtime/lock/connection, uncertainty and strict SQLite runtime profile (foreign keys, checks, writable mode, full synchronization, WAL and schema version). Registry calls, session authorization/mutations and all install entry points use it. Commit and rollback errors, including both extension-install paths and the registry-only install, poison ownership; rollback is attempted if transaction remains, but cannot restore certainty. Read transaction commits use the same uncertain handling. Further operations reject and clean fingerprint publication does not occur; the active interrupted record remains for separately reviewed recovery. Tests inject failures, including executor and direct use; synthetic exceptions do not demonstrate real disk or power failures. An expected rejected, rolled-back migration caught within a healthy lease does not poison it.
* **B23-R03:** Principal revocation now matches environment, node, exact session ID, active state, credential version and currently authorized binding revision within the audited transaction. Same-node different active credential, foreign principal/node, unknown, superseded and already revoked session, revoked credential and conflicting claim reject. Audit failure rolls back the session change; tombstones persist. Existing explicitly administrative node/credential/binding and capability invalidation remains separately tested and may conservatively invalidate active sessions.

## Supported paths and registry review

A/B/C are separately tested and D rejected as described by the policy. Exact schema validation now includes conflicting temporary registry, B2.3 boundary and IoT objects; unexpected temporary triggers on extension tables reject. Historic exception insert/update/delete remains immutable after boundary establishment, and missing post-boundary records remain errors. No existing schema version was silently changed.

| Finding | R1 disposition |
|---|---|
| REG-01 | B2.2 bounded payload references preserve long identities; unextended v1 retains historical limit. |
| REG-02 | Versioned channel metadata, profile-pair checks and preservation; no calibration authority. |
| REG-03 | One owner, bounded queue, callback-free handles, thread/process gate and cooperative lock; submissions are serialized, not simultaneous SQLite writers. |
| REG-04 | A/B/C supported with independent B1 provenance; D excluded, no inferred gaps; immutable exception boundary and temp-schema checks. |
| REG-05 | Exact principal/session revocation and separate audited administrative invalidation in transactions. |
| REG-06 | Explicit audited binding revocation preserves historical revisions and invalidates sessions. |
| REG-07 | Admission/transaction/reopen validate replay consistency and cursor maximums; this is not complete event/gap replay proof. |

## Fresh bootstrap and clean restart

The following command was run successfully from the backend root with the Python noted below; it creates a new throwaway private POSIX directory, not an application DB. `tests/test_f02_b2_3_r1.py::test_supported_path_a_fresh_bootstrap_and_restart` additionally checks persisted metadata, both cursor rows and old/new session history. Values are synthetic.

```sh
ROOT=$(mktemp -d /tmp/agrisence-b23-XXXXXX); chmod 700 "$ROOT"
install -m 600 /dev/null "$ROOT/.f02-b1-startup.lock"; export ROOT
/home/user/.cache/agrisence-f02/venv/bin/python - <<'PY'
import os
from iot.f02_database import create_new, reopen
from iot.f02_managed_database import ManagedSimulation
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_registry import Binding, ChannelBinding, SyntheticAdministrator
from iot.f02_sessions import SyntheticPrincipal
root=os.environ['ROOT']; env='sim-demo'
create_new(root,environment=env)
with ManagedSimulation(root,environment=env) as lease:
    lease.install_b23_from_verified_v1()
principal=SyntheticPrincipal(env,'synthetic-principal',1)
with SimulationExecutor(root,environment=env) as runtime:
    runtime.create_tenant('tenant').result(10)
    runtime.register_plot('tenant','farm','plot').result(10)
    runtime.enroll_node('tenant','node','main').result(10)
    runtime.register_credential('node','synthetic-principal').result(10)
    runtime.transition_credential('node',1,'active').result(10)
    runtime.activate_binding('node',Binding(channels=(ChannelBinding('temp','farm','plot',measurement_type='temperature',native_unit='°C',telemetry=True),),heartbeat=True)).result(10)
    runtime.transition_node('node','active').result(10)
    runtime.start_boot(principal,'boot-1','session-1',authorization=SyntheticAdministrator()).result(10)
reopen(root,environment=env)
with SimulationExecutor(root,environment=env) as runtime:
    state=runtime.authorize_session(principal,'session-1').result(10)
    assert state.node_id=='node' and state.replay.telemetry is None and state.replay.heartbeat is None
    print('fresh bootstrap and clean restart: OK')
PY
# fresh bootstrap and clean restart: OK; exit 0
```

## Executed regression evidence

Backend root: `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2`. Python `/home/user/.cache/agrisence-f02/venv/bin/python`, Python 3.11.2, SQLite 3.40.1, pytest 9.2.0, Linux/POSIX. Final commands after all code changes:

```sh
V=/home/user/.cache/agrisence-f02/venv/bin/python
"$V" -m pytest -q tests/test_f02_b2_3_r1.py tests/test_f02_b2_3_sessions.py tests/test_f02_b2_2_registry.py tests/test_f02_b2_managed_database.py tests/test_f02_b2_registry_partial.py tests/test_f02_b1_3_database.py tests/test_f02_b1_schema.py tests/test_f02_b1_preflight.py tests/test_persistence.py tests/test_api_persistence.py tests/test_m3_e_vent_persistence.py tests/test_m3_e_vent_dual_window_migration.py tests/test_m3_e_vent_cp03cb_review.py
# 341 passed, 1 warning, exit 0
"$V" -m pytest -q tests/test_patch_iot_base.py tests/test_f02_b_sensor_math_reference.py tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py
# 624 passed, 1 warning, exit 0
```

Focused new suite: `"$V" -m pytest -q tests/test_f02_b2_3_r1.py`: 28 passed, exit 0. Both combined runs emitted the existing Starlette TestClient `httpx` deprecation warning; no failures or skips. Earlier intermediate runs passed 60 B2.3 tests, 102 combined focused tests, 6/19/23/24/28 evolving R1 tests; initial full regression before the final profile tests was 337 and 624 passed. Historical assertions were not weakened. Full ML runtime not required and not rebuilt; `M3-B-RUNTIME-EXCEPTION-001` stays open.

## Limits and handoff

Only explicit private isolated paths; source origin must be independently verified, with quiescent/backup rules for WAL. Locks/version markers require all participants and cannot exclude old binaries. External marker and SQLite commit are separate; no malicious same-UID, all-record rollback, physical power-loss, disk-failure, production backup or recovery guarantee. B3 must address SM-01 quality, SM-02 FAO VPD versus Rule 3/version identity, SM-03 authoritative immutable validated profiles, SM-04 float-switch polarity and SM-05 canonical units/domains/edge cases, plus the complete hardware-to-model matrix. B4 owns actual ingress, transaction-time authorization and comprehensive replay/gap verification. Production migration, deployment/recovery, anti-rollback and physical authorization remain future gates. No real credentials, physical devices or actuations, telemetry/heartbeat/event processing or networking were added.

## Preservation verification

Before commit, isolated branch and remote both matched reviewed starting SHA; accepted B1 and reviewed B2.3 are ancestors. `sha256sum -c docs/M3/evidence/cp06-1/scientific-artifacts.sha256` passed all 26 listed files. The four protected sensor reference/profile/scientific document paths and frozen fixture directory have no diff from the starting SHA. SHA-256: master plan `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc`; inventory V1 `41d905d8f81f2011f48cc0db6e40bb39da3c85ffdd409dd60977775b9ca52409`; V2 `8c6f3c2cca60fcd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf`; moving fixture `fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8`; awaiting fixture `616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c`. Original dirty checkout remained at `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, status hash `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, binary diff hash `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd`. No old test or evidence file was modified; progress was appended only. This record cannot contain the hash of the commit containing itself; inspect the final branch HEAD and remote for that identity.
