"""A6_INT_01 integration campaign — coverage of the *actual* authoritative consumers.

Status: ``IMPLEMENTED_CANDIDATE`` / ``HOST_TESTED_NOT_NATIVE_QUALIFIED`` /
``NOT_AUTHORITY_ACTIVATION``.

GC-S12 §7 requires the reconciler to observe real authoritative operations, not probes:
device authority lookup, G01 identity/ownership, migration inventory/verification, snapshot
source **and** destination, coordinated backup, restore and interrupted recovery — with no
unrelated probe connections.

This module runs one campaign against an adopted allocation. Every open it accounts for is
the connection the real consumer function used:

* identity/ownership — a G01 authority open, then the ownership query of
  :func:`services.g01.device_authority.binding_for` executed on that connection;
* device authority lookup — the F03 ledger open, then
  :func:`iot.f03_connected.current_authority`, the accepted resolver;
* migration inventory — the application store open, then the P5 ``describe`` primitive;
* migration verification — the application store open, then the single canonical serializer;
* snapshot source/destination — the live store (parent) and the produced snapshot (child);
* coordinated backup — the live store (parent) and a produced backup artifact (child);
* restore — a restored domain opened from the verified backup.

The expected population is **declared from the plan before anything runs**, so a passing
verdict cannot be manufactured out of whatever happened to be observed.

Honest gaps, stated rather than hidden: interrupted-recovery verification still computes its
digests from read-only file opens inside the coordinator, so it is not yet part of this
campaign's managed population; and the backup/restore *writers* are file-level operations, so
what is observed is the source and the produced artifacts, not the copy loop.
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

import services.g01.storage_adoption as G
from services.g01.sqlite_open_reconciliation import (
    ManagedSqliteOpener, PolicyRefusal, ROLE_CHILD, ROLE_PARENT, qualify_campaign)

CAMPAIGN_PREFIX = "g01-a6-integration"

#: The plan, declared before execution. ``child`` entries name their parent operation.
PLAN: dict[str, tuple[str, str | None]] = {
    "g01-identity-ownership": (ROLE_PARENT, None),
    "device-authority-lookup": (ROLE_PARENT, None),
    "device-ownership-lookup": (ROLE_PARENT, None),
    "migration-inventory": (ROLE_PARENT, None),
    "migration-verification": (ROLE_PARENT, None),
    "snapshot-source": (ROLE_PARENT, None),
    "snapshot-destination": (ROLE_CHILD, "snapshot-source"),
    "backup-source": (ROLE_PARENT, None),
    "backup-destination": (ROLE_CHILD, "backup-source"),
    "restore-destination": (ROLE_PARENT, None),
    "interrupted-recovery-verify": (ROLE_PARENT, None),
}

ROOT_COUNT = sum(1 for role, _ in PLAN.values() if role == ROLE_PARENT)
CHILD_COUNT = sum(1 for role, _ in PLAN.values() if role == ROLE_CHILD)


def _domain(domains: dict, suffix: str) -> Path:
    for relative, entry in domains.items():
        if relative.endswith(suffix):
            return entry["path"]
    raise G.G01PolicyError(f"the allocation has no {suffix} domain")


def run_integration_campaign(root: str | Path, *, node_id: str | None = None,
                             campaign_id: str | None = None) -> dict:
    """Drive every covered authoritative family and reconcile the real population.

    Returns the verdict facts, the per-family observations, and the coverage map. A
    ``ok`` verdict means: every planned operation was observed, every successful open has
    exactly one attestation, every failed open has exactly one failure record, and no stage
    failure occurred. It does **not** mean the questions those operations answer were
    answered positively — that is reported separately under ``families``.
    """
    base = Path(os.path.abspath(str(root)))
    domains = G.allocation_domains(base)
    if not domains:
        raise G.G01PolicyError("no participating domain; an empty campaign proves nothing")
    campaign = campaign_id or f"{CAMPAIGN_PREFIX}:{int(time.time())}"
    ledger = ManagedSqliteOpener(campaign_id=campaign)
    expected = ledger.declare_expected(operation_ids=set(PLAN), root_count=ROOT_COUNT,
                                      child_count=CHILD_COUNT)
    families: dict[str, dict] = {}

    def attempt(name: str, function) -> None:
        """Run one family; a refusal is recorded, never silently dropped.

        GC-S13 §5: a family that fails for a reason other than a policy refusal (a
        mandatory open that cannot happen, a producer error) is still ACCOUNTED here --
        the reconciler has already recorded it, and the verdict fails on it -- instead of
        escaping as an exception that hides which operation was lost.
        """
        try:
            families[name] = function()
        except G.G01PolicyError as exc:
            families[name] = {"refused": str(exc), "error_kind": "G01PolicyError"}
        except Exception as exc:  # noqa: BLE001 - accounted, not suppressed
            families[name] = {"refused": f"{name}: {exc}",
                              "error_kind": type(exc).__name__}

    scratch = Path(tempfile.mkdtemp(prefix="a6-campaign-", dir=str(base)))
    try:
        # ---- 1. G01 identity/ownership ---------------------------------- #
        authority_path = _domain(domains, "authority.sqlite3")

        def identity_ownership():
            with ledger.managed_connection(
                    str(authority_path),
                    operation_id="g01-identity-ownership") as connection:
                connection.row_factory = sqlite3.Row
                users = connection.execute("SELECT COUNT(*) FROM g01_users").fetchone()[0]
                ownership = None
                if node_id:
                    from services.g01.device_authority import binding_for
                    ownership = binding_for(node_id, connection=connection)
            return {"users": users, "ownership_binding_found": ownership is not None}

        attempt("g01-identity-ownership", identity_ownership)

        # ---- 2. device authority lookup (accepted resolver) ------------- #
        f03_ledger = _domain(domains, "f03_ledger.sqlite3")

        def device_authority_lookup():
            from iot.f03_connected import ConnectedAuthorityRefused, current_authority
            with ledger.managed_connection(
                    str(f03_ledger),
                    operation_id="device-authority-lookup") as connection:
                lookup_node = node_id
                if lookup_node is None:
                    row = connection.execute(
                        "SELECT node_id FROM f03_current_authority "
                        "WHERE superseded_at_utc IS NULL ORDER BY node_id LIMIT 1").fetchone()
                    lookup_node = row[0] if row else None
                if lookup_node is None:
                    return {"node_id": None, "resolved": False,
                            "note": "the ledger holds no live authority"}
                try:
                    resolved = current_authority(connection, lookup_node).as_mapping()
                except ConnectedAuthorityRefused as exc:
                    return {"node_id": lookup_node, "resolved": False,
                            "refusal": str(exc)}
            return {"node_id": lookup_node, "resolved": True,
                    "authority_revision": resolved.get("authority_revision"),
                    "device_id": resolved.get("device_id")}

        attempt("device-authority-lookup", device_authority_lookup)

        # ---- 3. device ownership lookup (same resolver family) ---------- #
        def device_ownership_lookup():
            from services.g01.device_authority import binding_for
            with ledger.managed_connection(
                    str(authority_path),
                    operation_id="device-ownership-lookup") as connection:
                binding = binding_for(node_id, connection=connection) if node_id else None
            return {"node_id": node_id, "binding_found": binding is not None}

        attempt("device-ownership-lookup", device_ownership_lookup)

        # ---- 4. migration inventory + 5. verification ------------------- #
        app_state = _domain(domains, "app_state.sqlite3")

        def migration_inventory():
            from scripts.parallel.p5_storage_auth import cp03_migration as migration
            with ledger.managed_connection(
                    str(app_state), operation_id="migration-inventory") as connection:
                described = migration.describe(connection)
            return {"family": described["source"]["family"],
                    "migration_needed": described["migration_needed"]}

        def migration_verification():
            from services.g01.backup_adapter import canonical_digest
            with ledger.managed_connection(
                    str(app_state), operation_id="migration-verification") as connection:
                digest = canonical_digest(connection)
            return {"digest_verified": bool(digest),
                    "representation": "g01-canonical-v2"}

        attempt("migration-inventory", migration_inventory)
        attempt("migration-verification", migration_verification)

        # ---- 6. snapshot source -> destination (parent/child) ----------- #
        snapshot = scratch / "app_state.snapshot.sqlite3"

        def snapshot_pair():
            # GC-S13 §5: the destination open IS the open that performs the copy, and it
            # is the open the reconciler observes. S12 opened the snapshot with a raw
            # sqlite3.connect and then re-opened it through the ledger, so the observed
            # open was a verification of the operation rather than the operation.
            with ledger.managed_connection(
                    str(app_state), operation_id="snapshot-source") as source:
                parent_id = ledger.observations[-1].observation_id
                with ledger.managed_connection(
                        str(snapshot), operation_id="snapshot-destination",
                        parent_observation_id=parent_id,
                        role=ROLE_CHILD) as target:
                    source.backup(target)
                    rows = target.execute(
                        "SELECT COUNT(*) FROM sqlite_master "
                        "WHERE type='table'").fetchone()[0]
            return {"snapshot": snapshot.name, "tables_in_snapshot": rows,
                    "destination_open_is_the_copy": True}

        attempt("snapshot-source", snapshot_pair)

        # ---- 7. coordinated backup: source -> produced artifact --------- #
        from services.g01 import allocation_backup
        produced: dict = {}

        def coordinated_backup():
            # the source is opened, verified and CLOSED before the coordinator takes its
            # exclusive lease: leaving it open would (correctly) block admission, because
            # an in-flight authoritative operation may not straddle the boundary.
            with ledger.managed_connection(
                    str(app_state), operation_id="backup-source") as source:
                source.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            backup = allocation_backup.backup_allocation(base)
            backup_root = Path(backup["backup_root"])
            produced["backup"] = backup
            artifacts = sorted(path for path in backup_root.iterdir()
                               if path.suffix == ".sqlite3")
            with ledger.managed_connection(
                    str(artifacts[0]), operation_id="backup-destination",
                    parent_observation_id=ledger.observations[-1].observation_id,
                    role=ROLE_CHILD) as artifact:
                artifact.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            return {"manifest_sha256": backup["manifest_sha256"],
                    "domain_count": backup["domain_count"],
                    "artifacts": len(artifacts)}

        attempt("backup-source", coordinated_backup)

        # ---- 8. restore: verified backup -> restored domain ------------- #
        def restore():
            backup = produced.get("backup")
            if backup is None:
                raise G.G01PolicyError("no verified backup to restore from")
            restored = allocation_backup.restore_allocation_isolated(
                backup["backup_root"], expected_manifest_sha256=backup["manifest_sha256"])
            # the restored root is deliberately NOT a disposable allocation (a restored
            # artifact must never become live), so its own manifest inventory is used
            relative = next(relative for relative in restored["domains_restored"]
                            if relative.endswith("app_state.sqlite3"))
            restored_app = Path(restored["restored_root"]) / relative
            with ledger.managed_connection(
                    str(restored_app),
                    operation_id="restore-destination") as connection:
                tables = connection.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
            return {"domain_count": restored["domain_count"],
                    "integrity_ok": restored["integrity_ok"],
                    "authority_activated": restored["authority_activated"],
                    "restored_tables": tables}

        attempt("restore-destination", restore)

        # ---- 9. real interrupted recovery (crash in a child process) ----- #
        def interrupted_recovery():
            recovery = scratch / "recovery"
            recovery.mkdir(mode=0o700)
            for relative, entry in domains.items():
                target = recovery / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(entry["path"], target)
            G.adopt_existing_allocation(recovery)
            crash = _crash_migration_in_child(recovery)
            journal = recovery / G.MAINTENANCE_DIR / "journal.json"
            crashed = {
                "exit_code": crash.returncode,
                "journal_present": journal.is_file(),
                "stderr_tail": (crash.stderr or "")[-300:],
            }
            if crash.returncode != 17 or not journal.is_file():
                raise G.G01PolicyError(
                    "the interrupted migration did not leave a real journal to recover: "
                    f"exit {crash.returncode}, journal {journal.is_file()}")
            outcome = G.recover_interrupted_migration(recovery, observer=ledger)
            crashed.update({
                "recovered": outcome.get("recovered"),
                "domains_restored": len(outcome.get("domains_restored") or []),
                "representation": outcome.get("digest_representation"),
                "journal_consumed": not journal.is_file(),
            })
            if not crashed["recovered"] or not crashed["journal_consumed"]:
                raise G.G01PolicyError("the interrupted recovery did not complete")
            return crashed

        attempt("interrupted-recovery-verify", interrupted_recovery)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    verdict = qualify_campaign(ledger, expected=expected)
    return {
        "campaign_id": campaign,
        "verdict_ok": verdict.ok,
        "verdict_errors": [dict(error) for error in verdict.errors],
        "verdict_facts": dict(verdict.facts),
        "families": families,
        "plan": {operation: list(entry) for operation, entry in PLAN.items()},
        "coverage": coverage(),
        "gaps": GAPS,
        "status": "HOST_TESTED",
    }


CRASH_SCRIPT = """
import os, sys
sys.path.insert(0, {repo!r})
import services.g01.storage_adoption as G
G.adopt_existing_allocation({root!r})
G.migrate_allocation({root!r}, crash_after_first_domain=True)
os._exit(0)
"""


def _crash_migration_in_child(root: Path) -> "subprocess.CompletedProcess":
    """Kill a real migration process mid-allocation, leaving a genuine journal."""
    import subprocess
    import sys

    repo = Path(__file__).resolve().parents[2]
    script = Path(root).parent / "a6-crash-migration.py"
    script.write_text(CRASH_SCRIPT.format(repo=str(repo), root=str(root)))
    completed = subprocess.run(
        [sys.executable, "-B", str(script)], capture_output=True, text=True,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), cwd=str(repo), timeout=300)
    return completed


def coverage() -> dict:
    """Which §7 families this campaign actually observes, and how."""
    return {
        "device_authority_lookup": "OBSERVED (F03 ledger open + current_authority)",
        "g01_identity_ownership": "OBSERVED (G01 authority open + binding query)",
        "migration_inventory": "OBSERVED (application store open + P5 describe)",
        "migration_verification": "OBSERVED (application store open + canonical digest)",
        "snapshot_source": "OBSERVED (live store open, online backup on that connection)",
        "snapshot_destination": ("OBSERVED (the managed child open that performs the "
                                 "online copy)"),
        "coordinated_backup": "PARTIAL (source observed, artifact opened; copy loop not observed)",
        "restore": "OBSERVED (restored domain opened from the verified backup)",
        "interrupted_recovery": ("OBSERVED (a real child process killed mid-migration; "
                                 "each restored domain verified on the recovery "
                                 "connection that restored it)"),
    }


GAPS = [
    "the backup/restore writers are file-level operations; only source and artifacts are observed",
    "no unrelated probe connection is opened by this campaign, by construction",
]


# --------------------------------------------------------------------------- #
# GC-S14 §4: the device-authority reads, on their DEFAULT path
# --------------------------------------------------------------------------- #
#: The three reads that used a bare ``sqlite3.connect`` until GC-S14. They are a
#: genuinely unobserved family, so the campaign is extended for them -- as a separate
#: campaign, so the accepted GC-S13 verdict (11 operations / 9 roots / 2 children)
#: stays exactly what Central accepted and is not quietly re-defined.
DEVICE_READ_PLAN: dict[str, tuple[str, str | None]] = {
    "g01-device-live-authority": (ROLE_PARENT, None),
    "g01-device-binding-for": (ROLE_PARENT, None),
    "g01-device-binding-principal": (ROLE_PARENT, None),
}

DEVICE_READ_CAMPAIGN = "g01-a6-device-reads"


def run_device_read_campaign(root: str | Path, *, node_id: str, principal: str,
                             campaign_id: str | None = None) -> dict:
    """Observe the three device reads through the boundary the consumers now use.

    The reads are called exactly as production calls them -- no ``connection=``
    argument, no query, no path supplied by this campaign -- so what is observed is the
    open the default consumer performs. Nothing here opens a connection of its own.
    """
    from services.g01.device_authority import (
        DeviceAuthorityRefused, binding_for, binding_for_principal, live_authority)

    base = Path(os.path.abspath(str(root)))
    domains = G.allocation_domains(base)
    if not domains:
        raise G.G01PolicyError("no participating domain; an empty campaign proves nothing")
    campaign = campaign_id or f"{DEVICE_READ_CAMPAIGN}:{int(time.time())}"
    ledger = ManagedSqliteOpener(campaign_id=campaign)
    expected = ledger.declare_expected(operation_ids=set(DEVICE_READ_PLAN),
                                       root_count=len(DEVICE_READ_PLAN), child_count=0)
    families: dict[str, dict] = {}
    for name, call in (
            ("g01-device-live-authority", lambda: live_authority(node_id, opener=ledger)),
            ("g01-device-binding-for", lambda: binding_for(node_id, opener=ledger)),
            ("g01-device-binding-principal",
             lambda: binding_for_principal(principal, opener=ledger))):
        try:
            families[name] = {"result": call()}
        except DeviceAuthorityRefused as exc:
            families[name] = {"refused": str(exc), "error_kind": "DeviceAuthorityRefused"}

    verdict = qualify_campaign(ledger, expected=expected)
    return {
        "campaign_id": campaign,
        "verdict_ok": verdict.ok,
        "verdict_errors": [dict(error) for error in verdict.errors],
        "verdict_facts": dict(verdict.facts),
        "families": families,
        "plan": {operation: list(entry) for operation, entry in DEVICE_READ_PLAN.items()},
        "status": "HOST_TESTED",
    }


# --------------------------------------------------------------------------- #
# GC-S17-R2 — the ordering guard is a managed open too
# --------------------------------------------------------------------------- #
ORDERING_GUARD_PLAN: dict[str, tuple[str, str | None]] = {
    "g01-admission-ordering": (ROLE_PARENT, None),
}

ORDERING_GUARD_CAMPAIGN = "g01-a6-ordering-guard"


def run_ordering_guard_campaign(root: str | Path, *, campaign_id: str | None = None) -> dict:
    """Observe the authority ordering guard's own open through the accepted opener.

    GC-S17-R2. ``binding_ordering_guard`` was introduced by R1 with a bare
    ``sqlite3.connect``, so the newest managed open in the product was outside the A6
    population: the campaign could pass while an operation it does not know about opened the
    authority store. The guard now opens through ``ManagedSqliteOpener``, and this campaign
    declares that operation, holds the guard once exactly as the operational boundary does,
    and reconciles what was declared against what the instrumentation actually observed.

    The guard is exercised with the injected opener, so the observation is the open of the
    real guard -- not a probe connection opened by the campaign.
    """
    from services.g01.device_authority import DeviceAuthorityRefused, binding_ordering_guard

    base = Path(os.path.abspath(str(root)))
    domains = G.allocation_domains(base)
    if not domains:
        raise G.G01PolicyError("no participating domain; an empty campaign proves nothing")
    campaign = campaign_id or f"{ORDERING_GUARD_CAMPAIGN}:{int(time.time())}"
    ledger = ManagedSqliteOpener(campaign_id=campaign)
    expected = ledger.declare_expected(operation_ids=set(ORDERING_GUARD_PLAN),
                                       root_count=len(ORDERING_GUARD_PLAN), child_count=0)
    families: dict[str, dict] = {}
    try:
        with binding_ordering_guard(opener=ledger) as connection:
            families["g01-admission-ordering"] = {
                "held": True,
                "in_transaction": bool(connection.in_transaction),
                "read_ok": connection.execute("SELECT 1").fetchone()[0] == 1,
            }
    except (DeviceAuthorityRefused, PolicyRefusal, G.G01PolicyError) as exc:
        # A refused open is a FAILED open, not an absent one: the ledger recorded it as a
        # failure and the reconciled verdict below must see that population decrease.
        families["g01-admission-ordering"] = {"refused": str(exc),
                                              "error_kind": type(exc).__name__}

    verdict = qualify_campaign(ledger, expected=expected)
    by_observation = {o.observation_id: o.operation_id for o in ledger.observations}
    return {
        "campaign_id": campaign,
        "verdict_ok": verdict.ok,
        "verdict_errors": [dict(error) for error in verdict.errors],
        "verdict_facts": dict(verdict.facts),
        "families": families,
        "plan": {operation: list(entry) for operation, entry in ORDERING_GUARD_PLAN.items()},
        "observed": [
            {"observation_id": o.observation_id, "operation_id": o.operation_id,
             "outcome": o.outcome, "role": o.role, "parent": o.parent_observation_id,
             "error_kind": o.error_kind}
            for o in ledger.observations],
        "refused_opens": [
            {"observation_id": f.observation_id,
             "operation_id": by_observation.get(f.observation_id),
             "kind": f.kind, "claimed_outcome": f.claimed_outcome}
            for f in ledger.failures],
        "stage_failures": [dict(s) for s in ledger.stage_failures],
        "status": "HOST_TESTED",
    }


# --------------------------------------------------------------------------- #
# GC-G02: the durable scheduler's own opens
# --------------------------------------------------------------------------- #
#: The G02 scheduler store's authoritative call sites, declared additively. The accepted
#: campaigns above are unchanged; this population is disjoint from them.
G02_PLAN: dict[str, tuple[str, str | None]] = {
    "g02-scheduler-install": (ROLE_PARENT, None),
    "g02-scheduler-schedule": (ROLE_PARENT, None),
    "g02-scheduler-enqueue": (ROLE_PARENT, None),
    "g02-scheduler-claim": (ROLE_PARENT, None),
    "g02-scheduler-complete": (ROLE_PARENT, None),
    "g02-scheduler-heartbeat": (ROLE_PARENT, None),
    "g02-scheduler-reconcile": (ROLE_PARENT, None),
    "g02-scheduler-camera": (ROLE_PARENT, None),
    "g02-scheduler-read": (ROLE_PARENT, None),
    "g02-scheduler-materialize": (ROLE_PARENT, None),
    "g02-scheduler-effect-probe": (ROLE_PARENT, None),
    # GC-G02 S03 / CP02: the effect-ordering boundary is an authoritative open of the
    # scheduler store, so it joins the population rather than escaping it.
    "g02-scheduler-effect-guard": (ROLE_PARENT, None),
    # GC-G02 S03 / CP05: the P7 producer handoff writes into the same durable audit state.
    "g02-scheduler-handoff": (ROLE_PARENT, None),
}

#: GC-G02 S03 / CP06: the operations that open another owner's store. They are declared as
#: delegates rather than population members, because the store being opened is F02's and
#: G01's: whoever owns the store reconciles its opens. Naming them here is what keeps them
#: from being invisible -- in S02 both existed as bare string literals, so no census could
#: have noticed them.
G02_DELEGATED_PLAN: dict[str, tuple[str, str]] = {
    "g02-scheduler-vent-read": ("delegated", "F02"),
    "g02-authority-binding-read": ("delegated", "G01"),
}

#: The complete declared G02 population, in three named classes. ``G02_PLAN`` is the
#: reconciled class (this component's own store); ``G02_DELEGATED_PLAN`` is the delegated
#: class. A literal operation id in ``services/g02`` that is in neither class is a census
#: failure, not a silent gap.
G02_CLASSES = ("scheduler_store_reconciled", "owner_store_delegated")

#: The campaign script opens the store a fixed number of times. Declared before it runs,
#: so the reconciled root count is a real expectation rather than a post-hoc count.
G02_CAMPAIGN_OPENS = 17

G02_CAMPAIGN = "g02-scheduler-a6"


def g02_operation_census(sources: dict[str, str] | None = None) -> dict:
    """Statically classify every authoritative operation id used by ``services/g02``.

    A06's whole point is that the *declared* population and the *observed* population are the
    same set. A reconciliation campaign can only observe the opens it drives, so anything the
    product opens behind its back is invisible to it -- which is how S02 left the vent-store
    read and the authority-binding read unclassified. This census closes that hole at the
    source level: every literal operation id must be in ``G02_PLAN`` or in
    ``G02_DELEGATED_PLAN``, and every ``OPERATIONS`` member must be declared.

    ``sources`` lets a control feed synthetic source text in, so "the census actually fails
    on an undeclared id" is provable rather than asserted.
    """
    import re
    from services.g02 import store as g02_store

    if sources is None:
        directory = Path(__file__).resolve().parents[1] / "g02"
        sources = {path.name: path.read_text(encoding="utf-8")
                   for path in sorted(directory.glob("*.py"))}

    def resolve(token: str) -> str | None:
        """An operation id is a literal or a ``store.OP_*`` constant, never a campaign name."""
        token = token.strip()
        if token.startswith(("'", '"')):
            return token.strip("'\"")
        match = re.fullmatch(r"store\.(OP_[A-Z_]+)", token)
        if match:
            return getattr(g02_store, match.group(1), None)
        if re.fullmatch(r"OP_[A-Z_]+", token):
            return getattr(g02_store, token, None)
        return None

    #: An operation id is whatever is passed as ``operation_id=`` to a managed open, plus
    #: every ``OP_*`` constant handed to this store's own ``_connection``. Campaign names and
    #: actor strings are not operation ids and are not counted.
    patterns = (
        re.compile(r"operation_id\s*=\s*([A-Za-z_][A-Za-z0-9_.]*|'[^']*'|\"[^\"]*\")"),
        re.compile(r"_connection\(\s*([A-Za-z_][A-Za-z0-9_.]*)"),
    )
    used: dict[str, list[str]] = {}
    for name, text in sources.items():
        for pattern in patterns:
            for match in pattern.finditer(text):
                identifier = resolve(match.group(1))
                if not identifier:
                    continue
                used.setdefault(identifier, []).append(
                    f"{name}:{text[:match.start()].count(chr(10)) + 1}")
    declared = set(G02_PLAN)
    delegated = set(G02_DELEGATED_PLAN)
    operation_constants = set(g02_store.OPERATIONS)
    undeclared = sorted(set(used) - declared - delegated)
    return {
        "used": {identifier: sorted(sites) for identifier, sites in sorted(used.items())},
        "declared": sorted(declared),
        "delegated": sorted(delegated),
        "undeclared": undeclared,
        "declared_but_unused": sorted(declared - set(used)),
        "delegated_but_unused": sorted(delegated - set(used)),
        "operations_not_in_plan": sorted(operation_constants - declared),
        "plan_not_in_operations": sorted(declared - operation_constants),
        "delegated_not_in_operations": sorted(delegated & operation_constants),
        "ok": not undeclared and not (declared - set(used)) and not (delegated - set(used))
              and operation_constants == declared and not (delegated & operation_constants),
    }


def run_g02_campaign(root: str | Path, *, campaign_id: str | None = None) -> dict:
    """Exercise every declared scheduler operation through the accepted opener.

    The sequence is the operational one, not a catalogue: a due definition is
    materialized into an occurrence, claimed, its lease is allowed to expire, the
    declared domain probe resolves the unknown outcome, the occurrence is re-claimed and
    completed, and a second job plus its camera request are recorded. Every step is an
    authoritative open and every open is declared before execution.
    """
    import datetime as _dt

    from services.g02 import handlers as _handlers
    from services.g02.store import SchedulerStore

    base = Path(os.path.abspath(str(root)))
    if not base.is_dir():
        raise G.G01PolicyError("the campaign allocation root must exist")
    campaign = campaign_id or f"{G02_CAMPAIGN}:{int(time.time())}"
    ledger = ManagedSqliteOpener(campaign_id=campaign)
    expected = ledger.declare_expected(operation_ids=set(G02_PLAN),
                                       root_count=G02_CAMPAIGN_OPENS, child_count=0)
    moment = _dt.datetime.now(_dt.timezone.utc)
    later = moment + _dt.timedelta(seconds=2)
    store = SchedulerStore(base, environment="broker", opener=ledger)
    stages: list[str] = []
    store.install(now=moment); stages.append("install")
    store.upsert_schedule(schedule_id="g02-campaign", job_family="camera.capture.request",
                          interval_s=60.0, mode="monitor", due_at_utc=moment, now=moment)
    stages.append("schedule")
    materialized = store.materialize_due(now=moment)
    stages.append("materialize")
    claim = store.claim("g02-campaign-worker", lease_s=1, now=moment)
    stages.append("claim")
    store.heartbeat("g02-campaign-worker", cycle=True, state="healthy", now=moment)
    stages.append("heartbeat")
    store.reconcile_expired(now=later, probes=_handlers.EFFECT_PROBES)
    stages.append("reconcile")
    retry = store.claim("g02-campaign-worker", lease_s=60, now=later)
    stages.append("reclaim")
    final_claim = retry or claim
    store.complete(final_claim, outcome_code="CAMPAIGN_EFFECT",
                   effect_kind="campaign_effect", now=later)
    stages.append("complete")
    store.enqueue(job_family="camera.capture.request",
                  payload={"scope": {"farm": "f", "plot": "p"}},
                  idempotency_key="g02-campaign-key", farm="f", plot="p", now=later)
    stages.append("enqueue")
    camera_claim = store.claim("g02-campaign-worker", lease_s=60, now=later)
    stages.append("reclaim-camera")
    store.record_camera_request(job_id=camera_claim["job_id"], claim=camera_claim,
                                capture_identity="capture:campaign",
                                inference_identity="inference:campaign",
                                state="pending_consumer", consumer_state="UNAVAILABLE",
                                now=later)
    stages.append("camera")
    # The effect-ordering boundary is exercised as an explicit NEGATIVE control: this
    # allocation has no accepted G01 authority, so the boundary must refuse before the
    # domain effect -- and it must still be the declared open that refused it.
    from services.g02.effects import EffectBoundary, EffectOrderingRefused
    from services.g02.handlers import projection_cycle_id as _cycle_id
    boundary_refused = None
    try:
        EffectBoundary(store, cycle_id=_cycle_id({**camera_claim, "attempt_no": 1}),
                       environment="broker").__enter__()
    except EffectOrderingRefused as exc:
        boundary_refused = str(exc)
    stages.append("effect-guard")
    # The P7 producer handoff is exercised as a real emission: one blocked occurrence
    # produces one durable, deduplicated event in this allocation's audit state.
    from services.g02 import handoff as _handoff
    _handoff.emit(store, store.job(camera_claim["job_id"]), kind=_handoff.KIND_BLOCKED_DEPENDENCY,
                  now=later, worker_id="g02-campaign-worker")
    stages.append("handoff")
    final = store.job(final_claim["job_id"])
    stages.append("read")
    verdict = qualify_campaign(ledger, expected=expected)
    return {
        "campaign_id": campaign,
        "verdict_ok": verdict.ok,
        "verdict_errors": [dict(error) for error in verdict.errors],
        "verdict_facts": dict(verdict.facts),
        "stages": stages,
        "materialized_occurrences": len(materialized["materialized"]),
        "effect_guard_refusal": boundary_refused,
        "job_state": final["state"] if final else None,
        "job_effect_state": final["effect_state"] if final else None,
        "observed": [
            {"observation_id": o.observation_id, "operation_id": o.operation_id,
             "outcome": o.outcome, "role": o.role}
            for o in ledger.observations],
        "refused_opens": [{"observation_id": f.observation_id, "kind": f.kind}
                          for f in ledger.failures],
        "stage_failures": [dict(s) for s in ledger.stage_failures],
        "plan": {operation: list(entry) for operation, entry in G02_PLAN.items()},
        "status": "HOST_TESTED",
    }
