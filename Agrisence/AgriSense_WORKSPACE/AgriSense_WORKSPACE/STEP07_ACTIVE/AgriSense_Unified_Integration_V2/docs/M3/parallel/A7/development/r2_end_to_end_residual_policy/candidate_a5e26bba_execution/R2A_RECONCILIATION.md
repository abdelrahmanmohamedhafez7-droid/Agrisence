# R2-A coverage reconciliation

Source-derived population: 54 canonical vectors, 51 at the selected version `f01-msg/3.0` (32 accept / 19 reject).

| vector_id | stage | applicability | outcome | executed control | observed outcome |
|---|---|---|---|---|---|
| `command_window_a` | `not_reached_acl_denied` | NONAPPLICABLE_TRANSPORT | reject | A7-R2-A | broker refused (PUBACK 135); not reached |
| `command_window_b` | `not_reached_acl_denied` | NONAPPLICABLE_TRANSPORT | reject | A7-R2-A | broker refused (PUBACK 135); not reached |
| `command_pump` | `not_reached_acl_denied` | NONAPPLICABLE_TRANSPORT | reject | A7-R2-A | broker refused (PUBACK 135); not reached |
| `ack` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `result` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `capture_request` | `not_reached_acl_denied` | NONAPPLICABLE_TRANSPORT | reject | A7-R2-A | broker refused (PUBACK 135); not reached |
| `capture_status` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `image_upload` | `trusted_context.stream_capability` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.stream_capability / admitted=False |
| `image_receipt` | `not_reached_acl_denied` | NONAPPLICABLE_TRANSPORT | reject | A7-R2-A | broker refused (PUBACK 135); not reached |
| `command_pump_stop` | `not_reached_acl_denied` | NONAPPLICABLE_TRANSPORT | reject | A7-R2-A | broker refused (PUBACK 135); not reached |
| `result_pump` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `telemetry` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `heartbeat` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `ack_window_b` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `result_window_b` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `result_pump_stop` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `operation_evidence` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `result_pump_failed` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `result_pump_unknown` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `result_pump_wrong_state` | `trusted_context.f01_validation` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.f01_validation / admitted=False |
| `result_pump_stop_failed` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `result_pump_stop_unknown` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `result_pump_stop_wrong_state` | `trusted_context.f01_validation` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.f01_validation / admitted=False |
| `operation_bad_delivered_ml` | `trusted_context.f01_validation` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.f01_validation / admitted=False |
| `operation_bad_flow_ml_per_min` | `trusted_context.f01_validation` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.f01_validation / admitted=False |
| `operation_bad_quality` | `trusted_context.f01_validation` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.f01_validation / admitted=False |
| `operation_bad_calibration_provenance` | `trusted_context.f01_validation` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.f01_validation / admitted=False |
| `operation_bad_synthetic` | `trusted_context.f01_validation` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.f01_validation / admitted=False |
| `operation_bad_evidence_timestamp` | `trusted_context.f01_validation` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.f01_validation / admitted=False |
| `image_upload_0` | `trusted_context.f01_validation` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.f01_validation / admitted=False |
| `image_upload_1` | `trusted_context.stream_capability` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.stream_capability / admitted=False |
| `image_upload_15728640` | `trusted_context.stream_capability` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.stream_capability / admitted=False |
| `image_upload_15728641` | `trusted_context.f01_validation` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.f01_validation / admitted=False |
| `image_receipt_0` | `not_reached_acl_denied` | NONAPPLICABLE_TRANSPORT | reject | A7-R2-A | broker refused (PUBACK 135); not reached |
| `image_receipt_1` | `not_reached_acl_denied` | NONAPPLICABLE_TRANSPORT | reject | A7-R2-A | broker refused (PUBACK 135); not reached |
| `image_receipt_15728640` | `not_reached_acl_denied` | NONAPPLICABLE_TRANSPORT | reject | A7-R2-A | broker refused (PUBACK 135); not reached |
| `image_receipt_15728641` | `not_reached_acl_denied` | NONAPPLICABLE_TRANSPORT | reject | A7-R2-A | broker refused (PUBACK 135); not reached |
| `utc_min` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `utc_max` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `utc_overflow` | `trusted_context.f01_validation` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.f01_validation / admitted=False |
| `null_scope` | `not_reached_acl_denied` | NONAPPLICABLE_TRANSPORT | reject | A7-R2-A | broker refused (PUBACK 135); not reached |
| `noncanonical_scope` | `not_reached_acl_denied` | NONAPPLICABLE_TRANSPORT | reject | A7-R2-A | broker refused (PUBACK 135); not reached |
| `negative_zero` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `unicode_exponent_safe_integer` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `new_session_same_content` | `trusted_context.session_binding` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.session_binding / admitted=False |
| `v2_not_v3` | `trusted_context.f01_validation` | APPLICABLE_SELECTED_ROUTE | reject | A7-R2-B:live | trusted_context.f01_validation / admitted=False |
| `duplicate_keys` | `trusted_context.raw_json_parse` | NOT_APPLICABLE | reject | A7-R2-A | broker refused (PUBACK 16); boundary raw-parse observed |
| `underflow` | `trusted_context.raw_json_parse` | NOT_APPLICABLE | reject | A7-R2-A | broker refused (PUBACK 16); boundary raw-parse observed |
| `malformed` | `trusted_context.raw_json_parse` | NOT_APPLICABLE | reject | A7-R2-A | broker refused (PUBACK 16); boundary raw-parse observed |
| `run_result_for_stop` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
| `stop_result_for_run` | `trusted_context.accepted` | APPLICABLE_SELECTED_ROUTE | admit | A7-R2-B:live | trusted_context.accepted / admitted=True |
