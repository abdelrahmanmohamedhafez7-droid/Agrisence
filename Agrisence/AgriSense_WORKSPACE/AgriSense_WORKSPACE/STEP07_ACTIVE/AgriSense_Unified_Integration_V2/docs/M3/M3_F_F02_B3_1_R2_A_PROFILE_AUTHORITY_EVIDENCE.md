# F02-B3.1-R2-A — simulation profile authority candidate

2026-11-26. Base `deb464fc338059b72b91af26c65cbbf22e661cea`; accepted B2 `9f4af4c60f12c3c3d4f81e145a4362dc74064a55` and R1 `cf01271df806085491b5747ca2c2cea1c3371b16` are ancestors. This checkpoint is for independent review, not B3.1 acceptance, physical commissioning, device authentication, ingestion or B4.

## Executable boundary

`ProfileAuthority` extends the existing catalog. The **trusted harness/operator**, never a device or request, supplies an ordered tuple of packaged filenames and exact SHA-256 pins. Versioned documents chain the previous document digest, carry complete profile content and active/retired state, and associate an exact structured `(environment, tenant, farm, plot, node, binding revision, channel, hardware inventory reference)` with separately configured model, stage, profile ID/version/digest, verification and `simulation_reference` context. A pin is identity, not signature, independent review, physical calibration or device authentication. The included documents are synthetic review candidates, not real installations. Existing candidate catalog bytes are unchanged.

The loader rejects duplicate keys, bad pins/profile digests, missing history, changed ID/version content, removed profiles, retired reactivation, ambiguous bindings, rewritten same-binding configuration, invalid state/context and any physical commissioning. Historical lookup returns retained content/state without granting authorization. No automatic latest or profile selection argument exists. History must be rooted at revision 1; operator-controlled pin deployment is required. The mechanism does not prevent a trusted operator, compromised process, old binary, or external rollback from selecting an older complete pinned chain. Production anti-rollback, distribution, signing and approval operations remain future requirements; don't treat old configurations as ordinary profile selection.

Resolution accepts B2 `Sessions`, a trusted synthetic principal and a current session, not a `ChannelBinding` or device-selected profile. It uses the actual managed lease `_owned_connection()`, one owner-thread read transaction, `validate_schema`, `validate_boundary`, `validate_replay`, and the existing session `_authority` logic in that transaction. It verifies active boot/session/credential, actual active simulation deployment, tenant, plot, main node, current active binding, enabled channel and active telemetry grant, and joins extension metadata by the exact revision key. It checks base calibration reference equals extension ID; registry ID/version, inventory, measurement kind, method, native/canonical units and verification match the pinned mapping/profile. Expired/not-yet-valid or unapproved profiles fail closed. Missing B2 stage/model/digest are explicitly configuration facts, not database facts. The immutable result distinguishes them, retains registry status/references and pins, and is **read-time evidence only**. B4 must recheck all relevant authority and profile selection transactionally on future event acceptance.

The only executable vertical slice resolves again on each call, checks approved BME280 compensated-driver temperature profile and applicability, rejects adverse quality, then calls existing R1 `bme280_compensated` and `convert_measurement`. Its input keeps the original value, F01 quality and exact profile ID/version/digest; the result remains `model_eligible=False`. No general formula dispatcher or physical authorization is created. Old `resolve_binding` and `normalize` remain compatibility-only and must not be treated as trusted resolution.

## Reproducible bootstrap and reading

Run from the backend root using the isolated venv. The database and all identities below are disposable synthetic examples. The tests exercise clean restart and revision 2 in addition to this small example.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timezone
from iot.f02_database import create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator, Binding, ChannelBinding
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.sensor_profile_catalog import ProfileAuthority

pin = ('f02-b3-1-r2a-authority-v1.json', '747f19c30e75f53481e0c392797bb9ed0cf6ce2f217c611ea089889390d93ebf')
a = ProfileAuthority.from_packaged_history((pin,))
p = SyntheticPrincipal('sim', 'principal', 1)
t = datetime(2026, 1, 1, tzinfo=timezone.utc)
with TemporaryDirectory(prefix='agri-r2a-example-') as tmp:
    root = Path(tmp) / 'private'; root.mkdir(mode=0o700)
    (root / '.f02-b1-startup.lock').touch(mode=0o600)
    create_new(root, environment='sim')
    with ManagedSimulation(root, environment='sim') as lease:
        lease.install_registry_extension(); lease.install_b23_boundary()
        r = Registry(lease, administrator=SyntheticAdministrator())
        r.create_tenant('t'); r.register_plot('t', 'farm', 'plot')
        r.enroll_node('t', 'n', 'main'); r.register_credential('n', 'principal')
        r.transition_credential('n', 1, 'active')
        ch = ChannelBinding('temp', 'farm', 'plot', hardware_inventory_ref='synthetic-BME280-1', measurement_type='air_temperature', native_unit='°F', canonical_unit='°C', method='driver_compensated', profile_id='bme280-air_temperature-f', profile_version='1', verification_status='synthetic', telemetry=True)
        r.activate_binding('n', Binding(channels=(ch,))); r.transition_node('n', 'active')
        s = Sessions(r); s.start_boot(p, 'boot', 'session', authorization=SyntheticAdministrator())
        snap, result = a.bme280_temperature(s, p, 'session', tenant='t', farm='farm', plot='plot', node='n', binding_revision=1, channel='temp', now=t, observed_at=t, value=68, quality='good')
        assert result.value == 20 and result.model_eligible is False
        assert result.inputs[0].value == 68 and result.inputs[0].profile.digest == snap.profile.digest
    with ManagedSimulation(root, environment='sim', require_b23=True) as lease:
        s = Sessions(Registry(lease, administrator=SyntheticAdministrator()))
        again = a.resolve_registry(s, p, 'session', tenant='t', farm='farm', plot='plot', node='n', binding_revision=1, channel='temp', now=t)
        assert again.profile.digest == snap.profile.digest
```

The replacement test loads the complete v1→v2 pinned chain, retains v1 unchanged and marks it retired, activates a real B2 revision 2 referencing version 2, reconnects the invalidated session, and resolves version 2. Both old binding authorization and attempts to load a retired mapping fail; historical v1 and the superseded B2 row remain. The v2 document digest is `1ae7a7ef0df5d7f791473e40e996ba130a55d11ae6499e15623b91ed75a00b82`; v1 profile digest `a99c3c2927b512f730e3c7cb70d387bd2fec1d2d089fdb6af20756f239f889ce`; v2 profile digest `7082c45d44a0d204deefd3347810e4adca99b5fef910589850e177463ba10b1f`. The old candidate artifact and original B2 schema remain unchanged. Old `v1` pin is used only to demonstrate the initial state; current deployment configuration must select the v2 chain after replacement.

## Tests

Linux, Python 3.11.2, SQLite 3.40.1, pytest 9.2.0. Commands run from backend root. `V=/home/user/.cache/agrisence-f02/venv/bin/python`; each concurrent command independently uses a secure private directory, e.g. `d=$(mktemp -d /tmp/agri-r2a-focus-XXXXXX) && AGRISENSE_DB_PATH="$d/app.sqlite" $V ...`. Four prefixes were `focus`, `num`, `reg`, `f01`.

```sh
$V -m pytest -q tests/test_f02_b3_1_r2a_authority.py tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py
# 189 passed, exit 0 (48 R2-A cases plus 141 prior cases)
$V -m pytest -q tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py
# 235 passed, 1 warning, exit 0
$V -m pytest -q tests/test_f02_b2_3_r1.py tests/test_f02_b2_3_sessions.py tests/test_f02_b2_2_registry.py tests/test_f02_b2_managed_database.py tests/test_f02_b2_registry_partial.py tests/test_f02_b1_3_database.py tests/test_f02_b1_schema.py tests/test_f02_b1_preflight.py tests/test_persistence.py tests/test_api_persistence.py tests/test_m3_e_vent_persistence.py tests/test_m3_e_vent_dual_window_migration.py tests/test_m3_e_vent_cp03cb_review.py
# 341 passed, 1 warning, exit 0
$V -m pytest -q tests/test_patch_iot_base.py tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py
# 612 passed, 1 warning, exit 0
```

The warning is the existing Starlette httpx test-client deprecation. No skips. An intermediate initial focused run had 1 failure, 34 passes: a test expected `TypeError` from a nonexistent mappingproxy `clear()` method, which raised `AttributeError`; the test was corrected to attempt item assignment, and final runs above passed. The tests use actual B2 databases and include current/restarted resolution, replacement, history, retirement, read-only database dumps, bad scope and metadata, lifecycle/grant revocation, missing historical extension metadata, expired dates, document tampering, wrong owner/closed/uncertain lease, and device override rejection. They cannot establish resistance to a malicious in-process operator or uncoordinated old binary.

Prior full Rule 3 ML evidence remains **8 failed, 124 passed, 1 warning** from missing pandas/lightgbm; not rerun here. `M3-B-RUNTIME-EXCEPTION-001` remains open. B3.2 needs separate authorization, pinned supported runtime restoration and exact rerun; no dependency upgrades implied.

## Handoff and status

```text
F02_B2=OWNER_ACCEPTED_BOUNDED_SIMULATION_REGISTRY_AND_SESSIONS
PROFILE_AUTHORITY=BOUNDED_PINNED_SIMULATION_REFERENCE_CANDIDATE
TRUSTED_B2_REGISTRY_RESOLUTION=BOUNDED_SESSION_AND_MANAGED_LEASE_CANDIDATE
BME280_VERTICAL_SLICE=EXECUTABLE_SYNTHETIC_REFERENCE
PROFILE_HISTORY_AND_RETIREMENT=PINNED_CHAIN_CANDIDATE_NO_DEPLOYMENT_ANTI_ROLLBACK
F02_B3_1_R2_A=READY_FOR_INDEPENDENT_REVIEW
F02_B3_1_R2_B=NOT_STARTED
F02_B3_1_R2_C=NOT_STARTED
F02_B3_1=IN_PROGRESS_NOT_ACCEPTED
F02_B3_2=NOT_STARTED
RULE3_FULL_ML_REGRESSION=FAILED_ENVIRONMENT_PENDING_RERUN
F02_B4=NOT_STARTED
PHYSICAL_ACTUATION=NOT_AUTHORIZED
MERGE=NOT_AUTHORIZED
```

R2-B must implement formula-specific closed schemas and the comprehensive dispatcher using R1 mathematics. R2-C must close trusted multi-source/calibration-run context, counter encoding/interval/wrap authority, MQ derivation provenance, full result stage/history integrity, quality/unsupported policy, and replacement/compatibility integration. R09–R13 remain partial. No observations, telemetry, live profile activation, network services, real credentials/devices or actuators were introduced.

Preservation verification: `sha256sum -c docs/M3/evidence/cp06-1/scientific-artifacts.sha256` passed all 26 entries; the frozen plan, both inventories and both legacy SQLite fixtures match the checksums recorded in prior R1 evidence. Original dirty checkout HEAD remains `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, its NUL-terminated porcelain status hash remains `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, and binary-diff hash remains `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd`. The standalone Python example above was extracted and executed successfully. The containing commit's own SHA must be obtained from final local/remote branch HEAD.
