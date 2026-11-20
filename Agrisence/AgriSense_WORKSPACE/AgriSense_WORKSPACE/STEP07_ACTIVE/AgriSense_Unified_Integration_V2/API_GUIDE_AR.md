# تشغيل وتجربة AgriSense AI API

## 1) البيئة المطلوبة

- Python 3.12.x (الموصى به للمشروع).
- Windows 10/11.
- مساحة كافية لتثبيت TensorFlow.
- ملفات `artifacts/` المرفقة مع المشروع.

من PowerShell داخل مجلد المشروع:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python tools\preflight.py
```

إذا كان PowerShell يمنع تفعيل البيئة، نفّذ في نفس النافذة:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## 2) تشغيل FastAPI

```powershell
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

أو شغّل `run_api.bat`.

افتح:
- Swagger: `http://127.0.0.1:8000/docs`
- Health: `http://127.0.0.1:8000/api/v1/health`
- Model/data contract: `http://127.0.0.1:8000/api/v1/config`

## 3) شكل مدخلات الموديل الثابت

الموديل لا يتغير عند إضافة أو حذف Sensor. يظل محتاجًا بالترتيب التالي:

```text
Tair, Rhair, CO2air, VentLee, Ventwind,
Tout, Rhout, Windsp, Rain, Iglob
```

ويحتاج 6 قراءات متتابعة بفاصل 5 دقائق (التسامح الزمني ±6 ثوانٍ)، ويتنبأ بعد 10 دقائق من آخر قراءة. عند طلب دورة التنبؤ يجب ألا يتجاوز عمر آخر قراءة 10 دقائق.

## 4) تجربة سريعة ببيانات صناعية

بعد تشغيل الـ API، افتح PowerShell آخر داخل المشروع وشغّل:

```powershell
python tools\smoke_test_api.py
```

السكربت يرسل 6 قراءات صناعية مؤرخة بفاصل 5 دقائق، ثم يطلب دورة تنبؤ. هذه القيم للتأكد من ربط الـ API فقط وليست قراءات حساسات فعلية أو معايرة زراعية.

## 5) إرسال قراءة واحدة — التوافق القديم

```json
{
  "Tair": 25,
  "Rhair": 65,
  "CO2air": 500,
  "VentLee": 20,
  "Ventwind": 30,
  "timestamp": "2026-11-14T10:00:00+02:00",
  "external": {
    "Tout": 22,
    "Rhout": 55,
    "Windsp": 2,
    "Rain": 0,
    "Iglob": 300
  }
}
```

## 6) الإدخال المرن الجديد

يمكن إرسال كل Features في `features`:

```json
{
  "timestamp": "2026-11-14T10:00:00+02:00",
  "features": {
    "Tair": 25,
    "Rhair": 65,
    "CO2air": 500,
    "VentLee": 20,
    "Ventwind": 30,
    "Tout": 22,
    "Rhout": 55,
    "Windsp": 2,
    "Rain": 0,
    "Iglob": 300
  }
}
```

أو إرسال قراءات حسب Sensor ID بعد تسجيلها في `config/sensors_registry.json` وربطها في `config/feature_mapping.json`:

```json
{
  "timestamp": "2026-11-14T10:00:00+02:00",
  "sensors": {
    "replacement_temp": {
      "Tair": {"value": 25, "unit": "°C", "timestamp": "2026-11-14T10:00:00+02:00", "quality": "ok"}
    }
  },
  "external": {
    "Tout": 22, "Rhout": 55, "Windsp": 2, "Rain": 0, "Iglob": 300
  }
}
```

الـ Sensor ID لازم يكون مسجلًا ومفعّلًا. الـ envelope الذي يحتوي `value` و`unit` و`timestamp` و`quality` يخضع للتحقق من الوحدة والجودة والتزامن عندما تكون الوحدة محددة في الـ mapping.

## 7) إضافة / استبدال / تعطيل Sensor

1. أضف أو عدّل Sensor في `config/sensors_registry.json`.
2. اربطه بالـ Feature الصحيحة في `config/feature_mapping.json`.
3. لا تحذف آخر مصدر فعال لأي Feature مطلوبة للموديل.
4. لا تغير ترتيب `model_contract.features`.
5. نفّذ:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/sensors/reload
```

سيتم التحقق من الإعدادات ومسح الـ Buffer لمنع خلط قراءات قبل التعديل وبعده.

Endpoints:
- `GET /api/v1/providers`\n- `GET /api/v1/sensors/registry`
- `GET /api/v1/sensors/mapping`
- `POST /api/v1/sensors/reload`

## 8) رفع 6 قراءات دفعة واحدة

استخدم `POST /api/v1/readings/batch` مع Array من 6 قراءات. كل Timestamp يجب أن يكون متتابعًا بفاصل 5 دقائق ضمن ±6 ثوانٍ. يوجد مثال آلي في `tools/smoke_test_api.py`.

## 9) دورة التنبؤ والقواعد

بعد اكتمال 6 قراءات:

```json
{
  "crop": "tomato",
  "stage": "vegetative",
  "environment": "greenhouse",
  "local_datetime": "2026-11-14T10:25:00+02:00"
}
```

أرسلها إلى `POST /api/v1/cycle`.

يمكن إضافة `irrigation`, `soil_moisture`, `water_level`, `ppfd_series`, `devices` حسب عقد Rules. لا ترسل soil moisture أو tank readings إلا بوحدات وطرق قياس صحيحة. Rule 4 يرفض البيانات غير الصالحة أو العتبات غير المعتمدة.

## 10) حدود النسخة

- ملفات المحاصيل الحالية Draft / Unverified؛ النتائج الزراعية استشارية وليست اعتمادًا زراعيًا.
- لا يوجد ESP32 firmware أو Hardware adapter أو تشغيل فعلي للمضخة/الشباك. Controllers تظل recommendation-only.
- لا يوجد مزود طقس فعلي مفعّل افتراضيًا؛ يمكن تمرير external features في الطلب أو تسجيل Provider برمجيًا باسم `weather_api` بعد تفعيله في Registry. لا توجد إحداثيات بيت محمي في المشروع.
- `Iglob` متوقع بوحدة W/m² حسب ملاحظات المشروع؛ لا تستبدله بـ Lux أو PPFD دون تحويل ومعايرة موثقة.
- ترميز `Rain` ووحدات `VentLee`, `Ventwind`, `Windsp` غير مثبتة في metadata/Notebook المرفق؛ يجب مطابقتها مع مصدر الداتا قبل ربط حساسات حقيقية.
- لا تقص القيم التي تتجاوز نطاق تدريب الـ Scaler؛ النظام يعرض Diagnostic Warning ولا يغير المدخلات.
- الاختبارات الصناعية لا تثبت أداء الموديل على بيانات تشغيل مستقلة. يوجد تقييم Test للـ GRU في الـ Notebook، لكن لا توجد نتيجة Test مستقلة واضحة للـ CatBoost النهائي الخاص بالحرارة. لا يوجد في الحزمة Raw training dataset لإعادة حساب تقييم CatBoost.

## 11) الاختبارات

```powershell
python -m pytest -q
```

يجب أن تنجح الاختبارات. اختبار GRU الفعلي يتطلب تثبيت TensorFlow/Keras من `requirements.txt`.

## التخزين الدائم (V1.2.1)

- سجل الضوء PPFD/Lux يُحفظ تلقائيًا في SQLite ويُسترجع ضمن نافذة آخر 24 ساعة في دورات `/api/v1/cycle` التالية. يمكن إرسال عينات جديدة فقط بدل إعادة إرسال السجل كاملًا.
- `PUT /api/v1/irrigation/state`: يحفظ snapshot لحالة الري. يتطلب `crop`، ويمكن تحديد `medium` و`moisture_method`، مع كائن `state`.
- `GET /api/v1/irrigation/state?crop=tomato&medium=peat_perlite&moisture_method=capacitive_calibrated`: يسترجع الحالة المحفوظة.
- `POST /api/v1/irrigation/confirmed-dose`: يسجل جرعة تم قياسها/تأكيدها بعد التنفيذ، ويتطلب `event_id` فريدًا و`timestamp` و`delivered_ml`. يمكن إرسال `moisture_vwc_pct` اختياريًا.
- إعادة إرسال `event_id` نفسه لا تضيف الجرعة مرتين. لا تسجل توصية Rule 4 باعتبارها جرعة منفذة.
- قاعدة البيانات الافتراضية `data/agrisense_state.sqlite3`، ويمكن تغيير المسار عبر `AGRISENSE_DB_PATH`.
- هذه الواجهات تحفظ الحالة فقط؛ لا ترسل أوامر للمضخة ولا تفعّل الـ ESP32.

## 7) حدود Features وسياسة توقع الحرارة في V1.2.3

قبل التنبؤ، `DataValidator` يطبق الحدود الموجودة في `config/feature_bounds.json`. هذه حدود فيزيائية/هندسية واسعة لفحص أخطاء الحساسات وليست حدودًا زراعية مثالية. لا يتم قص أي قيمة خارج نطاق MinMaxScaler؛ تظهر في `input_diagnostics`.

`Rain` يجب أن يكون مؤشرًا ثنائيًا 0 أو 1. لا يُقبل أي رقم بينهما، باستثناء ضوضاء floating-point الصغيرة جدًا التي يتم تطبيعها إلى أقرب قيمة ثنائية.

في مسار الطماطم، تقييم Test التاريخي أظهر أن CatBoost لم يتفوق على Persistence؛ لذلك:
- `Predicted_Tair`: Persistence fallback (آخر قراءة Tair) إلى أن يتم تدريب موديل يعمم أفضل.
- `Predicted_Tair_CatBoost`: ناتج CatBoost التشخيصي فقط.
- `temperature_forecast_method`: يوضح `persistence_fallback` أو `catboost` حسب إعداد `config/model_config.json`.
- `Predicted_Rhair`: ناتج GRU بعد inverse transform.

هذا القرار لا يعني أن CatBoost تم إصلاحه؛ بل يمنع استخدامه كتوقع أساسي بعد ظهور أداء Test أضعف من خط الأساس.

## مسار ما قبل الزراعة وإدارة المكونات (الإضافة في هذه النسخة)

- `POST /api/v1/pre-planting/evaluate`: تقييم/ترتيب المحاصيل قبل الزراعة دون دورة ML.
- `PUT/DELETE /api/v1/profiles/crops/{crop_id}`: إضافة أو تعديل أو حذف ملف محصول بعد التحقق.
- `PUT/DELETE /api/v1/models/crops/{crop_id}`: إدارة ربط موديل بمحصول.
- `PUT/DELETE /api/v1/sensors/registry/{sensor_id}`: إدارة مصادر الحساسات مع الحفاظ على عقد الموديل.

راجع `PREPLANTING_WORKFLOW_AR.md` لمثال الطلب، تحويل سجلات ZTS-3002، وسياسات NPK وEC وملفات المحاصيل.


## 8) تحديثات V1.2.4 — تقييم ما قبل الزراعة

- قراءة EC من Rule 1 تكون بوحدة `µS/cm`، وحد EC في Crop Profile يكون `mS/cm`؛ يقوم Rule 2 بالتحويل الصريح قبل المقارنة. إذا غابت وحدة المصدر أو كانت غير مدعومة، تكون النتيجة `insufficient_data` بدل مقارنة رقمية غير موثوقة.
- عند نقص أي معيار، يكون `score=null` ويظهر `partial_score` لحساب المعايير التي أمكن تقييمها فقط، مع `coverage_pct`. لا تفسر `partial_score` على أنه ملاءمة كاملة.
- `measurement_invalid` يميز القراءة المرفوضة عن `measurement_missing`.
- `growing_medium` يجب أن يكون ضمن `allowed_media` للبيئة. أما `soil_type` فهو سياق وصفي فقط في الإصدار الحالي ولا توجد قائمة تصنيف/حدود خاصة بقوام التربة في ملفات Profiles.
- في مسار Pre-Planting لا يتم تشغيل Rule 3 أو Rule 4. حقول `observations_received` و`moisture_context_received` لا تعني تنفيذ القاعدة.
- Weather يُحفظ في السياق، لكنه لا يدخل التقييم حاليًا لعدم وجود حدود طقس موثقة خاصة بالمحصول.
- ملفات المحاصيل الحالية غير معتمدة زراعيًا (`production_ready=false`)؛ لا تستخدمها كتوصية زراعية نهائية. تظل قرارات الري الفعلي محجوبة حتى اعتماد حدود الري.

## تحديث Step04 — Disease Model Version في Unified Monitor
- `POST /api/v1/workflow/monitor` بصيغة multipart (`request_json` JSON string و`file` JPEG/PNG اختياري).
- `request_json` يتيح `disease_model_version` اختياريًا **فقط** لسيناريو `monitor_existing_crop`. عند عدم تحديده، يستخدم الـModel Registry النسخة النشطة؛ النسخة غير المسجلة تُرفض بـ422.
- عند وجود إشارة رطوبة استشارية من Rule 5، يظهر `disease_environment_advisory` في Response، مع `actuator_request_generated=false`. مش معناه استدعاء Rule3/4 أو تنفيذ أي Device Action.
