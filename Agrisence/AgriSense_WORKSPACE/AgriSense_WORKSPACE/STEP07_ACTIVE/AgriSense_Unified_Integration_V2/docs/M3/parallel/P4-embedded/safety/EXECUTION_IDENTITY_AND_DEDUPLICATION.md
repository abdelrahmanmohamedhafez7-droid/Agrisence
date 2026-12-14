# Local execution identity, duplicate safety and crash recovery
Exact issued F01 contentSHA256 distinct from internal F03 submissiondigest and exact
transmittedrawSHA256. Local record binds commandID,operationID/version,exactresource,
node/boot/session/binding/credential,mode/environment,validatedprotocol andcontentdigest.
This reference additionally compares immutable claim fields,not a newwirehash algorithm.

Atomic integrity-protected reservation before any controllerhandoff; versioned schema,
write ordering and corruption/rollback handling needed on actual target. Synthetic in-memory
journal proves only oracle ordering. Durable reservations do not prove exactly-once physical
execution; powerloss at boundary remains ambiguous. Never silently migrate/repair history.

SamecommandID+content/identity -> no newrequest; conflictingcontent refuses. Sameoperation
may legitimately have distinct run/stop IDs and versions; no assumption allversions1.
Resource substitution,obsoleteversion,changedbinding/session/recipient not accepted.
An outstandinguncertain actionblocksnewmotion. Fresh correlatedstop of a knownmockedrun
is distinct from emergencylocalcutoff,which never requires network/newcommand/storage.

Restartbefore durable reservation has no storedattempt and no automatic replay. After
reservation/handoff/unknown result restart isUNCERTAIN and cannot resumeblindly. Late,
foreign,conflicting results donot repair it; independentauthoritative reconciliation
required outside oracle. No productionreenablement method isprovided. Reportedstate is
not backenddomainstate or physicalconfirmation. MQTTQoS1/PUBACK/ACK/persistedID never
establish exactly-oncephysicalexecution. Keep schema/integrity/flashwear requirements CP03.
