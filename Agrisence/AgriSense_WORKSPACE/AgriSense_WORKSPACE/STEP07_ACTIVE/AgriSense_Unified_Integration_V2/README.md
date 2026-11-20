# AgriSense AI — V1.2.4 Patched Backend

نسخة Backend عبر FastAPI تضم مسارات توقع الطماطم والخيار، Rule 3 للمناخ وRule 4 للري، سجل الحساسات، التحقق من المدخلات، واختبارات آلية.

## التثبيت والتشغيل

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python tools\preflight.py
python -m pytest -q
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

Swagger: `http://127.0.0.1:8000/docs`

## عقد الموديل الثابت

- 10 Features بالترتيب المحدد في `config/model_config.json`.
- 6 قراءات متتابعة بفاصل 5 دقائق.
- الهدف بعد 10 دقائق من آخر قراءة.
- المخرجات: `Tair` و`Rhair`.
- لا تغيّر عدد أو ترتيب Features أو هندسة الخصائص إلا مع إعادة تدريب وتحديث كل artifacts والعقود.

## قرارات V1.2.3 المهمة (عقد الموديلات)

## إصلاحات V1.2.4

- Rule 2 يحول EC من µS/cm إلى mS/cm قبل المقارنة، ويرفض وحدة المصدر المفقودة/غير المدعومة.
- القراءة غير الصالحة تُعرض كـ `measurement_invalid` بدل خلطها بالقراءة المفقودة.
- التقييم الجزئي لا يعرض `score` كاملًا؛ يعرض `partial_score` و`coverage_pct` مع `score=null`.
- يتم التحقق من وسط الزراعة مقابل `allowed_media` للبيئة، ورفض الوسط غير المعروف/غير المدعوم.
- Rule 3/4 يظلان غير منفذين في مسار ما قبل الزراعة، وتُعرض فقط حالة وصول الملاحظات.
- الطقس ونوع قوام التربة لا يدخلان التقييم ما لم توجد متطلبات موثقة في Crop Profiles؛ لا يتم اختراع حدود زراعية.

- التحقق من الحدود الفيزيائية/الهندسية قبل دخول البيانات للموديل، مع عدم قص القيم خارج نطاق التدريب.
- Scalers محفوظة كـ JSON parameters بدل pickle، لتجنب اختلافات إصدارات scikit-learn.
- نماذج الخيار محفوظة بصيغ LightGBM text وXGBoost JSON وExtraTrees NPZ؛ لا يتم تحميل pickle/joblib للنماذج.
- CatBoost للطماطم ما زال محفوظًا، لكن اختبار Test التاريخي أظهر أنه لم يتفوق على Persistence. لذلك `Predicted_Tair` يستخدم Persistence fallback افتراضيًا، ويُعاد تنبؤ CatBoost التشخيصي في `Predicted_Tair_CatBoost`.
- ملفات المحاصيل ما زالت غير معتمدة زراعيًا: Rule 3 يعطي تقييمًا استشاريًا، وRule 4 يمنع الري عند غياب عتبة موثقة ومعتمدة.
- لا يتم إرسال أوامر إلى ESP32 أو المضخة أو النوافذ في هذا الإصدار.

## ملفات مهمة

- `artifacts/`: النماذج والـ scaler artifacts.
- `config/feature_bounds.json`: حدود التحقق من Features.
- `config/model_config.json`: عقد الموديل وسياسة توقع الحرارة.
- `config/profiles_dynamic_draft.json`: Profiles مؤقتة غير معتمدة زراعيًا.
- `data/AGRIDATA.xlsx`: بيانات التقييم التاريخية المستخدمة لإعادة بناء Test split.
- `tools/evaluate_catboost_test.py`: إعادة تقييم CatBoost مقابل Persistence.
- `tests/`: اختبارات الوحدات والتكامل والسلامة.

## التقييم والقيود

راجع `MODEL_AUDIT_AR.md` و`FINAL_VALIDATION_REPORT_AR.md` و`TEST_REPORT_V1.2.4_AR.md`. اختبار Test التاريخي تم الاطلاع عليه سابقًا خلال التطوير، لذلك لا نصفه بأنه Holdout مستقل لم يُمس. كما أن بيئة البناء الحالية لا تحتوي TensorFlow؛ يجب تثبيت `requirements.txt` وتشغيل `tools/preflight.py` لإكمال اختبار GRU runtime قبل التسليم التشغيلي.

## السلامة والتوسع

- Rule 3 للمناخ وRule 4 للري منفصلان عن نموذج التنبؤ.
- عتبات الري غير الموثقة تمنع إصدار قرار تشغيل.
- إضافة محصول جديد تتطلب Profile موثقًا وموديلًا متوافقًا وعقد Features مطابقًا.
- لا توجد معايرة حساسات أو اختبارات ميدانية أو ESP32 firmware مرفق.
