# SC01 incremental durable-command correspondence

The adapter now independently reads the F03 durable command and compares the validated
wire command's command/operation/version, node/issuer, resource, intent, parameters and
absolute expiry before sending. Deployment uses the durable command and gateway;
content and wrapper digests remain distinct. The existing outbox authority gate checks
the issuance-session snapshot against current accepted authority; wrapper construction
uses the immutable issuance-session column, not a new caller or session value.

Five controls change a valid F01 command field and recompute both stored content hashes;
all are refused for durable identity mismatch without transport. `junit-sc01-durable-
correspondence.xml` reports 44 passed, including connected lifecycle tests, device-side
wrapper tests and SC02/SC05 controls. These checks do not establish integrity if all
trusted durable records are coordinatedly altered, nor substitute for final regression.
The focused run's executable source was this checkpoint's worktree on parent 3e584448.
