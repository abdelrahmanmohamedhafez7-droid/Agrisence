"""G05 vocabulary: MOD identities, evidence classes and the flags this cycle may not move.

The evidence classes matter more than the names. G05 executes some controls on the real accepted
implementations (with synthetic reviewed candidates), some only at reference level, and some not at
all because the environment lacks the runtime. Collapsing those into "passed" is the failure this
cycle exists to avoid, so every control result carries its class.
"""
from __future__ import annotations

CAMPAIGN = "GC-G05-S01"
ENTRY_HEAD = "13108085c9994c9c444c1faa1423177ae1b48f5e"

# --------------------------------------------------------------------------- #
# Evidence classes
# --------------------------------------------------------------------------- #
#: The accepted implementation ran and the assertion held.
EXECUTED_PASSED = "executed-passed"
#: The accepted implementation ran and the assertion failed. A report, not a pass.
EXECUTED_FAILED = "executed-failed"
#: The mechanism ran but on a synthetic reviewed candidate / synthetic allocation, so the result is
#: evidence about the *lifecycle*, never about scientific validity or field commissioning.
EXECUTED_SYNTHETIC_SCOPE = "executed-synthetic-scope"
#: The accepted implementation refuses because a dependency or runtime is absent from this
#: environment. Recorded as a blocker; never counted as a pass.
ENVIRONMENT_BLOCKED = "environment-blocked"
#: No control was written for this requirement. Never counted as a pass.
NOT_EXECUTED = "not-executed"

RESULT_CLASSES = (EXECUTED_PASSED, EXECUTED_FAILED, EXECUTED_SYNTHETIC_SCOPE,
                  ENVIRONMENT_BLOCKED, NOT_EXECUTED)

# --------------------------------------------------------------------------- #
# V4 §4.2.5 acceptance matrix
# --------------------------------------------------------------------------- #
MODS: dict[str, dict] = {
    "MOD-01": {"title": "Register candidate; reject wrong digest / feature / class / shape / "
                        "runtime while active version and history stay unchanged",
               "cp": "CP01"},
    "MOD-02": {"title": "Compatible candidate activation, real routing, rollback with the same "
                        "stable client envelope and the actual version recorded",
               "cp": "CP01"},
    "MOD-03": {"title": "R1-R5 compatible reviewed candidate plus actual consumer routing, explicit "
                        "selection and rollback with the pinned original protected",
               "cp": "CP02"},
    "MOD-04": {"title": "Add a test rule node/dependency; reject cycles, missing prerequisites, "
                        "incompatible inputs and unsafe ordering; six journeys unaffected; no "
                        "editable safety bypass",
               "cp": "CP02"},
    "MOD-05": {"title": "Changed sensor calibration/binding/version through real ingestion and the "
                        "consumer boundary, with historical evidence unchanged and the old session "
                        "rejected",
               "cp": "CP03"},
    "MOD-06": {"title": "Suspend an optional sensor, omit a required one: independent components "
                        "continue, dependent ones are explicitly unavailable, no fake data",
               "cp": "CP03"},
    "MOD-07": {"title": "Attempt to remove an active, rollback or referenced artifact or an unsafe "
                        "binding: refused, audit and history preserved, safe retirement tested",
               "cp": "CP01/CP02/CP03"},
    "MOD-08": {"title": "Change a transport/client adapter against the same versioned fixtures: same "
                        "domain results, unknown/incompatible versions rejected, no hidden "
                        "downgrade",
               "cp": "CP04"},
    "MOD-09": {"title": "Concurrent activation, in-flight requests, rollback and restart: one "
                        "consistent version per operation, no corrupted history, no authority "
                        "promotion",
               "cp": "CP05"},
    "MOD-10": {"title": "Replacement with a missing dependency or incompatible quantity: fail closed "
                        "only the dependent component, required safety inputs block operation",
               "cp": "CP03/CP05"},
    "MOD-11": {"title": "Permission, scope and simulation-versus-physical boundaries: untrusted "
                        "users cannot register/activate/delete or cross scopes; no physical "
                        "effects",
               "cp": "CP05"},
    "MOD-12": {"title": "Stable integration snapshot before and after a compatible replacement: no "
                        "required change to unrelated API, client, transport, workflow or "
                        "persistence contract",
               "cp": "CP04/CP05"},
}

# --------------------------------------------------------------------------- #
# A6 operations G05 itself performs (through the accepted managed opener)
# --------------------------------------------------------------------------- #
#: G05 owns no database. Every SQLite open it performs is a *delegated read* of an accepted
#: producer's (or F02's) store, named for that producer so the census cannot mistake it for G05
#: state authority.
OP_G05_G03_STAGE_READ = "g05-g03-stage-read"
OP_G05_G04_ALERT_READ = "g05-g04-alert-read"
OP_G05_F02_BOUNDARY_READ = "g05-f02-boundary-read"

G05_OWN_OPERATIONS: tuple[str, ...] = ()
G05_DELEGATED_OPERATIONS = {OP_G05_G03_STAGE_READ: "G03", OP_G05_G04_ALERT_READ: "G04",
                            OP_G05_F02_BOUNDARY_READ: "F02"}
DECLARED_OPERATIONS = tuple(G05_DELEGATED_OPERATIONS)

# --------------------------------------------------------------------------- #
# Flags: carried, not negotiable in this cycle
# --------------------------------------------------------------------------- #
FLAGS = {
    "G01_ACCEPTED": True,
    "G02_ACCEPTED_BOUNDED": True,
    "G03_ACCEPTED": "FALSE_PENDING_CANONICAL_QUALIFICATION",
    "G04_ACCEPTED": "FALSE_PENDING_INTEGRATED_QUALIFICATION",
    "G05_ACCEPTED": "FALSE_PENDING_CENTRAL_REVIEW",
    "G06_STARTED": False,
    "TERM1_ACCEPTED": False,
    "GATE_SW_ACCEPTED": False,
    "GATE_FULL_ACCEPTED": False,
    "PHYSICAL_ENABLEMENT": False,
}

#: Claims G05 must not make, whatever the controls show.
NOT_CLAIMED = {
    "scientific_release_promoted": False,
    "real_inference_qualified": False,
    "field_calibration_claimed": False,
    "physical_actuation_claimed": False,
    "fcm_or_push_delivery_claimed": False,
    "database_engine_migration_claimed": False,
    "new_registry_introduced": False,
    "arbitrary_plugin_loader_introduced": False,
    "production_gateway_replaced": False,
}
