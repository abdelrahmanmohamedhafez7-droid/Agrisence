"""A6 census for the G05 campaign.

G05 owns no database. A census of its own opens would therefore be empty, and an empty census is
exactly the vacuous population the accepted A6 instrumentation refuses. What G05 does do is cause
operations on accepted producers' stores, so the campaign declares *those* operations -- under their
owners' own operation identifiers -- and reconciles them with the accepted opener and verdict.

F02's sensor-store opens are deliberately **not** in this population: they are already governed by
the accepted B1/B3 reconciliation exercised in CP03, and re-declaring them here would double-count
one physical open under two campaigns.
"""
from __future__ import annotations

from pathlib import Path

CAMPAIGN_ID = "g05-cp05-a6"


def population() -> dict[str, str]:
    from services.g03 import constants as g03_constants
    from services.g04 import constants as g04_constants

    return {g03_constants.OP_G03_STATE_WRITE: "G03",
            g03_constants.OP_G03_STATE_READ: "G03",
            g04_constants.OP_G04_STATE_WRITE: "G04",
            g04_constants.OP_G04_STATE_READ: "G04"}


def run_a6_campaign(root: Path) -> dict:
    """Perform the delegated reads G05 depends on, then reconcile their population."""
    from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener, reconcile
    from services.g03.store import G03Store
    from services.g04.store import G04Store

    root = Path(root)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    declared = population()
    opener = ManagedSqliteOpener(campaign_id=CAMPAIGN_ID)

    g03 = G03Store(str(root / "g03"), environment="broker", opener=opener,
                   campaign_id=CAMPAIGN_ID)
    g03_path = g03.install()
    jobs = g03.jobs()

    g04 = G04Store(str(root / "g04"), environment="broker", opener=opener,
                   campaign_id=CAMPAIGN_ID)
    g04_path = g04.install()
    alerts = g04.alerts()

    roots = sum(1 for observation in opener.observations if observation.role == "parent")
    expected = opener.declare_expected(operation_ids=tuple(declared), root_count=roots,
                                       child_count=0)
    verdict = reconcile(observations=opener.observations, attestations=opener.attestations,
                        failures=opener.failures, anchor=opener.anchor(), expected=expected)

    observed = sorted({observation.operation_id for observation in opener.observations})
    return {
        "artifact_version": "g05-a6/1",
        "campaign_id": CAMPAIGN_ID,
        "declared_population": {key: owner for key, owner in sorted(declared.items())},
        "observed_operations": observed,
        "population_matches_declaration": observed == sorted(declared),
        "undeclared_operations": sorted(set(observed) - set(declared)),
        "declaration_not_observed": sorted(set(declared) - set(observed)),
        "observation_count": len(opener.observations),
        "attestation_count": len(opener.attestations),
        "failure_count": len(opener.failures),
        "root_count": roots,
        "g03_state": {"path": g03_path, "jobs": len(jobs)},
        "g04_state": {"path": g04_path, "alerts": len(alerts)},
        "verdict_ok": bool(verdict.ok),
        "verdict": verdict.as_json(),
        "own_operations": [],
        "scope": {
            "g05_owns_database": False,
            "stores_created": "allocation-local instances of the accepted G03/G04 schemas",
            "f02_opens": "reconciled by the accepted B1/B3 campaign in CP03, not re-declared here",
            "vacuous_zero_operation_census": False},
    }
