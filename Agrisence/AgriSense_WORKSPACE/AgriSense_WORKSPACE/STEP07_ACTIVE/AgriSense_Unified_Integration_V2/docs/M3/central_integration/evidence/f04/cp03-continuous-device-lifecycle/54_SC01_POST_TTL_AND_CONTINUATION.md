# Post-TTL SC01 rerun and finite continuation

At executable candidate ac6b767bef58e2ada84ef8b12342053e40970d37 / tree
52ed17783a9853117bcbe37e974f6d6544e16d68, the four normal F01 device-side wrapper
controls and strict G7p_1 were rerun after changes to their consuming transport/gateway:
`junit-sc01-after-ttl-batch.xml` records 5 passed, no skips. This is not a full frozen
regression. No protected historical pin was changed.

Remaining execution diagnosis (not a claim that the contract is impossible):
F04 `DomainReconciliationCoordinator.correlate` resolves pump commands through a
preparation keyed by the command request; it does not currently perform the original-run
stop checks. F03 `ConnectedIrrigationAdapter._send_stop` has the actual original-run
link, resource and creation-event checks and calls the domain transition at its supplied
expected version, but it is a distinct consuming path from F04's broker dispatch.
F01 stop parameters are empty, while F03 durable parameters contain correlation. A
safe continuation must project only at wire construction AND enforce equivalent
original-run/owner-version checks before F04 broker dispatch; merely projecting would
allow a previously unbuildable, uncorrelated stop to reach the network. Wrong-run and
wrong-resource connected controls are mandatory.

F01 operation evidence has no outcome. F03 currently synthesizes completed, while the
F04 gateway passes the wire kind to a durable selector whose row kind is result. Safe
continuation must distinguish operation measurement and actual device result, maintain
legacy receipt IDs and exact replay, and avoid selecting arbitrary contradictory rows.
Existing OE fixture manually calls acknowledge/start/stop and calculates water from a
reservation; it cannot support the requested independent lifecycle claim.

The previously recorded A5 source pins are historical. The prior authorized SC03
checkpoint changed f03_inbox.py; no pin is disabled or overwritten here. A separate
qualified amendment and full regression remain required. Other exact blockers and
scope limits remain in 49. No final regression, T01–T12 complete mapping, P4 change,
canonical-runtime acceptance, merge, deployment or physical actuation is claimed.
