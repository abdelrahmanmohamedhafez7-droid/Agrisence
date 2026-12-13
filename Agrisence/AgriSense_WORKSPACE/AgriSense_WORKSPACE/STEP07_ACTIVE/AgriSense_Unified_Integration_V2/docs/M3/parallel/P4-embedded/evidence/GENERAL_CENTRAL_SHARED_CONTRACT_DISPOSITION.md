# General Central shared-contract disposition — owner-relayed decision

P4 immutable BASE: ad0ee98dfd76346f7e0e341b0558d8a023cf08d3
Reviewed Central snapshot: 9ac8641548fa4e6702a66afccdb915861015ed92
P4 R4 publication: fdd67321e7bffdab9714f6bfab112d4431992c43
Preserved R5 publication: 34274b7aeeb9283df266818114d7189f2ed88781

Source: General Central decision text relayed by the owner in the P4 review conversation. This records the received decision; it is not a cryptographic signature or new integration qualification.

General Central owns these OPEN fail-closed shared integration dependencies:
- SC01: transmit the complete F01 V3 wrapper, not canonical content alone; verify actual broker-observed bytes with the F01 V3 validator; distinguish content digest from transmitted bytes.
- SC02: project OperationIdentity.operation_version correctly; require causal non-v1 issuance control.
- SC03: reconcile outcome mapping and independent evidence qualification; device quality claims cannot automatically qualify execution.
- SC04: qualify existing V3 operation_evidence admission and distinguish operation-level water delivery from pump state results.

Source-level corrections in the reviewed Central snapshot do not constitute final integration acceptance. BASE F01 V3 remains the development reference. No undocumented alternate firmware message format. No silent adoption of moving Central source. No rebase, backend fixes, merge, A7 reopening, deployment or physical actuation by P4.

Continue independent P4 census and development without waiting for General Central. B/E census dispositions remain qualified closed; C/D/A remain open in R5. CP02 remains gated by independent CP01 review. Firmware contract freeze and live interoperability acceptance remain false until General Central issues an exact accepted F04/F05 subject with source/schema pins, broker-observed examples and conformance evidence, followed by P4 compatibility review. Physical qualification is separate.
