# General Central TTL-01 disposition (owner-relayed decision)

P4 reviewed subject: 6e12df64ea821703b0d2c5376fa097082bc54d6e
General Central reviewed execution subject: 746dea11b04f205ecf9b19954c90df2769c670ba
Affected adapter blob: 39f9767c8d43aee2ffc176755b63dcd3350e45a7

Source verification CONFIRMED; runtime reproduction NOT_YET_ESTABLISHED.
Responsible owner: GENERAL_CENTRAL. Closure gate: F04_CP03_SC01.
Status: OPEN_FAIL_CLOSED. Not a separate phase. P4 independently verified the indicated blob and property-construction exception fallback on the exact reviewed subject.

Required General Central correction and controls: refuse before transmission if required MQTT5 expiry properties cannot be constructed; never silently downgrade expiry guarantees; verify broker-observed remaining TTL; inject property-construction failure and prove no outbound PUBLISH; preserve independent device-side expiry validation and durable command identity; distinguish definite pre-transmission refusal from indeterminate delivery.

P4 continues independent design with TTL-01 open until exact accepted shared-contract issuance. No P4 backend modification, rebase, contract freeze or physical actuation. This is a record of the decision supplied by the owner, not a signed General Central artifact or a new runtime test.
