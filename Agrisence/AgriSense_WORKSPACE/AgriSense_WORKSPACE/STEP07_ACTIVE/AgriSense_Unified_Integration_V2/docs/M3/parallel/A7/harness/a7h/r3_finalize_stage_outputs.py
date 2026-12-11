"""Which file records each stage's outcome, in one place.

Phase B requires a package to carry evidence for every mandatory stage of the mode it claims.
That requirement has to name files, and naming them in a second hand-written list would let the
list drift from the stages it is supposed to cover. This mapping is checked against the runner's
own stage tuples at import time: a newly added mandatory stage with no entry here fails loudly
rather than quietly reducing what a package must contain.
"""
from __future__ import annotations

from . import r3_runner

#: Stage name -> the file the stage writes into the run directory.
STAGE_OUTPUT_FILES: dict[str, str] = {
    r3_runner.ST_ENTRY_GATE: "entry_gate.json",
    r3_runner.ST_RUNTIME_QUALIFICATION: "runtime_qualification.json",
    r3_runner.ST_ADAPTER_BUILD: "adapter_build.json",
    r3_runner.ST_NAMESPACE_SETUP: "namespace_setup.json",
    r3_runner.ST_TEST_COLLECTION: "collection.txt",
    r3_runner.ST_TEST_PRODUCER: "producer_execution.json",
    r3_runner.ST_PRODUCER_WRAPPER: "wrapper_reconciliation.json",
    r3_runner.ST_LOGGER: "logger_summary.json",
    r3_runner.ST_LOADED_ADAPTER_BINDING: "loaded_adapter_binding.json",
    r3_runner.ST_POST_REPO_INTEGRITY: "repository_post.json",
    r3_runner.ST_POST_RUNTIME_INTEGRITY: "runtime_post.json",
    r3_runner.ST_SEMANTIC_VERIFIER: "semantic_verifier.json",
    r3_runner.ST_PROCESS_CLEANUP: "process_cleanup.json",
    r3_runner.ST_LISTENER_CLEANUP: "listener_cleanup.json",
    r3_runner.ST_EVIDENCE_SCREENING: "screening.json",
    r3_runner.ST_EVIDENCE_COPY: "evidence_exclusions.json",
    r3_runner.ST_MANIFEST_COMPLETENESS: "manifest_gate.json",
    r3_runner.ST_COMMITTED_ARTIFACT_VERIFICATION: "committed_verification.json",
    # ENCLOSING_PROCESS is not a file the run writes: it is the runner's own judgement of its exit
    # and is recorded inside the Phase A record. It is mapped to the Phase A file so the stage has
    # a required artifact rather than an exception, and Phase B additionally binds the exit value.
    r3_runner.ST_ENCLOSING_PROCESS: "phase_a_outcome.json",
}


def _unmapped() -> list[str]:
    declared = set(r3_runner.READINESS_STAGES) | set(r3_runner.HOST_ONLY_STAGES)
    return sorted(s for s in declared if s not in STAGE_OUTPUT_FILES)


#: A stage with no declared output is a defect in this module, and it is better to fail than to
#: publish a package requirement that silently omits a stage - but failing at import would make the
#: whole harness unimportable, which is a worse failure than the one being reported. The check runs
#: at import and records the verdict; ``mandatory_artifacts_for`` refuses when it is non-empty.
UNMAPPED_STAGES: list[str] = _unmapped()
