# دليل موديلات المحاصيل الديناميكي

## اختيار الموديل
يحدد `config/crop_models.json` الـ pipeline الخاص بكل محصول. كل سجل يحدد:
- `enabled`: تفعيل/تعطيل موديل المحصول.
- `pipeline`: مسار Python بصيغة `module:Class`.
- `artifact_family`: وصف عائلة الموديل.
- `forecast_horizon_minutes`: أفق التنبؤ.

الـ API يرفض أي محصول لا يملك موديلًا مسجلًا ومفعّلًا؛ لا يوجد fallback صامت إلى موديل محصول آخر.

## الموديلات الحالية
- `tomato`: مسار CatBoost + GRU الحالي، بدون تغيير في preprocessing.
- `cucumber`: مسار مستقل يستخدم LightGBM + XGBoost + Extra Trees، مع feature engineering الأصلي ذي 122 feature.

## عقد الإدخال المشترك
ست قراءات زمنية مرتبة من الأقدم للأحدث، بفاصل 5 دقائق، وعشرة Features بالترتيب المعرّف في `config/model_config.json`:
`Tair, Rhair, CO2air, VentLee, Ventwind, Tout, Rhout, Windsp, Rain, Iglob`.

ملحوظة: ملف تدريب الخيار يسمي عمود الرطوبة `RHair` بينما عقد API يسميه `Rhair`. الربط يتم بالترتيب وباسم عقد API؛ لا يتغير ترتيب الأعمدة. يتم تحويل Rain إلى 0/1 كما في كود الخيار الأصلي.

## إضافة محصول جديد
1. أنشئ Pipeline مستقلًا يطبق preprocessing المطابق تمامًا للموديل الجديد.
2. يجب أن يوفر `load_components()` و`predict(readings)` ويعيد `Current_Tair`, `Current_Rhair`, `Predicted_Tair`, `Predicted_Rhair`.
3. أضف سجلًا إلى `config/crop_models.json` بصيغة `module:Class`.
4. ضع artifacts في مجلد مستقل أو ضمن `artifacts/` وحدد مساراتها داخل الـ pipeline.
5. أضف اختبارات artifact/feature contract والتنبؤ الفعلي واختبار API.
6. نفّذ `python tools/preflight.py` و`python -m pytest -q`.

لا تضف Features أو تغيّر ترتيبها في موديل موجود بمجرد تعديل config. أي تغيير في عقد الإدخال يتطلب إعادة تدريب/تصدير artifacts وتحديث جميع الـ validators والـ pipelines والاختبارات معًا.

## حدود الاعتماد
موديل الخيار مبني على موسم واحد وصوبة واحدة من 2018 ولم يُختبر على حساسات حقيقية. نتائج التقييم المنشورة ليست ضمانًا للأداء في صوبة أو موسم مختلف. تنفيذ المشغلات ما زال معطلاً.

## Artifacts في V1.2.3

- Scalers: `feature_scaler.json` و`target_scaler.json` (parameters فقط، دون pickle).
- Cucumber ensemble: `cucumber_ensemble_manifest.json` يربط ملفات LightGBM text وXGBoost JSON وExtraTrees NPZ.
- ExtraTrees NPZ يحتوي مصفوفات أشجار inference فقط، وتمت مقارنة تنبؤاته مع artifact السابق بفروق floating-point أقل من `1.6e-15`.
- لا تعتمد النسخة على scikit-learn/joblib لتحميل هذه artifacts.

الـ Cucumber pipeline الآن يمر عبر نفس `DataValidator` وحدود المدخلات المشتركة. لا يتم قص RHair المتوقع؛ أي مخرج خارج الحدود الفيزيائية يتم رفضه بدل إخفائه بالـ clipping.
