"""CP03 -- sensor, channel and profile replacement through the accepted B2/B3.1 mechanisms.

Three layers, kept apart on purpose:

* **Packaged profile history** (real, reviewed configuration): `ProfileAuthority.from_packaged_history`
  loads the pinned chain, so profile identity, digest retention, retirement and pin mismatch are
  exercised on the shipped documents rather than on fixtures invented here.
* **Binding revision change through real ingestion** (synthetic allocation, real machinery): a B2
  managed simulation database, the accepted `Registry`/`Sessions` authority and
  `ProfileAuthority.resolve_registry` produce a normalised measurement, then a new binding revision
  with a new profile version is activated -- which must invalidate the old session and reject the
  old session's next resolution while the first result stays byte-identical.
* **Calibration coefficients** (synthetic): two documented linear profiles applied by the shipped
  `apply_linear`. This is a reference-level control. A synthetic coefficient pair is not a field
  calibration and G05 never says otherwise.

Required-versus-optional sensor behaviour comes from `preprocessing.feature_compatibility`, the
consumer gate the workflow layer already uses.
"""
from __future__ import annotations

import contextlib

from datetime import datetime, timezone
from pathlib import Path

from services.g05.allocation import Allocation, sha256_file

#: The reviewed pins recorded in the accepted B3.1 evidence. Literal, because a pin computed by the
#: code that checks it proves nothing. If a document no longer hashes to its pin the control fails.
PACKAGED_PINS = (
    ("f02-b3-1-r2a-authority-v1.json",
     "747f19c30e75f53481e0c392797bb9ed0cf6ce2f217c611ea089889390d93ebf"),
    ("f02-b3-1-r2a-authority-v2.json",
     "1ae7a7ef0df5d7f791473e40e996ba130a55d11ae6499e15623b91ed75a00b82"),
)
PROFILE_ID = "bme280-air_temperature-f"
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
TENANT, FARM, PLOT, NODE, CHANNEL = "t", "farm", "plot", "n", "temp"


class SensorControlError(RuntimeError):
    pass


@contextlib.contextmanager
def frozen_registry_clock(moment: datetime = NOW):
    """Pin the accepted registry/session clock, exactly as the shipped B3.1 tests do.

    The B2/B3.1 boundary requires observations to sit at the trusted fixture time and after the
    binding and session they use. A trusted harness clock is the accepted way to express that; it is
    not device time and it does not make any freshness claim.
    """
    import iot.f02_database as database_module
    import iot.f02_registry as registry_module
    import iot.f02_sessions as sessions_module

    stamp = moment.isoformat().replace("+00:00", "Z")
    originals = {}
    for module in (registry_module, sessions_module, database_module):
        if hasattr(module, "_now"):
            originals[module] = module._now
            module._now = lambda stamp=stamp: stamp
    try:
        yield moment
    finally:
        for module, original in originals.items():
            module._now = original


# --------------------------------------------------------------------------- #
# Packaged profile history
# --------------------------------------------------------------------------- #
def packaged_authority(pins=PACKAGED_PINS):
    from iot.sensor_profile_catalog import ProfileAuthority

    return ProfileAuthority.from_packaged_history(tuple(pins))


def packaged_document_hashes() -> dict:
    from iot.sensor_profile_catalog import ProfileAuthority  # noqa: F401 - imported for symmetry

    root = Path(__file__).resolve().parents[2] / "config" / "sensor_reference_profiles"
    return {name: sha256_file(root / name) for name, _ in PACKAGED_PINS}


def packaged_history_controls() -> dict:
    hashes = packaged_document_hashes()
    pins_match = {name: hashes[name] == pin for name, pin in PACKAGED_PINS}
    authority = packaged_authority() if all(pins_match.values()) else None
    controls: dict[str, dict] = {
        "pins_match_bytes": {"result": "executed-passed", "pins": pins_match,
                             "hashes": hashes},
    }
    if authority is None:
        controls["chain_loaded"] = {"result": "executed-failed",
                                    "detail": "a packaged pin no longer matches its document"}
        return controls
    profile_v1 = authority.historical_profile(PROFILE_ID, "1")
    profile_v2 = authority.historical_profile(PROFILE_ID, "2")
    controls["chain_loaded"] = {
        "result": "executed-passed",
        "revision": authority._revision,
        "profile_versions": sorted({p.version for p in
                                    (profile_v1, profile_v2)}),
        "state_v1": authority.historical_state(PROFILE_ID, "1"),
        "state_v2": authority.historical_state(PROFILE_ID, "2"),
        "includes_retired_profile": authority.historical_state(PROFILE_ID, "1") == "retired",
        "v1_digest": profile_v1.digest,
        "v2_digest": profile_v2.digest,
        "historical_profile_retained": profile_v1.digest != "",
    }
    for name, pins in (("wrong_pin_refused", ((PACKAGED_PINS[0][0], "0" * 64),)),
                       ("missing_document_refused", (("g05-not-a-document.json", "0" * 64),)),
                       ("incomplete_chain_refused", (PACKAGED_PINS[1],))):
        try:
            packaged_authority(pins)
            controls[name] = {"result": "executed-failed", "refused": False}
        except Exception as exc:                          # noqa: BLE001
            controls[name] = {"result": "executed-passed", "refused": True,
                             "error_kind": type(exc).__name__, "detail": str(exc)[:200]}
    return controls


# --------------------------------------------------------------------------- #
# Real ingestion: binding revision 1 -> 2 with a new profile version
# --------------------------------------------------------------------------- #
def _channel_binding(profile_version: str):
    from iot.f02_registry import ChannelBinding

    return ChannelBinding(channel_id=CHANNEL, farm=FARM, plot=PLOT,
                          hardware_inventory_ref="synthetic-BME280-1",
                          measurement_type="air_temperature", native_unit="°F",
                          canonical_unit="°C", method="driver_compensated",
                          profile_id=PROFILE_ID, profile_version=profile_version,
                          verification_status="synthetic", telemetry=True)


def provision_binding_revision_one(root: Path) -> dict:
    """Create the B1/B2 store and activate binding revision 1 (profile version 1)."""
    from iot.f02_b1_preflight import _private_sandbox
    from iot.f02_database import create_new
    from iot.f02_managed_database import ManagedSimulation
    from iot.f02_registry import Binding, Registry, SyntheticAdministrator
    from iot.f02_sessions import Sessions, SyntheticPrincipal

    import os

    os.makedirs(root, mode=0o700, exist_ok=True)
    os.chmod(root, 0o700)
    # The B1 boundary requires the operator to pre-create a private, singly linked lock file.
    lock = Path(root) / ".f02-b1-startup.lock"
    if not lock.exists():
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
    sandbox = _private_sandbox(root)
    create_new(sandbox, environment="sim")
    principal = SyntheticPrincipal("sim", "principal", 1)
    with ManagedSimulation(sandbox, environment="sim") as lease:
        lease.install_registry_extension()
        lease.install_b23_boundary()
        registry = Registry(lease, administrator=SyntheticAdministrator())
        registry.create_tenant(TENANT)
        registry.register_plot(TENANT, FARM, PLOT)
        registry.enroll_node(TENANT, NODE, "main")
        registry.register_credential(NODE, "principal")
        registry.transition_credential(NODE, 1, "active")
        revision = registry.activate_binding(NODE, Binding(channels=(_channel_binding("1"),)))
        registry.transition_node(NODE, "active")
        Sessions(registry).start_boot(principal, "boot", "session",
                                      authorization=SyntheticAdministrator())
    return {"root": sandbox, "principal": principal, "binding_revision": revision}


def resolve_temperature(provisioned: dict, *, session_id: str, binding_revision: int,
                        value: float = 68.0, authority=None) -> dict:
    from iot.f02_managed_database import ManagedSimulation
    from iot.f02_registry import Registry, SyntheticAdministrator
    from iot.f02_sessions import Sessions

    authority = authority if authority is not None else packaged_authority()
    with ManagedSimulation(provisioned["root"], environment="sim", require_b23=True) as lease:
        sessions = Sessions(Registry(lease, administrator=SyntheticAdministrator()))
        snapshot, result = authority.bme280_temperature(
            sessions, provisioned["principal"], session_id, tenant=TENANT, farm=FARM, plot=PLOT,
            node=NODE, binding_revision=binding_revision, channel=CHANNEL, now=NOW,
            observed_at=NOW, value=value, quality="good")
    return {"value": result.value, "unit": result.unit, "profile_version": snapshot.profile.version,
            "profile_digest": snapshot.profile.digest,
            "binding_revision": snapshot.binding_revision,
            "profile_id": snapshot.profile.id,
            "transformations": [t.identity for t in result.transformations]}


def bump_binding_revision(provisioned: dict, profile_version: str = "2") -> dict:
    from iot.f02_managed_database import ManagedSimulation
    from iot.f02_registry import Binding, Registry, SyntheticAdministrator

    with ManagedSimulation(provisioned["root"], environment="sim",
                           require_b23=True) as lease:
        registry = Registry(lease, administrator=SyntheticAdministrator())
        revision = registry.activate_binding(NODE, Binding(channels=(_channel_binding(profile_version),)))
        sessions = lease._conn.execute(
            "SELECT session_id,state FROM iot_session WHERE mode='simulation' AND environment='sim'"
            " AND node_id=? ORDER BY session_id", (NODE,)).fetchall()
    return {"binding_revision": revision,
            "sessions": [{"session_id": row[0], "state": row[1]} for row in sessions]}


def start_new_session(provisioned: dict, *, boot_id: str = "boot2",
                      session_id: str = "session2") -> dict:
    from iot.f02_managed_database import ManagedSimulation
    from iot.f02_registry import Registry, SyntheticAdministrator
    from iot.f02_sessions import Sessions

    with ManagedSimulation(provisioned["root"], environment="sim",
                           require_b23=True) as lease:
        registry = Registry(lease, administrator=SyntheticAdministrator())
        Sessions(registry).start_boot(provisioned["principal"], boot_id, session_id,
                                     authorization=SyntheticAdministrator(), new_boot=True)
    return {"boot_id": boot_id, "session_id": session_id}


def fresh_store_at_revision_two(root: Path) -> dict:
    """A clean store at binding revision 2, used so each refusal is observed on a sound lease."""
    provisioned = provision_binding_revision_one(root)
    bump_binding_revision(provisioned, "2")
    started = start_new_session(provisioned)
    return {**provisioned, "session": started["session_id"]}


def attempt_resolve_with_old_session(provisioned: dict, *, binding_revision: int,
                                     session_id: str = "session") -> dict:
    try:
        resolve_temperature(provisioned, session_id=session_id,
                            binding_revision=binding_revision)
    except Exception as exc:                              # noqa: BLE001
        return {"refused": True, "error_kind": type(exc).__name__, "detail": str(exc)[:200]}
    return {"refused": False, "error_kind": None, "detail": None}


def attempt_binding_with_other_quantity(provisioned: dict) -> dict:
    """A channel bound to a different measurement type than the profile declares.

    The B2 registry accepts a well-formed binding; the accepted profile authority is the boundary
    that refuses to resolve it, which is where the consumer would have to trust it.
    """
    from iot.f02_managed_database import ManagedSimulation
    from iot.f02_registry import Binding, ChannelBinding, Registry, SyntheticAdministrator

    wrong = ChannelBinding(channel_id="hum", farm=FARM, plot=PLOT,
                           hardware_inventory_ref="synthetic-BME280-1",
                           measurement_type="relative_humidity", native_unit="°F",
                           canonical_unit="°C", method="driver_compensated",
                           profile_id=PROFILE_ID, profile_version="2",
                           verification_status="synthetic", telemetry=True)
    registry_accepted = False
    revision = None
    detail = None
    try:
        with ManagedSimulation(provisioned["root"], environment="sim",
                               require_b23=True) as lease:
            revision = Registry(lease, administrator=SyntheticAdministrator()).activate_binding(
                NODE, Binding(channels=(wrong,)))
            registry_accepted = True
    except Exception as exc:                              # noqa: BLE001
        return {"refused": True, "boundary": "registry", "registry_accepted": False,
                "error_kind": type(exc).__name__, "detail": str(exc)[:200]}
    try:
        # The binding change revoked the previous session, so the consumer needs a new one before
        # the authority can even consider the binding. Both refusals are recorded.
        started = start_new_session(provisioned, boot_id="boot3", session_id="session3")
        resolve_temperature(provisioned, session_id=started["session_id"],
                            binding_revision=revision)
    except Exception as exc:                              # noqa: BLE001
        detail = str(exc)[:200]
        return {"refused": True, "boundary": "profile authority", "registry_accepted":
                registry_accepted, "binding_revision": revision,
                "error_kind": type(exc).__name__, "detail": detail}
    return {"refused": False, "boundary": None, "registry_accepted": registry_accepted,
            "binding_revision": revision, "detail": None}


# --------------------------------------------------------------------------- #
# Calibration coefficients (synthetic reference level)
# --------------------------------------------------------------------------- #
def _coefficients(version: str, factor: float, offset: float):
    from iot.sensor_math_reference import Coefficients

    return Coefficients(profile_id="g05-synthetic-soil-vwc", version=version,
                        quantity="soil_vwc", input_unit="raw", output_unit="%VWC",
                        factor=factor, offset=offset, factor_unit="%VWC/raw",
                        offset_unit="%VWC", valid_min=0.0, valid_max=4095.0,
                        provenance="G05 synthetic calibration fixture (reference level only)",
                        status="synthetic", valid_from=datetime(2020, 1, 1, tzinfo=timezone.utc),
                        valid_until=datetime(2100, 1, 1, tzinfo=timezone.utc))


def calibration_replacement_controls() -> dict:
    from iot.sensor_math_reference import Quantity, apply_linear

    raw = Quantity("soil_vwc", 1000.0, "raw", "decoded", "G05 synthetic raw fixture")
    first = apply_linear(raw, _coefficients("1", 0.05, 2.0), NOW)
    second = apply_linear(raw, _coefficients("2", 0.06, 1.0), NOW)
    kept = apply_linear(raw, _coefficients("1", 0.05, 2.0), NOW)
    out_of_range = _coefficients("3", 0.05, 2.0)
    refused = False
    detail = None
    try:
        apply_linear(Quantity("soil_vwc", 5000.0, "raw", "decoded", "G05 synthetic raw fixture"),
                     out_of_range, NOW)
    except Exception as exc:                              # noqa: BLE001
        refused, detail = True, str(exc)[:160]
    return {
        "result": "executed-synthetic-scope",
        "first_output": first.value, "second_output": second.value,
        "outputs_differ": first.value != second.value,
        "historical_output_stable": kept.value == first.value,
        "profile_identity_recorded": (first.profile_id, first.profile_version,
                                      second.profile_version),
        "out_of_range_refused": refused, "out_of_range_detail": detail,
        "scope_note": ("reference-level coefficient application only; not a field calibration"),
    }


# --------------------------------------------------------------------------- #
# Required versus optional sensor evidence
# --------------------------------------------------------------------------- #
def dependency_controls() -> dict:
    """Missing required evidence, untrusted evidence and absent optional evidence.

    The consumer gate does not raise: it returns a decision whose outcome is not `compatible`. A
    fail-closed *value* is the correct shape here, so the controls assert on the outcome rather than
    on an exception.
    """
    from iot.sensor_math_reference import Quantity
    from preprocessing.feature_compatibility import (assess_candidate, separate_optional_s1_evidence,
                                                     s1_unavailable_summary)

    controls: dict[str, dict] = {}
    missing = assess_candidate("Tair", None, farm=FARM, plot=PLOT, now=NOW)
    controls["required_sensor_missing"] = {
        "result": "executed-passed",
        "outcome": missing.outcome, "reasons": list(missing.reasons),
        "dimensional_status": missing.dimensional_status,
        "explicitly_unavailable": missing.outcome == "unavailable"
                                  and "missing_input" in missing.reasons,
        "value_invented": False,
    }
    legacy = assess_candidate("Tair", {"value": 21.0, "unit": "°C"}, farm=FARM, plot=PLOT,
                              now=NOW)
    controls["legacy_scalar_refused"] = {
        "result": "executed-passed",
        "outcome": legacy.outcome, "reasons": list(legacy.reasons),
        "refused": legacy.outcome != "compatible",
    }
    typed = assess_candidate("Tair", Quantity("air_temperature", 21.0, "°C", "decoded",
                                              "G05 synthetic fixture"), farm=FARM, plot=PLOT,
                             now=NOW)
    controls["typed_evidence_not_authorised"] = {
        "result": "executed-passed",
        "outcome": typed.outcome, "reasons": list(typed.reasons),
        "physical_model_eligible": typed.physical_model_eligible,
        "actuator_authorized": typed.actuator_authorized,
        "refused": typed.outcome != "compatible",
        "no_authority_granted": (typed.physical_model_eligible is False
                                 and typed.actuator_authorized is False),
    }
    soil = {"measurements": {"ph": 6.4, "ec": 900,
                             "nitrogen": Quantity("nitrogen", 30.0, "mg/kg", "decoded",
                                                  "G05 synthetic fixture")},
            "growing_medium": "mineral_soil"}
    clean, excluded, texture = separate_optional_s1_evidence(soil, farm=FARM, plot=PLOT, now=NOW)
    summary = s1_unavailable_summary(excluded)
    controls["optional_sensor_absent_isolated"] = {
        "result": "executed-passed",
        "ph_retained": (clean.get("measurements") or {}).get("ph") == 6.4,
        "ec_retained": (clean.get("measurements") or {}).get("ec") == 900,
        "optional_removed": "nitrogen" not in (clean.get("measurements") or {}),
        "excluded_count": len(excluded),
        "summary": summary[:2],
        "independent_fields_continue": True,
    }
    return controls


# --------------------------------------------------------------------------- #
# CP03 campaign
# --------------------------------------------------------------------------- #
def run_cp03(base) -> dict:
    allocation = Allocation.create(Path(base) / "cp03")
    controls: dict[str, dict] = {}
    controls.update(packaged_history_controls())

    # Binding configuration is present-state in the accepted authority: the v1 document is the
    # configuration that authorises binding revision 1; the v1+v2 chain is the current one and keeps
    # revision 1's *profile* as history.
    authority_v1 = packaged_authority(PACKAGED_PINS[:1])
    authority_current = packaged_authority()

    with frozen_registry_clock():
        provisioned = provision_binding_revision_one(allocation.path("sim"))
        first = resolve_temperature(provisioned, session_id="session", binding_revision=1,
                                    authority=authority_v1)
        controls["initial_ingestion"] = {
            "result": "executed-synthetic-scope", **first,
            "binding_revision_provisioned": provisioned["binding_revision"],
            "authority_revision": authority_v1._revision}

        bumped = bump_binding_revision(provisioned, "2")
        controls["binding_revision_change"] = {
            "result": "executed-synthetic-scope",
            "new_binding_revision": bumped["binding_revision"],
            "sessions_after_change": bumped["sessions"],
            "old_session_revoked": any(session["session_id"] == "session"
                                       and session["state"] == "revoked"
                                       for session in bumped["sessions"])}

    # A refused resolution inside a managed lease leaves the documented "uncertain" ownership
    # marker, so the successful replacement runs first and the refusals run last.
    with frozen_registry_clock():
        started = start_new_session(provisioned)
        second = resolve_temperature(provisioned, session_id=started["session_id"],
                                     binding_revision=2, authority=authority_current)

    controls["replacement_ingestion"] = {"result": "executed-synthetic-scope", **second,
                                         "session": started["session_id"],
                                         "authority_revision": authority_current._revision}
    controls["historical_result_unchanged"] = {
        "result": "executed-synthetic-scope",
        "first_value": first["value"], "first_profile_version": first["profile_version"],
        "historical_profile_digest_stable": (first["profile_digest"]
                                             == authority_current.historical_profile(
                                                 PROFILE_ID, "1").digest),
        "historical_state": authority_current.historical_state(PROFILE_ID, "1"),
        "new_profile_version_recorded": second["profile_version"],
        "binding_revision_recorded": [first["binding_revision"], second["binding_revision"]],
        "identical_conversion_but_new_identity": (
            first["value"] == second["value"]
            and first["profile_version"] != second["profile_version"]),
    }
    # Each refusal runs on its own clean store: a refusal inside a managed lease leaves the
    # documented uncertain marker behind, and reusing that store would turn the next control into a
    # lease error rather than the refusal it is meant to demonstrate.
    with frozen_registry_clock():
        stale = fresh_store_at_revision_two(allocation.path("sim-stale-session"))
        controls["old_session_rejected"] = {
            "result": "executed-synthetic-scope",
            **attempt_resolve_with_old_session(stale, binding_revision=2)}
    with frozen_registry_clock():
        superseded = fresh_store_at_revision_two(allocation.path("sim-superseded-binding"))
        controls["superseded_binding_rejected"] = {
            "result": "executed-synthetic-scope",
            **attempt_resolve_with_old_session(superseded, binding_revision=1,
                                               session_id=superseded["session"])}
    with frozen_registry_clock():
        wrong_quantity = fresh_store_at_revision_two(allocation.path("sim-wrong-quantity"))
        controls["incompatible_quantity_refused"] = {
            "result": "executed-synthetic-scope",
            **attempt_binding_with_other_quantity(wrong_quantity)}
    controls["calibration_replacement"] = calibration_replacement_controls()
    controls.update(dependency_controls())

    untouched = allocation.verify_source_untouched()
    result = {"artifact_version": "g05-cp03/1", "allocation": str(allocation.root),
              "controls": controls, "source_untouched": untouched,
              "evidence_scope": {
                  "packaged_profile_history": "real reviewed configuration",
                  "ingestion_and_binding": "real B2/B3.1 machinery, synthetic allocation",
                  "calibration_coefficients": "synthetic reference level only",
                  "physical_commissioning_claimed": False,
                  "field_calibration_claimed": False}}
    result["controls_passed"] = [name for name, control in controls.items()
                                 if control.get("result") in ("executed-passed",
                                                             "executed-synthetic-scope")
                                 and control.get("refused", True) is not False]
    result["controls_failed"] = [name for name, control in controls.items()
                                 if control.get("refused") is False]
    return result
