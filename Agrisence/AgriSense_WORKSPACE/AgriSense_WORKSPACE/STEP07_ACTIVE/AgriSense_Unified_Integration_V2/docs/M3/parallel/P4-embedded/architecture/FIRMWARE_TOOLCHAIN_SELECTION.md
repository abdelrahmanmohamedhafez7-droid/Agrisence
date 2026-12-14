# Team-selected framework decision record — no native toolchain qualified

| Option | Suitable use | Required verification, not assumed |
|---|---|---|
| ESP-IDF | native RTOS/event/task and board security integration | exact pinned IDF/compiler/component versions; actual MQTT5 expiry+TLS/secure storage/strict parser/camera driver support |
| PlatformIO + supported ESP-IDF | reproducible environment/board builds with chosen framework | exact platform/framework/toolchain dependency locks and compatible board identifiers |
| PlatformIO + supported Arduino | team familiarity/HAL integration | actual underlying library versions,nonblocking behavior and MQTT5/expiry/TLS constraints; convenience APIs may not suffice |

Recommendation: team choose independently verified supported stack and separate board
build configurations for main HW-620 and camera HW-624. Exact board_identifier, framework
version, compiler/toolchain and dependencies UNRESOLVED until team source/metadata arrives.
Do not select a guessed board definition merely from a marketing name. No firmware skeleton
or framework dependency is installed here, no compiler/build/flash claim.

Mandatory capability proof on chosen stack:
- Explicit MQTT5 and actual Message Expiry support; no silent downgrade/TTL loss. MQTT3.1.1
  cannot carry expiry-bearing contract equivalently. TTL-01 remains General Central review;
  local application expiry independently enforced,clock unavailable inhibits.
- CA+hostname validation,unique device certificates,secure credential storage and revocation.
- Strict bounded UTF8 duplicate-key/nonfinite/Unicode/safe-integer parsing and RFC8785
  canonicalization matching CP02 vectors (not naive sorted JSON); exact SHA256 over content.
- Bounded nonblocking drivers/network/queues/buffers,monotonic deadlines,watchdog and
  atomic powerloss recovery with flashwear policy; no shared mutable device state.
- Actual camera/PSRAM/JPEG support and bounded memory tested on camera board; finalG03 upload
  adapter remains unavailable; no production endpoint guessed.

Conditional build-only examples, in the team's reviewed source tree ONLY:

```sh
# IF ESP-IDF version/board target/sdkconfig/dependencies are pinned and independently reviewed:
idf.py build
# IF PlatformIO environment and dependencies are pinned in the actual team project:
pio run -e '<TEAM_APPROVED_MAIN_ENV>'
pio run -e '<TEAM_APPROVED_CAMERA_ENV>'
```

These are NOT commands executed here, NOT flashing commands, NOT authorization to connect
hardware. Builds must default to physical output disabled; actual flash/provisioning,
output-disconnected bench and programming require separate owner/team approval later.
