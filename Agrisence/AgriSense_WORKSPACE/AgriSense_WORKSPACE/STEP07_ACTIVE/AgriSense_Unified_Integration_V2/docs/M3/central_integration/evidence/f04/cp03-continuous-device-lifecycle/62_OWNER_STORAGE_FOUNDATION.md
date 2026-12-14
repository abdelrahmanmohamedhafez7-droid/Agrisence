# Pump-owner stop-authorization storage foundation — incomplete A2

Entry 82a09c29. Before edits, scope and necessity were recorded in 61. A separate
`pump_stop_authorizations` table is added on clean install and existing-store open;
no event or accounting field is repurposed, and the vent-owned `user_version` is
unchanged. F01, F02, F03 schemas, calculations and thresholds are untouched.

Exact shape is the CREATE TABLE in services/persistence.py: primary authorization_id,
unique request_key; run command, device and domain operation identities; positive
owner_version; creation event, resource, deployment, tenant, node and issuance
session; absolute expiry, request digest, state and created instant. Domain operation
has an enforced foreign key; state has an enumerated check. Existing incompatible
columns, missing FK, request uniqueness or expected checks are refused rather than
adopted. Schema alone does not validate timestamps, identities, lineage or authority.

This is **inert storage only**. There is no owner authorization API, no state writer,
no competing-request fence, no recovery protocol and no change to the F04 stop
refusal. A stored row must not be treated as authorization or proof of execution.
The remaining design must enforce all relevant owner transitions and protective
exceptions transactionally, validate cross-owner lineage, handle unknown publication,
resolve exact replay/conflicts and orphan recovery, and prove multi-instance behavior.
No OWNER-T01–T10 or STOP-01–08 complete is asserted.

`junit-owner-storage-foundation.xml`: 3 passed (clean/reopen, upgrade preserving
actual operation and event history, incompatible storage refusal; duplicate request and
orphan FK negatives). `junit-owner-storage-focused-regression.xml`: 88 passed,
including those three, pump simulation and vent migration focused populations.
Neither is final regression; no full pump-owner or storage population is claimed.
F04 gate stays closed. OE03/OE10, measurement qualification and lifecycle remain open.
No canonical runtime qualification, physical actuation or deployment is claimed.
