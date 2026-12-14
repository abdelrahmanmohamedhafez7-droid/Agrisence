# Authenticated device reception — bounded connected checkpoint

Entry execution and Central refs matched b2a03c388c82f120fdb692a92e6206cce42b02c9,
tree 44dfd118cd1296a29b38a651f477b8b86ca316e7, parent 67991f9024163073ade916a23b3d515d05e4130c.
Only the two pre-existing root recovery bundles were untracked.

Supplementary rebuild, not P1/canonical: Mosquitto v2.0.23 archive SHA-256
8edc7c2a7e71637795bb697367de08e9d7d00e21f7550adb983859428dafdf42 and cJSON
v1.7.18 archive 3aa806844a03442c00769b83e99970be70fbef03735ff898f4811dd03b9f5ee5
matched the locked prior receipt. Built broker binary SHA-256
 d82d27d2017df9c04a6b2ce668d340e34f518022fa1e02728d934cd565be1135 (different
from prior supplementary binary), plugin SHA-256
7b2ecec4fa64be8c96888124d3928b3fdb3cd58184ce2402c8009c576cc8da33 (matches prior).
Build used node-supplied OpenSSL headers, system shared libraries, local cJSON and the
published F04 plugin build script. Test certificates and stores are ephemeral.

`DeviceMqttReceiver` uses mTLS and the existing F04 broker-origin forwarding parser,
requires the configured gateway certificate principal and exact forwarded/source
node downlink topic, refuses retained messages, and feeds original broker-delivered
bytes to the preserved durable receiver. Its generated ack and result are published to
the actual mTLS uplink. Its trust requires broker-enforced denial of client writes to
the trusted namespace and correct plugin configuration; TLS subscriber identity or
F01 hashes alone are not publisher authentication. A bounded broker harness option
allows each device to read only its own broker-forwarded downlink while denying all
client writes to the trusted namespace. Default harness behavior is preserved.

`junit-device-mqtt-regression.xml`: 96 passed, zero skipped, including four actual
broker/device controls, 22 local receiver controls, existing main-node tests (both
formerly skipped broker controls now execute), owner admission/lineage/binding and
closed stop transport guard. The isolated broker fixture publishes commands directly
as an authenticated gateway solely for receiver qualification: it is not the production
F04 gateway, owner admission or a bypass of its existing gates. The tests receive
actual broker uplink envelopes and compare their original bytes with the device's own
stored and generated evidence. Unauthorized device downlink/trusted-namespace writes
and wrong-node delivery cause no effect; an additional injected envelope exercises the
publisher predicate, not a network authentication claim. A delayed stop A is received
through the broker and refused while B remains running. Replay and expiry are tested
through the broker. No water measurement or accounting is claimed.

Remaining: continuously supervised autonomous timeout and restart recovery; authorized
session/boot replacement; named DEV-F01–F14 completion; host fence and observed/resolved
owner transitions; R06–R08, full owner/stop controls; normal connected owner lifecycle,
independent measurement, exactly one debit, OE03/OE10, supersession and compatibility,
SC/A5/A6 and full regression. Production stop gates remain CLOSED. No P4 wire schema
change is proposed; embedded behavior still requires independent authentication,
atomic target and replay fencing, boot/session fencing, expiry and protective deadlines.
