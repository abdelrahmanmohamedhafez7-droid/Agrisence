# AgriSense Unified Integration V2 — Windows Step06 Acceptance & Final Handoff

**الحالة: قبول التكامل البرمجي على Windows (Technical Integration Acceptance)، وليس اعتمادًا زراعيًا أو تشغيلًا حقليًا.**  
**المصدر:** نتائج PowerShell التي شاركها مالك المشروع في 16 نوفمبر 2026، جنبًا إلى جنب مع حزمة Step05 + FastAPI compatibility patch.  
**مسار الاختبار المحلي:** `Desktop\system\6\AgriSense_Unified_Integration_V2_Step05_Verified\AgriSense_Unified_Integration_V2`.

## 1. خلاصة القبول التقني على Windows

| الفحص | نتيجة Windows كما وردت في سجل المستخدم | القرار |
|---|---|---|
| Python + isolated environment | Python `3.12.10`؛ `pip check` بدون تعارض | PASS |
| PyTorch + CUDA | `torch 2.11.0+cu128`؛ `torchvision 0.26.0+cu128`، RTX 5050 Laptop GPU و`cuda.is_available=True`؛ حساب مصفوفات على GPU | PASS |
| ML dependencies | TensorFlow `2.20.0`، Keras `3.13.2`، Ultralytics `8.4.192`، CatBoost `1.2.8`، XGBoost `3.1.3`، LightGBM `4.6.0` | PASS |
| Climate preflight | CatBoost inference، GRU عبر TensorFlow، cucumber native ensemble، model contracts و`SHA256 release manifest` | PASS — warning 1 |
| Unified regression | **393 passed, 1 skipped, 1 warning, 0 failed** بعد FastAPI test-only patch | PASS with skip |
| FastAPI route regression | 25 passed، 1 deprecation warning | PASS |
| Live workflow examples | `10/10` لـOpen Field/Greenhouse عبر `http://127.0.0.1:8000` | PASS — simulated inputs |
| Live tomato disease | Early Blight class، confidence `0.538731`، Rule5 `insufficient_data`، HTTP 200، no actuation | PASS integration; disease uncertain |
| Live cucumber disease | Powdery Mildew class، confidence `0.9996`، Rule5 `suitable_per_available`، HTTP 200، no actuation | PASS integration; scientific validation pending |
| Live climate cycles | Tomato: 25.000 °C / 65.540% RH; Cucumber: 24.798 °C / 67.621% RH؛ 6 readings لكل محصول | PASS execution; not predictive-accuracy validation |
| Rule3 reason inspection | `profile_status=unverified`، `readiness=conditional`، temp high، soil not assessed | PASS safety abstention |
| Rule4 explicit irrigation | `blocked_unverified_threshold`، `pump_on=false`، `executed=false`، no ESP32 commands | PASS safety abstention |

**مهم:** `394` هو إجمالي حالات pytest في تشغيل Windows (`393 passed + 1 skipped`)، وليس `394 passed` على Windows. مخرجات `StarletteDeprecationWarning` ليست failure. سبب الـskip المحدد لم يُعرض في السجل ولم يُحقق منه بعد، لذلك لا نختلق سببًا.

## 2. Rule4 — النتيجة النهائية الثابتة

التجربة الأولى لـRule4 رُفضت لأن أحدث قراءة كانت عمرها `677.3` ثانية مقابل حد 600 ثانية؛ هذا رفض صلاحية بيانات، **وليس نجاح اختبار Rule4**. في الاختبار الصحيح جرى حذف قراءات المحاكاة القديمة وإرسال 6 قراءات حديثة، ثم طلب تقييم ري صريح. كانت النتيجة:

```json
{
  "rule": "4_irrigation_greenhouse",
  "status": "insufficient_data",
  "missing": ["verified_moisture_threshold"],
  "details": {
    "threshold_profile_id": "example_peat_perlite",
    "threshold_status": "unverified",
    "decision": "blocked_unverified_threshold",
    "pump_on": false,
    "irrigating_next": false,
    "requires_external_safety_interlocks": true
  }
}
```

أكد حقل `safety` أن `actuator_execution_performed=false`, `pump_command_sent=false`, `esp32_connected=false`. بيانات المحاكاة لا تؤهل أي ري فعلي.

## 3. مصدر وامتداد ملفات الإصدار

- المرجع الأساس: `AgriSense_Unified_Integration_V2_Step05_Verified.zip`.
- تم تطبيق نفس محتوى **Patch FastAPI** الذي ثبته المستخدم على Windows، بتغيير `tests/test_unified_api_phase2.py` و`tests/test_unified_workflow_v2.py` فقط في المصدر، ثم تحديث بصماتهما داخل `SHA256SUMS.txt`.
- لا تغيير في API runtime أو Rules 1–5 أو أوزان المناخ/الأمراض أو Crop Profiles.
- أضيفت وثائق التسليم Step06 وفهرس الدلائل، وتحديث وصفي لـ`RELEASE_INFO.json` وREADME، مع إعادة حساب SHA256 لكل ملف تسليم.
- ملف الـZIP الجديد صورة **مصدر مشروع قابل لإعادة الإنتاج** من Step05+Patch؛ لا يتضمن نسخة Windows `venv` أو SQLite runtime أو سجلات محلية لا يمكن الوصول إليها من هنا. نتائج Windows أدلة أوردها المستخدم، وليست اختبارات أُعيد تنفيذها داخل جهازه من بيئة إنشاء الحزمة.

## 4. شروط ما زالت مفتوحة ولا يمنحها هذا التسليم اعتمادًا

1. **التقييم الزراعي:** Crop Profiles وحدود الري/المناخ `unverified`، Rule3 استشاري وRule4 يحظر الري غير المتحقق منه. يلزم مراجعة مهندس زراعي معتمد وبيانات تربة/ماء/مناخ محلية.
2. **Open Field Weather:** فحص الحرارة الاستشاري غير مكافئ لتقييم الطقس الموسمي الشامل، ولا تصريح زراعة.
3. **Disease models:** اختبار الصورة smoke وليس قياسًا خارجيًا لأداء التصنيف/الدقة/المعايرة؛ tomato validation-blocked وcucumber external-validation pending.
4. **Rule5 management:** فئات 16/16 مغطاة بنيويًا لكن v1.6 ما زال Draft، لا اعتماد مبيدات أو جرعات أو وصفات علاج كيميائي، ولا تشغيل علاج تلقائي.
5. **IoT:** لا يوجد تكليف فعلي للأجهزة ولا safety interlocks حقيقية مثبتة؛ الوضع محاكاة/استشاري.
6. **إدارة التعديلات:** التفعيل المتعدد يتطلب توقف السيرفر؛ لا ضمان ذرّية شامل بين مسارات المناخ وقواعد النظام. لا deploy عبر شبكة قبل تأمين Admin endpoints بالمصادقة والصلاحيات.
7. **اختبار skipped:** لا يزال ينبغي الحصول على سبب التخطي بأمر `pytest -rs` قبل تغيير علامة القبول من technical integration إلى final production qualification.
8. **المقارنة التنبؤية:** لا تثبت أرقام دورة مناخ واحدة دقة موديلات ML؛ القياس يقتضي مجموعة تحقق مستقلة ومقاييس ملائمة.

## 5. خطوات تأكيد الإصدار في Windows

على مجلد مستقل مفكوك من ZIP الجديد (لا تُنسخ فوق الأصل)، وبعد تثبيت المتطلبات في `.venv` منفصلة:

```powershell
$ErrorActionPreference = 'Stop'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$env:KERAS_BACKEND = 'tensorflow'
$env:PYTHONDONTWRITEBYTECODE = '1'
& $Python -m pytest -q -rs -p no:cacheprovider tests tests_disease
if ($LASTEXITCODE -ne 0) { throw 'TEST SUITE FAILED' }
& $Python tools\preflight.py
if ($LASTEXITCODE -ne 0) { throw 'PREFLIGHT FAILED' }
& $Python -m services.guidance_audit
if ($LASTEXITCODE -ne 0) { throw 'GUIDANCE AUDIT FAILED' }
& $Python -m services.unified_release status
if ($LASTEXITCODE -ne 0) { throw 'RELEASE STATUS FAILED' }
Write-Host 'INTEGRATION CHECKS: PASS' -ForegroundColor Green
```

لتشغيل REST API محليًا فقط:

```powershell
& $Python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

لا حاجة لإعادة تشغيل اختبارات Rule4 التي تمسح سجل قراءات السيرفر في بيئة غير مخصصة للاختبار. يجب إيقاف سيرفر الاختبار قبل تغيير أي Registry أو ملف إعدادات.

## 6. تسليم المكونات للفرق التالية

- **Backend/Flutter:** راجع `API_GUIDE_AR.md` و`docs_unified/02_WORKFLOW_10_SCENARIOS_AR.md`، JSON للسيناريوهات في `examples/unified_10_workflow_requests.json`. لا تُظهر `suitable_per_available` كتصريح زراعة أو تشخيص طبي/زراعي مؤكد.
- **Climate/Rules:** راجع `PREPLANTING_WORKFLOW_AR.md` و`docs_unified/04_KNOWN_LIMITATIONS_AND_GATES_AR.md` و`docs_unified/13_UNIFIED_RELEASE_OPERATIONS_AR.md`.
- **Disease/Rule5:** راجع `docs_unified/06_RULE5_MANAGEMENT_V16_AR.md` و`agrisense` registries، واستخدم مخطط الاعتماد المهني قبل أي علاج فعلي.
- **IoT:** المحاكاة فقط؛ راجع `IOT_BASE_GUIDE_AR.md`، ولا تعتمد مخرجات هذه الحزمة كأوامر أجهزة.

**الخلاصة:** الست مراحل **مكتملة كربط وتحقق برمجي تقني على Windows** بالقيود المذكورة؛ **غير مؤهلة كاعتماد زراعي/منتج ميداني/نشر مكشوف على الشبكة**.
