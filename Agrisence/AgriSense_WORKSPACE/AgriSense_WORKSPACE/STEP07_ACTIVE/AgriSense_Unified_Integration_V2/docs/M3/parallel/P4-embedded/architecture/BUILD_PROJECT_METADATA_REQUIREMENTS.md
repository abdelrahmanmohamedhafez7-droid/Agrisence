# Required team source/build return — separate record per project
Return: board_identifier,board_revision,framework,framework_version,compiler_version,
toolchain_version,library_versions,dependency_lock,build_configuration,source_commit,
binary_hash,build_log. Include main vs camera role, full dependency lock hashes, sdkconfig/
board environment, reproducible host OS+commands, actual exit status, map/memory/stack data,
artifact SHA256 and raw logs. No binaries or measured results manufactured here.

Also return exact source layout/interface implementation, secure provisioning references
(no secrets), raw manual-backed driver tests, CP02 vector results on actual toolchain,
reconnect/reboot/time/expiry/queue/storage fault evidence, safe output-disable build proof,
known limits and independent review. Host parser pass is not target compilation, and
compilation is not hardware compatibility/physical commissioning. Keep credentials,
private keys and image buffers out of source/logs; source identity and actual binary hash
must agree. M4-A05 and M5 release/commissioning gates remain external and OPEN.
