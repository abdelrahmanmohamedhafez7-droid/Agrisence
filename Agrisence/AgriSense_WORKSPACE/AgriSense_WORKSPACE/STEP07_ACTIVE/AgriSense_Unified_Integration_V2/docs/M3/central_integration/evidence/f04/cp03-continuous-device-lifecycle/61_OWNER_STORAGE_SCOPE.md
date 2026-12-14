# Owner authorization storage — pre-edit scope and limitations

Entry 82a09c2. Existing pump operation events represent lifecycle effects, and
operation payload/accounting fields represent existing operation state; neither
safely records a distinct pre-execution cross-owner stop authorization. A separate,
owner-specific additive table is therefore selected. Authorized exact source paths:
`services/persistence.py` (additive pump table creation/verification only),
`services/pump_simulation.py` (future bounded owner authorization and transition
semantics), affected `tests/test_f04_*.py` and additive CP03 evidence. No F01/F02,
F03 schema, scientific/threshold/accounting formula or P1/P2/P3/P4 files.

The storage increment alone is inert: no row authorizes dispatch and existing F04
stop gates remain closed. Separate checkpoints must implement transactional owner
validation, fencing and recovery and prove them before enabling network stop.
