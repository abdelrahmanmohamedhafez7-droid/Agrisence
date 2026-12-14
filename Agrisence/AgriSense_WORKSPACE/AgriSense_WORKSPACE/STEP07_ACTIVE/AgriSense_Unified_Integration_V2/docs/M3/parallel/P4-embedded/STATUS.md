# P4 CP03 architecture candidate

## CP03 R1 — current architecture development candidate

CP01 and CP02 accepted; immutableBASE ad0ee98dfd76346f7e0e341b0558d8a023cf08d3; authoritative entry
6e12df64ea821703b0d2c5376fa097082bc54d6e. CaseB verified exact entry/tree/parent/BASE ancestry,
185manifest entries and binary-safe8path Central recovery; no prior census/campaign reopened.

CP03 A–H complete: all26intended components and10separate unconfirmed additions;
15simulator channels exact IDs/units,NOT physical assignments;0verified asbuilt;
owner's wiring report OWNER_REPORTED only. Native registers,GPIO,polarity,scaling,
profile/calibration and actual board/build evidence unresolved by design.
Start: HARDWARE_MEASUREMENT_AND_BINDING_MATRIX.md, AS_BUILT_AND_CALIBRATION_TEMPLATE.md,
FIRMWARE_ARCHITECTURE_AND_SOURCE_LAYOUT.md. hardware/ contains driver/binding/asbuilt
templates; architecture/ contains13main,9camera,4pure shared proposed modules,interfaces,
nonblocking scheduling,persistence,powerloss/fault boundaries,framework/build requirements,
exact M4-A01–05/M4-C01–06/M5 5.01–5.05 traceability and OPEN external gates.
No substitute production firmware project/source or target toolchain installed.

Actual new stdlib Python3.11.2 host checks: 314executed/314passed/0failed/0skipped/0blocked,
including20meaningful negative controls and original source/accepted byte preservation.
Recorded categories remain separate:628CP01 host,91CP02 Arena package,28Central schema.
No CP02 rerun. Accepted malformedUTF8 vector remains exactonebyte ff,hash
a8100ae6aa1940d0b663bb31cd466142ebbdbd5187131b92d93818987832eb89.
SC01–04 OPEN fail-closed; TTL-01 OPEN_SHARED_TRANSPORT_REVIEW separately; G03/G04/F05
pending, native/physical qualification NOT_ACCEPTED. Local expiry and eligibility fail
closed independently; publish success not TTL/physical proof. Detailed resource transitions
CP04 and camera/indicator lifecyclesCP05 not completed here.

CP01_ACCEPTED=true
CP02_ACCEPTED=true
CP03_ACCEPTED=false
CP04_AUTHORIZED=false
FIRMWARE_CONTRACT_FREEZE=false
LIVE_INTEROPERABILITY_ACCEPTED=false
LANE_ACCEPTED=false
PROJECT_ACCEPTED=false
STATUS=CP03_LOCAL_CANDIDATE_READY_FOR_INDEPENDENT_REVIEW
NEXT_ACTION=P4_CP03_INDEPENDENT_CENTRAL_REVIEW

No push/merge/PR,shared production changes,firmware implementation,flash,deployment,
physical operation or A7rerun. STOP for independent Central review; publication/acceptance
Central-owned. Incremental patch preferred; cumulative recovery artifact and exact ff
vector exported separately with binary hashes/hex/base64 and verified final trees.


## Independent P4 Central decision — CP03 architecture acceptance

CP03 is ACCEPTED for architecture DESIGN ONLY, with documented qualifications. Exact candidate: `69deaec51a93cb02a1953c3a9ddecd7ae5ddb73f`, tree `69e3ca94309bb5c87d11e977b13a98b7c6a805f4`. See `evidence/CP03_INDEPENDENT_CENTRAL_ACCEPTANCE.json`. All 216 candidate manifest entries verified after recovering the original one-byte malformed UTF-8 vector from the accepted CP02 subject. Central verified 15 source pins, actual hardware/simulator/plan/model comparisons, and executed 22 bounded helper/mutation checks (17 negative). Arena's 314 recorded checks (312 unique identifiers) are preserved and were not all independently rerun. No actual target build or as-built qualification. The General Central TTL-01 decision is recorded at `evidence/GENERAL_CENTRAL_TTL01_DISPOSITION.md`; TTL-01 is OPEN within F04_CP03_SC01. SC01–SC04 and G03/G04/F05 remain pending; no contract freeze or live interoperability. CP04 mock-only actuation and local safety contracts and host reference verification are authorized. No physical operation, flashing, production firmware/source modification, rebase, deployment, merge or Arena push.

STATUS=CP03_ACCEPTED_ARCHITECTURE_DESIGN_WITH_DOCUMENTED_QUALIFICATIONS
NEXT_ACTION=P4_CP04_ACTUATION_AND_LOCAL_SAFETY
CP01_ACCEPTED=true
CP02_ACCEPTED=true
CP03_ACCEPTED=true
CP04_AUTHORIZED=true
LANE_ACCEPTED=false
PROJECT_ACCEPTED=false
FIRMWARE_CONTRACT_FREEZE=false
LIVE_INTEROPERABILITY_ACCEPTED=false

<div dir="rtl">
تم اعتماد تصميم المعمارية فقط بتحفظات موثقة، والمرحلة التالية تصميم عقود التحكم والحماية المحلية واختبارها باستخدام المحاكاة دون تشغيل الأجهزة.
</div>
