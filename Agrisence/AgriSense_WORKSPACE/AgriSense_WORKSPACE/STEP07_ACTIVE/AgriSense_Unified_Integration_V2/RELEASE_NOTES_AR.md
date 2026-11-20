# ملاحظات الإصدار — AgriSense AI V2 Backend

## ما تم إنجازه

- إضافة `sensors_registry.json` و`feature_mapping.json` لإضافة/تعطيل/استبدال مصادر القياس دون تغيير عقد الموديل.
- دعم المدخلات القديمة مباشرة (`Tair`, `Rhair`...) والمدخلات المرنة عبر `features` و`sensors` و`external`.
- رفض القيم غير الرقمية أو غير المحدودة، والمفاتيح غير المعروفة، والمصادر المتعارضة.
- التحقق من وحدات القراءة عندما تصل القراءة بصيغة envelope وتكون الوحدة محددة في mapping.
- التحقق من timestamp timezone-aware وتزامن مصادر API.
- Buffer من 6 قراءات بفاصل 5 دقائق ضمن ±6 ثوانٍ، مع منع خلط التسلسلات عند فجوات التوقيت.
- رفض دورة التنبؤ إذا كانت آخر قراءة أقدم من 10 دقائق.
- التحقق من Metadata وmodel_config وترتيب Features وScaler shapes وCatBoost 120-input وGRU archive shape.
- إضافة diagnostics للقيم خارج نطاق تدريب MinMaxScaler دون قصّ أو تغيير القيم.
- إضافة `POST /api/v1/readings/batch` وEndpoints لفحص Registry/Mapping وإعادة تحميلهما.
- إصلاح متطلبات `httpx` وإضافة متطلبات Keras المتوافقة مع ملف GRU.
- إضافة أدوات `preflight.py` و`smoke_test_api.py`.
- تحديث أدلة التشغيل والمعمارية وتقرير تدقيق الموديل.

## الاختبارات المنفذة

- `python -m pytest -q`: 41 passed.
- `python -m compileall`: passed.
- تشغيل Uvicorn فعليًا: Health 200، Swagger 200، Config 200.
- CatBoost artifact load + prediction smoke: passed.
- Scaler contract + range diagnostics: passed.
- GRU `.keras` archive structure: verified (runtime TensorFlow inference not run in this environment).

## حدود يجب عدم تجاوزها

- TensorFlow لم يكن مثبتًا في بيئة التنفيذ المستخدمة لإنشاء هذا الإصدار؛ لذلك لم يتم تشغيل GRU فعليًا هنا. ثبّت `requirements.txt` في Python 3.12 ثم نفّذ `python tools/preflight.py` و`python tools/smoke_test_api.py`.
- لا يوجد ESP32 firmware أو Hardware driver أو اتصال فعلي بالمضخة/الشباك في الملفات المستلمة. جميع Controllers تظل recommendation-only.
- ملفات المحاصيل Draft/Unverified، ولا تعتمد حدودها كإعدادات زراعية نهائية.
- لا يوجد `AGRIDATA.xlsx` في ZIP المصدر؛ لم تتم إعادة تدريب النماذج أو إعادة حساب تقييم Test للـ CatBoost النهائي.
- وحدات/ترميز `VentLee`, `Ventwind`, `Windsp`, `Rain` تحتاج تأكيدًا من قاموس بيانات التدريب قبل ربط Sensors أو Weather API حقيقية.

## V1.2 – Dynamic configuration and Rule 3 light conversion

- جعل عدد Features وعدد القراءات وفاصل القياس وForecast horizon تُقرأ من `model_config.json` بدل تكرار أرقامها داخل الـ preprocessing pipeline.
- إضافة Model Adapter Registry لدعم عائلات موديلات قابلة للتسجيل، مع التحقق من عقود المدخلات والمخرجات للـ roles الحالية.
- إضافة endpoint `GET /api/v1/models/registry` لاستعراض الموديلات والـ adapters المتاحة.
- إضافة إدارة Crop Profile آمنة ذريًا عبر `ProfileService.upsert_crop()` و`delete_crop()`، مع تحقق كامل قبل الكتابة.
- تشديد التحقق من Sensor Registry وFeature Mapping.
- إضافة `lux_series` لقراءات BH1750، وتحويل تقديري قابل للتهيئة إلى PPFD ثم حساب DLI بالتكامل شبه المنحرف.
- لا تزال عتبات المحاصيل غير المعتمدة غير صالحة للتشغيل الإنتاجي، والـ hardware actuation معطل.


# V1.2.1 — SQLite Persistence Patch

- حفظ سجل الضوء PPFD/Lux تلقائيًا واسترجاع آخر 24 ساعة بين دورات API وإعادة تشغيل التطبيق.
- منع تكرار قراءات الضوء بنفس timestamp.
- حفظ حالة الري واسترجاعها حسب crop/medium/moisture method، مع تصفير الاستخدام اليومي فقط عند تغير اليوم المحلي.
- إضافة واجهات حفظ الحالة وتسجيل الجرعات المؤكدة، مع idempotency باستخدام event_id.
- لا يتم اعتبار توصية الري جرعة منفذة، ولا يتم إرسال أي أوامر للمضخة أو ESP32.
- اختبارات الإصدار: 68 passed، مع تحذير بيئة واحد بسبب scikit-learn 1.8.0 في بيئة البناء مقابل 1.6.1 المثبتة في requirements.txt.


# V1.2.2 — Dual Crop Model Integration

- إضافة `config/crop_models.json` كسجل ديناميكي مستقل لاختيار Pipeline التنبؤ حسب crop id.
- الإبقاء على Pipeline الطماطم CatBoost + GRU كما هو دون تغيير preprocessing أو artifacts.
- إضافة Pipeline مستقل للخيار يستخدم Ensemble الأصلي LightGBM + XGBoost + Extra Trees.
- تضمين `artifacts/cucumber_greenhouse_model.joblib` والتحقق من وجود مجموعتي Tair/RHair وثلاثة نماذج داخل كل مجموعة و122 feature لكل estimator.
- الحفاظ على هندسة Features الخاصة بالخيار: 60 قراءة خام + 2 time features + 60 إحصائية/اتجاه = 122.
- توحيد مخرجات التنبؤ لتستخدمها Rules وAPI بنفس المفاتيح الحالية.
- إضافة `GET /api/v1/models/crops` و`POST /api/v1/models/reload`، وتوسيع model registry endpoint.
- رفض crop غير المسجل أو المعطل؛ لا يوجد fallback صامت إلى موديل الطماطم.
- تمرير مسار ملف Profiles مطلقًا من API لتجنب الاعتماد على مجلد تشغيل Uvicorn.
- إضافة اختبارات للـ artifact contract، prediction runtime، crop routing، API cycle، ورفض المحصول غير المسجل.
- استمرار تعطيل جميع أوامر الـ actuators وESP32.

## الاختبارات
- `python -m compileall`: PASS.
- `python -m pytest -q`: 77 passed, 6 warnings in build environment (details in `V1.2.2_TEST_REPORT_AR.md`).
- Cucumber real artifact inference: PASS.
- Cucumber API cycle end-to-end: PASS.
- Unknown crop rejection: PASS.
- Tomato API compatibility: covered by existing mocked-pipeline tests; actual GRU runtime must be rechecked in Python 3.12 environment with TensorFlow installed.

## توافق مكتبات موديل الخيار
موديل الخيار محفوظ باستخدام scikit-learn 1.9.1 وXGBoost 3.1.3 وLightGBM 4.7.0. تم تثبيت هذه الإصدارات في `requirements.txt` لتقليل مخاطر اختلاف إصدارات pickle/joblib.

## حدود الاعتماد
- لم يتم اختبار حساسات أو ESP32 أو تشغيل مضخة/مشغلات.
- ملفات Crop Profiles ما زالت تحمل تحذيرات `production_ready=false` و`unverified`; إضافة موديل الخيار لا تعني اعتماد الحدود الزراعية.
- موديل الخيار مدرّب على صوبة وموسم واحد من 2018؛ يحتاج validation على بيانات محلية/حقيقية قبل الاعتماد الزراعي.
- بيئة البناء الحالية لا تحتوي TensorFlow، لذلك لم يتم تشغيل موديل GRU للطماطم فعليًا أثناء بناء هذا الإصدار. يلزم تنفيذ preflight وsmoke test في بيئة المشروع Python 3.12 التي تحتوي TensorFlow 2.21.
