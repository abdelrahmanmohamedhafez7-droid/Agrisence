# Team return: as-built, pin/bus and calibration records
Blank templates are intentionally UNRESOLVED_NOT_APPROVED. Fill actual facts, attach
immutable file hashes/source identities, and obtain qualified specialist+owner review.
Do not change null to approved from wiring report or a successful host parser test.
No synthetic measured calibration example is supplied. Existing wiring report does NOT
authorize energizing loads. CP03 creates no electrical acceptance.

1. Export all26 intended entries with actual part, board variant/revision, quantity,
   substitution rationale, serial/asset and exact matching manual. Record absence too.
2. Supply schematic/netlist and annotated photos showing both boards, power/grounds,
   buses, output isolation/protection, independent feedback and mechanical arrangement.
3. Complete each pin direction, safe INACTIVE state, polarity, reset/boot/strap behavior,
   logic compatibility, ADC/WiFi coexistence, bus addresses, register definitions and
   decoding with manual revision. No universal safe-low or assumed default pin map.
4. Provide measured power/load and protection review, output-disconnected bench plan,
   cutoff and fuse/suppression evidence appropriate to actual circuit, qualified reviewer.
5. For each channel calibration provide every CALIBRATION_RECORD_TEMPLATE.record field;
   include raw source samples/time/unit/reference instrument traceability, uncertainty,
   method/profile/version approval and limitations. Raw trials cannot self-approve coefficients.
6. Return proposed firmware source commits, independent main/camera build metadata,
   host/target results, fault/clock/reboot logs, and list all unresolved capabilities.
   No flashing/operation is authorized by submitting these documents.

Board acceptance M4-A01/C01; sensor calibration M4-A02/C02; actuation C04/C05, camera
C03, full prototype C06, release M5 remain independent gates. Detailed transitions CP04,
camera/indicator lifecycles CP05 not completed by these architecture templates.
