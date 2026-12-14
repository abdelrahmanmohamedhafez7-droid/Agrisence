# P8 CP02-R2 finite correction matrix

**Disposition:** Independent Central granted bounded technical acceptance of the CP02-R2 implementation. Formal CP02 acceptance remains pending records-only closeout and Central adoption. This matrix is not P8 advancement, runtime qualification, staging authorization, or deployment evidence. CP01's accepted manifest and evidence are preserved unchanged; CP02-R1 artifacts remain immutable historical evidence.

| Defect / acceptance control | R2 correction | Regression / evidence |
|---|---|---|
| Invalid timezone `Not/AZone` accepted | Validate with stdlib `zoneinfo`; distinguish invalid name from unavailable zone database | `test_invalid_timezone_name_rejected`; individual R2 focused test result |
| `LD_LIBRARY_PATH=/untrusted` accepted | Reject caller-supplied unverified library roots in complete profiles | `test_untrusted_library_search_path_rejected` |
| `TF_CPP_MIN_LOG_LEVEL=banana` accepted | Restrict to decimal 0–3 | `test_invalid_tensorflow_log_level_rejected` |
| Relative `F04_MOSQUITTO` accepted | Reject unknown/untrusted executable path in complete profiles | `test_relative_mosquitto_executable_rejected` |
| Relative `OPENSSL_CONF` accepted | Reject unknown/untrusted OpenSSL config path in complete profiles | `test_relative_openssl_configuration_rejected` |
| `A3_RUN_ID=../escape` accepted | Enforce bounded ASCII identifier, separators/traversal excluded | `test_traversal_run_identifier_rejected` |
| `validate_configuration(None, ...)` raised `TypeError` | Require a Mapping and return a structured safe failure | `test_non_mapping_configuration_is_structured_and_does_not_raise` |
| Caller-controlled config names/values echoed | Return stable error codes only; omit supplied names and values | Each defect test asserts neither input key nor value occurs in result |
| Incomplete/misleading profile semantics | Four explicit modes: `documentation-template`, `partial-syntax`, `local-preparation`, and `future-staging`; only complete modes enforce fixed/required rules, and none authorize deployment | `test_profiles_require_explicit_profile_and_required_guarded_values`; profile validation tests |
| Unknown cgroup limits inherited host totals | Resolve visible cgroup-v2 hierarchy, preserve finite/unlimited/unknown/malformed states, and refuse host fallback when constraints are unknown | `test_unknown_cgroup_constraints_never_fall_back_to_host_capacity` |
| Missing runtime identity observations | Read interpreter, SQLite/SQLite source ID, OpenSSL, and pinned P1 C02 executable availability without backend/model imports or system changes | `test_runtime_observations_are_read_only_and_do_not_claim_qualification` |
| Host identity confused with runtime qualification | Keep observation state separate; `runtime_qualification` remains `NOT_QUALIFIED` | Runtime tests and resource preflight record |
| Artifact identity omitted byte length/path constraints | Require exact expected length and SHA-256; enforce tracked regular file, non-symlink path, checkout containment and clean Git identity | `test_artifact_length_and_path_safety_are_independently_enforced`; Git identity tests |
| Active manifest stale/incomplete | Rebuild from exact tracked namespace membership; audit per-file mode, length, digest, exact exclusions and no dirty/index delta | `audit_active_manifest`; final manifest audit record |
| Resource-allocation unknowns or per-wheel capacity implied as pass | Preserve unknown as `UNAVAILABLE`; C08 per-wheel stays `NOT_EXECUTED` / unavailable | Resource preflight report; no staging or wheel installation performed |

## Boundaries and separate review observations

- No full backend regression, package installation, native recovery, actual staging, production deployment, merge, owner database access, or physical actuation was run.
- Runtime observations are read-only. No secret store, broker, model, database, or network endpoint was accessed.
- Arena's exact R2 focused run was 37/37 and CP01 regression 28/28. Central's R2 patch-derived execution collected 65 controls: CP01 28 pass, CP02-R2 36 pass, one environment-related `FileNotFoundError` because protected backend `main.py` was absent; authenticated GitHub inspection subsequently confirmed five static source assertions. This is not a complete 65/65 independent executable pass. Central granted bounded technical acceptance; formal closeout is reconciled separately. Arena and Central results remain distinct.
- The known C08 per-wheel 768 MiB check remains unexecuted and unavailable. Runtime and distribution qualification remain unclaimed. No formal M5/final-release acceptance is claimed.
