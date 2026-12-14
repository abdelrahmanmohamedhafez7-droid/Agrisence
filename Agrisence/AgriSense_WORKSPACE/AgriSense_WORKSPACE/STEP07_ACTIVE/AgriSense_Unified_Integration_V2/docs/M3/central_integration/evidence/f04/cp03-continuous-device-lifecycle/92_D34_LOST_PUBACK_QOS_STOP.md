# D34: actual STOP PUBACK loss and QoS1 retransmission — bounded

On the normal authenticated MQTT STOP path, this test-only change injects loss at
Paho's decrypted socket-read boundary: the MQTT PUBACK fixed-header byte (`0x40`)
is discarded before Paho's parser, and the connection is closed by the resulting
read error. There was no other outstanding QoS1 sender message at arming. This is
not an exception after a successful PUBACK callback: the sender's applicable
PUBACK was not processed and the transport returned uncertainty. The experiment
only saw and dropped the header byte, not the broker's full PUBACK reason code;
broker acceptance is separately established by the receiver's actual trusted
broker-forwarded STOP and execution. It does not claim packet loss outside this
injected client boundary.

Before reconnect F03 is CLAIMED, reserved, with no SENT instant and owner is
`possibly_sent`. The receiver processes the actual STOP once. Gateway and owner
services are reconstructed, and the **same Paho client** reconnects with broker
session present. Instrumentation sees original PUBLISH `(mid=3, qos=1, dup=false)`
and the library's retransmission `(mid=3, qos=1, dup=true)`, same exact topic and
payload, both with expiry property 60 seconds. Only one application `publish`
invocation occurred. The broker actually forwards the retransmitted payload and
the device's normal MQTT path returns identical durable duplicate evidence; it
has one STOP execution. The original STOP claim is refused for a second
application dispatch. Authenticated duplicate receipts are idempotent; the actual
qualified measurement confirms 140 mL once and STOP authorization resolves.
Recorded values for one run appear in `junit-d34-lost-puback-qualified.xml`.

This is not a claim of one network packet, a real process kill/ownership lease
reacquisition, a different Paho/broker version, delivery after expiry, or full
R06 qualification. The retransmitted expiry property was unchanged by this
Paho version; absolute device expiry remains separately enforced. No newer-run
or expired-command test is inferred from this control. The F03 and owner stores
remain non-atomic; there is no physical delivery claim.

Runtime: supplementary Mosquitto SHA-256
`d82d27d2017df9c04a6b2ce668d340e34f518022fa1e02728d934cd565be1135`, plugin
`7b2ecec4fa64be8c96888124d3928b3fdb3cd58184ce2402c8009c576cc8da33`,
Paho 2.2.0, Python 3.11. `junit-d34-lost-puback-focused.xml`: 80 passed,
zero skipped; `junit-d34-oe01-oe05.xml`: exact OE01 and OE05, two passed,
zero skipped on the same subject. `junit-d34-lost-puback-qualified.xml` records
the exact run and 140 mL confirmation. Initial diagnostic failure is retained:
`unittest.mock` could not delete Paho callback properties during cleanup; the
callback restoration was corrected, not the runtime or the safety assertions.
`junit-d34-lost-puback-retry.xml` is the earlier successful pre-final test subject.

The ten other OE identities previously passed on the preceding executable;
this test-only change warrants the corresponding final-subject run before a
complete same-subject OE claim. Recovery receipt-work, schema lifecycle, final
matrices and canonical runtime remain open. Central promotion remains separate.
