# F01 / F02 — identity measurement and attempt-root contract

## F01: four distinct records

1. **Pinned-file verification** reads a relative-path-to-SHA256 allowlist and returns measured digests under those same file paths. Recipe pins (four) and archive pins (eleven) remain independent; the runtime `.pth` hash is also a file pin.
2. **Native measurement** traverses actual regular files under the attempt runtime tree and computes bytes' SHA-256. Its sole schema is `cp01b-r1-native-logical-map-v1`, an exact map of seven logical keys (`python`, `libssl`, `libcrypto`, `sqlite`, `zlib`, `libGL`, `libGLX`) to measured 64-character lowercase digests. Paths are recorded separately; they cannot be mistaken for digest values. `distutils-precedence.pth` is not a native object and is pinned separately.
3. **Historical comparison** compares only the four preserved historical binary digest observations (Python, libcrypto, libGL, libGLX) and labels each equality as informational (`acceptance_gate: false`). It is not a current candidate pin.
4. **Candidate identity** records the fixed candidate HEAD and tree supplied by the attempt contract and independently rederived from the repository, plus attempt ID and the complete measured native map/digest. A caller-supplied map cannot substitute for measurement.

The `linkage.inspect()` consumer and authority context consume the same logical-map schema. Static ELF metadata is explicitly `STATIC_ELF_METADATA_PASS`; dynamic loader resolution is not measured and remains a future live-loader requirement (actual interpreter/module resolution, selected inode/file digests, no global/system fallback, and process environment/cwd evidence). A static `readelf` result must never be reported as live loader success.

The corrected native and general file-pin tests use real disposable file contents and exercise missing, altered, malformed, unexpected-key, out-of-root symlink, symlink-loop, unapproved SONAME, valid direct versioned SONAME, and changed expected-candidate digest failure paths. Each failure is raised by the measuring/verifying consumer, not by a mock.

## F02: one attempt/runtime contract

- `attempt_root` is one canonical absolute directory, not a symlink, owned by the current user and mode `0700`.
- The only runtime root is `attempt_root / "runtime"`, itself a real owner-owned mode-`0700` directory and not a symlink. Every required native artifact has a fixed relative path below that child.
- A trusted outer `AttemptContract` binds the exact root path, unique attempt ID, candidate commit/tree and literal runtime-relative path `runtime`. A private `.cp01b-attempt.json` marker must exactly repeat this contract (regular file, owner-only mode `0600`). The marker is a consistency check, **not** cryptographic authority; it must not be accepted without the trusted outer contract.
- Substituting a sibling attempt, changing marker ID/head/tree, changing runtime path, using a noncanonical root, or omitting/changing the runtime child fails before native measurement.
- Native symlink policy permits only one direct sibling hop to a versioned target with the matching ELF SONAME stem; target must remain under runtime and be a regular owner-owned file. Chains, loops, escapes, arbitrary roots, non-versioned names and symlinks for other artifacts fail. The resolved target path and target bytes' digest are included in the measured identity. The later expected native map binds those bytes to the trusted candidate measurement.
- Four exact host-library symlinks from the frozen shell recipes (`liblzma`, `libffi`, `libX11`, `libXext`) are separately checked by `verify_host_link` against exact source-derived absolute target paths. That exception is not available to candidate native artifacts.

A future accepted outer process must provide the contract from a trusted signed/approved execution context. The local helper intentionally has no Central key and cannot create authorization. The current control-only substitute path never creates a runtime and cannot dispatch the future build or app-mode commands.
