# Camera identity and capture: exact structural reference + proposed local contract

BASE F01 _extended_body/_body_v2 and correlate_capture_claims/correlate_image_claims
are pinned in CP05_SOURCE_TRACEABILITY. See exact body fields in paired matrix.
F01 has four structural kinds,not a deployed capture/upload API. CaptureRequest contains
only capture_id/expires_at: no crop/resource/credential/authorization fields are invented
in its body. Wrapper content carries protocol/deployment/node/boot/binding and event
sequence; outer session is separate from JCS(content). Matching-target compares version,
deployment,node,boot,binding,NOT session; authority must separately establish current
session/credentials/recipient and scope. Full wrapper validation never grants permission.
Image bytes SHA256 is different from message content SHA256.

Independent camera provisioning,node/boot/session,credentials/counters,topic ACL and TLS
are required; never use main-node credentials. Current F04 CameraNodeSimulator is a simulation
frame producer and heartbeat path,not connected capture authority or real camera. Its
CAPTURE_ADMISSION_BLOCKER states transport/F02 lack capture consumer and F03 INTENTS
contains only pump_run/pump_stop/window_state. No live endpoint/accepted G03 consumer
exists here. Proposed resource `PROPOSED:camera:plot-1` is LOCAL synthetic ownership,
not a BASE actuator resource or extra wire field. Native configuration stays unresolved.

Proposed admission requires independent authorized current recipient,binding,resource,
complete prevalidated F01 claim,exact capture identity,digest and future G03 sharedgate,
trusted finite time before absolute expiry,local inhibit absent and bounded capacity.
Default live refusal. Duplicate identical capture returns no new output; changed identity
fingerprint under same capture_id conflicts. Reserve before capture adapter. Recheck at
handoff; an inhibit cannot be bypassed with a previously eligible ticket. Bounded journal
retains original identity/evidence; no blind capture/upload replay after restart.
Captured status is a claim,not bytes receipt. Structural durable receipt is also only a
claim until future trusted G03 validates bytes,storage,authority and correlation. No
capture or receipt authorizes inference or physical pump/window commands.
