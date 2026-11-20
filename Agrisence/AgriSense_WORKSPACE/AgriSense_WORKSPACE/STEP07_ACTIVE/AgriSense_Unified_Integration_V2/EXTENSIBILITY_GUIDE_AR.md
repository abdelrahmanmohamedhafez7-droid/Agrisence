# دليل التوسّع وإدارة المكونات – AgriSense AI

## 1. الفكرة الأساسية

المشروع أصبح يعتمد على عقود إعدادات قابلة للتحقق بدل توزيع أسماء الحساسات والمحاصيل والملفات داخل الكود. التعديل الطبيعي يكون في ملفات `config/` ثم إعادة تحميل الإعدادات أو إعادة تشغيل الخدمة حسب نوع المكوّن.

**مهم:** المرونة لا تعني أن أي ملف موديل أو أي قراءة عشوائية ستعمل تلقائيًا. كل مكوّن جديد يجب أن يطابق الـ schema والعقد المعلن، وأي تغيير في مدخلات/مخرجات موديل متدرّب يحتاج تحديثًا متناسقًا للـ model config والـ metadata والـ scalers والموديل نفسه.

## 2. إضافة / استبدال / تعطيل Sensor

الملفات:
- `config/sensors_registry.json`: تعريف المصدر، نوعه، حالة تفعيله، والـ features التي ينتجها.
- `config/feature_mapping.json`: ربط كل feature canonical بمصدر أو أكثر ووحدات القياس.

الخطوات:
1. أضف Sensor ID جديدًا تحت `sensors`، مع `enabled` من نوع boolean و`source_type` نصي و`features` قائمة أسماء غير مكررة.
2. أضف مصدره إلى `features.<FEATURE>.sources` مع `sensor_id`, `key`, و`unit` عند وجود وحدة معروفة.
3. لا تغيّر ترتيب `model_contract.features` لمجرد استبدال حساس؛ هذا الترتيب جزء من عقد التدريب.
4. جرّب الإعدادات أولًا باستخدام `SensorsManager` واختبارات `tests/test_sensor_modularity.py`.
5. بعد تعديل ملفات JSON، نفّذ `POST /api/v1/sensors/reload`. هذا يمسح نافذة القراءات لمنع خلط بيانات مصدر قديم بجديد.

القراءة المتداخلة في API تكون مثل:

```json
{
  "timestamp": "2026-11-15T08:00:00+02:00",
  "sensors": {
    "replacement_temp": {
      "Tair": {"value": 25.4, "unit": "°C", "quality": "ok"}
    }
  }
}
```

إذا أضفت feature جديدة إلى مدخلات الموديل، فهذا ليس مجرد Sensor إضافي: يجب إعادة تدريب الموديل وتحديث الـ scaler والـ metadata والـ sequence contract واختبارها كلها معًا.

## 3. إضافة / تعديل / حذف Crop

الملف: `config/profiles_dynamic_draft.json`.

كل محصول يجب أن يحتوي على `metadata`, `supported_environments`, و`environments`. كل بيئة تعرّف `allowed_media` والقياسات والاحتياجات المتاحة. لا تستنسخ حدود محصول آخر على أنها حقيقة للمحصول الجديد.

- `metadata.data_status` يظل غير معتمد حتى يتم توثيق المراجع والتحقق الزراعي.
- كل قياس يحدد `unit`, `methods`, `interpretation`, `status` و`reference_ids` حسب نوعه.
- أضف/عدّل/احذف ملف JSON ثم نفّذ `POST /api/v1/profiles/reload`.
- `ProfileService.upsert_crop()` و`delete_crop()` يوفران تحديثًا ذريًا: يتم التحقق من الملف كاملًا قبل الكتابة، ولا يُستبدل الملف إذا فشل التحقق.
- لا توجد واجهة HTTP عامة للكتابة/الحذف؛ هذا مقصود لتجنب تعديل ملفات الزراعة دون مصادقة. استخدم أدوات إدارة محلية موثوقة أو ملفات الإعدادات.

## 4. إضافة / استبدال ML Model

الملف: `config/model_config.json`، ومجلد الأوزان: `artifacts/`.

كل model role يعرّف `type`, `file`، وعقد المدخلات/المخرجات. الأنواع المدمجة: `catboost`, `keras`, `gru` (alias لـ Keras). يوجد adapter registry في `models/model_adapters.py`.

لإضافة عائلة موديلات جديدة:
1. أنشئ loader يرجع كائنًا يوفّر `predict()`.
2. سجّل النوع باستخدام `register_model_adapter("my_model", loader)` في كود بدء التشغيل/إضافة plugin موثوق.
3. أضف model role أو استبدل ملف role قائمًا في `model_config.json` مع عقد shape الصحيح.
4. حافظ على الـ output contract الحالي: API v1 يتوقع هدفَي `Tair` و`Rhair`، وhumidity scaler الحالي يتوقع عمودَي الهدف.
5. شغّل preflight والاختبارات، ثم اختبر inference على بيانات validation مستقلة قبل تفعيل الموديل.

الموديل الحالي له عقد مدخلات محفوظ: 6 قراءات × 10 Features، كل 5 دقائق، وتنبؤ 10 دقائق. يمكن جعل عدد القراءات والـ features config-driven عند إعادة تدريب كل الأصول وتحديث `artifacts/metadata.json` وscalers و`model_config.json` و`feature_mapping.json` معًا. لا يمكن تغيير عدد features أو ترتيبها مع الاحتفاظ بالموديلات القديمة كما هي.

## 5. BH1750: Lux → PPFD → DLI (Rule 3)

أضيف حقل `lux_series` إلى `POST /api/v1/cycle`. لكل عينة:

```json
{"timestamp":"2026-11-15T08:00:00+02:00","value":20000,"unit":"lux","source":"BH1750"}
```

يستخدم الإعداد الحالي في `profiles_dynamic_draft.json`:

- `spectrum_profile`: `daylight_sunlight`
- `lux_to_ppfd_factor`: `0.0185`
- `status`: `estimated`

المعادلة التقريبية:

`PPFD (µmol/m²/s) = Lux × 0.0185`

مثال: 20,000 Lux ≈ 370 µmol/m²/s.

**هذا معامل تقديري لضوء النهار وليس ثابتًا عالميًا.** الطيف، الزجاج، التظليل، الغبار، مصدر LED واستجابة الحساس قد تغيّر المعامل. للحصول على استخدام زراعي موثوق، قارن BH1750 بمقياس PAR مرجعي في ظروف الصوبة الفعلية، ثم وثّق المعامل ومصدر المعايرة. لا تغيّر الحالة إلى `verified` دون `calibration_reference` موثق.

بعد التحويل، Rule 3 يحسب DLI بالتكامل شبه المنحرف:

`DLI (mol/m²/day) = Σ(PPFD_avg × Δt_seconds) / 1,000,000`

- أرسل `lux_series` أو `ppfd_series`، وليس الاثنين معًا في نفس الطلب.
- يجب أن تغطي السلسلة اليوم/الفترة المطلوبة. الإعداد الافتراضي `24h` ويتطلب تغطية 90% على الأقل، والفجوة بين العينات لا تتجاوز 15 دقيقة.
- ستظهر تفاصيل التحويل في `rule3.details.light_conversion`، ونتيجة التكامل في `rule3.details.dli`.
- الست قراءات المستخدمة في ML (30 دقيقة) ليست سجل DLI يوميًا.
- لا يتم تحويل Lux إلى `Iglob` في عقد الموديل؛ `Iglob` بوحدة W/m² مختلفة تمامًا.

## 6. إعادة التحميل والتشغيل

| المكوّن | طريقة التفعيل بعد التعديل |
|---|---|
| Sensors / Feature Mapping | `POST /api/v1/sensors/reload` (يمسح buffer) |
| Crop Profiles | `POST /api/v1/profiles/reload` |
| Model artifacts / model_config | أوقف Uvicorn ثم أعد تشغيله؛ يلزم preflight وإعادة inference smoke test |
| Light conversion profile | `POST /api/v1/profiles/reload`؛ يستخدم backend قراءة ملف profiles عند كل دورة |

## 7. حدود السلامة الحالية

- Rule 4 يظل يمنع الري إذا لم توجد عتبة موثقة للوسط وطريقة قياس الرطوبة.
- `pump_on` يظل false وControllers في `recommendation_only`.
- لا يوجد اتصال ESP32 أو تنفيذ Hardware في هذه النسخة.
- ملفات المحاصيل والعتبات الحالية ما زالت `draft/unverified`؛ الاختبارات البرمجية لا تحولها إلى توصيات زراعية معتمدة.

## 8. أوامر التحقق

```powershell
python -m pytest -q
python -m compileall -q .
python tools\preflight.py
python tools\smoke_test_api.py
```

نفّذ `smoke_test_api.py` مع تشغيل Uvicorn، ثم نفّذ `POST /api/v1/cycle` خلال 10 دقائق من أحدث قراءة.
