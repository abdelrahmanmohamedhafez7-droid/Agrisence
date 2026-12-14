# CP06 dependencies and limitations

Python stdlib plus actual rfc8785==0.1.4 is required for finite strict-wire tests. The existing private /tmp/cp02-venv runtime was reused without installing dependencies; system Python lacks RFC8785. Missing required runtime blocks checks and exits 2; a failed dependency is not a pass. Supplementary local runtime is not canonical-runtime acceptance.

No accepted prior verifier/campaign was rerun. CP01–05 acceptance is reused only within documented scope. Central Git-package checks historically requiring unavailable pinned objects are not represented as executed; CP06 independently checks available source/tree/manifest pins and historical bytes. Host cases use exact accepted inert models with synthetic contexts, not production authentication, durable media, JPEG, inference, target firmware or hardware. No defect in an accepted model has been demonstrated by the new suite; test-draft assumptions were corrected without editing accepted model bytes.

All target build/device/physical measurements remain NOT_ESTABLISHED; SC01–04/final shared source/canonical runtime/G03/G04/F05 pending. TTL-01 supplementary accepted only; local absolute expiry remains mandatory. No GPIO/serial/network services/broker/db/pump/camera/live upload used. Publication is Central-only. No CP07, freeze, lane or project acceptance claimed.
