# تقرير تدقيق الموديلات — AgriSense AI V1.2.3

هذا التقرير يميز بين نتائج Notebook الأصلية، ونتائج إعادة التقييم التي نُفذت على البيانات التاريخية المرفقة، وبين ما لم يمكن تشغيله في بيئة البناء الحالية.

## عقد الإدخال والمخرجات

- Features بالترتيب: `Tair, Rhair, CO2air, VentLee, Ventwind, Tout, Rhout, Windsp, Rain, Iglob`.
- 6 قراءات متتابعة، بفاصل 5 دقائق.
- نافذة التدريب تستخدم أول 6 صفوف من نافذة طولها 8؛ الصف السابع عند `t+5` متروك، والهدف هو الصف الثامن عند `t+10`.
- المخرجات: `Tair`, `Rhair`.
- CatBoost يستخدم 120 feature: 60 قيمة scaled خام + 60 إحصائية هندسية.
- هندسة الخصائص: mean, std, min, max, change, rate؛ و`rate = change / 25 minutes`.

## تقسيم البيانات وإعادة البناء

تم استخدام `data/AGRIDATA.xlsx` وإعادة بناء الـ sequences وفق خطوات التنظيف والتقسيم الزمني الموثقة في Notebook:

| Split | عدد العينات |
|---|---:|
| Train | 33,332 |
| Validation | 7,161 |
| Test | 7,160 |

- Train cutoff: 2020-04-10 06:29:59.712
- Validation cutoff: 2020-05-05 03:15:00.287
- Test period: 2020-05-05 03:20 إلى 2020-05-29 23:55

ملاحظة منهجية: وثيقة تطوير الموديل السابقة تسجل أن Test split التاريخي تم الاطلاع عليه خلال مراحل التطوير؛ لذلك هذه إعادة تقييم تشخيصية للـ chronological Test partition، وليست ادعاءً بأنه Holdout مستقل لم يُستخدم مطلقًا.

## تقييم CatBoost Tair

تم تشغيل `tools/evaluate_catboost_test.py` باستخدام الـ CatBoost artifact المحفوظ والـ JSON scalers، دون إعادة تدريب. المقاييس محسوبة بعد Inverse Transform وبالمقارنة مع Persistence baseline على نفس العينات.

| Metric | CatBoost | Persistence |
|---|---:|---:|
| MAE (°C) | 0.39094 | 0.32383 |
| RMSE (°C) | 0.59282 | 0.48311 |
| R² | 0.97329 | 0.98226 |

**الاستنتاج:** CatBoost لم يتفوق على Persistence في Test، سواء في MAE أو RMSE. على Validation كان CatBoost أفضل من Persistence (MAE 0.27100 مقابل 0.28828)، ما يشير إلى ضعف تعميم/تغير توزيع زمني بين Validation وTest.

تحليل إضافي:
- 16.40% من نوافذ Test تحتوي Feature واحدة على الأقل خارج نطاق MinMaxScaler الذي تعلمه الموديل.
- عند الاقتصار على نوافذ Test داخل نطاق التدريب، MAE CatBoost = 0.30111 مقابل 0.27987 لـ Persistence، وRMSE متقارب (0.41899 مقابل 0.41835).

**قرار V1.2.3:** تم تفعيل `deployment_policy = persistence_fallback` للطماطم. لذلك:
- `Predicted_Tair` = آخر قراءة `Tair` (Persistence fallback).
- `Predicted_Tair_CatBoost` = مخرج CatBoost المحسوب لأغراض المقارنة والتشخيص فقط.
- `temperature_forecast_method` يوضح السياسة الفعلية المستخدمة.

هذا إجراء تحفظي لتجنب نشر تنبؤ ثبت أنه أقل من خط الأساس في Test التاريخي. لا يُعد تحسينًا للموديل نفسه؛ يلزم بيانات أكثر تمثيلًا وإعادة تدريب/تحقق زمني جديد قبل إعادة تفعيل CatBoost كتنبؤ أساسي.

## GRU للرطوبة

مخرجات Notebook الأصلية بعد Inverse Transform:

| Target | GRU MAE | GRU RMSE | GRU R² | Persistence MAE | Persistence RMSE | Persistence R² |
|---|---:|---:|---:|---:|---:|---:|
| Tair | 0.37447 | 0.51935 | 0.97950 | 0.32383 | 0.48311 | 0.98226 |
| Rhair | 1.23832 | 1.86068 | 0.98664 | 1.28937 | 1.96136 | 0.98516 |

التطبيق يستخدم مخرج GRU للرطوبة فقط. تم تنفيذ GRU runtime باستخدام Keras 3.13.2 مع PyTorch backend كبديل متاح في بيئة البناء. لم يتم اختبار TensorFlow backend نفسه لأن TensorFlow غير مثبت هنا؛ يجب تشغيل `tools/preflight.py` بعد تثبيت المتطلبات في بيئة المستخدم لتأكيد مسار TensorFlow القياسي.

## الخيار: Native Ensemble

تم تحويل artifacts الخيار من joblib/pickle إلى صيغ native/portable:
- LightGBM: native text model.
- XGBoost: native JSON model.
- ExtraTrees: مصفوفات أشجار NPZ بدون pickle.

مقارنة التنبؤات على عينات عشوائية قبل/بعد التحويل:
- LightGBM: أقصى فرق مطلق = 0.
- XGBoost: أقصى فرق مطلق = 0.
- ExtraTrees Tair: أقصى فرق مطلق ≈ 4.44e-16.
- ExtraTrees RHair: أقصى فرق مطلق ≈ 1.55e-15.

وبذلك أزيلت تحذيرات XGBoost legacy pickle وLightGBM feature-name mismatch، كما أزيل اعتماد Runtime على scikit-learn/joblib لتحميل موديلات الخيار والـ scalers.

## حدود التحقق من Features

`config/feature_bounds.json` يضيف تحققًا قبل دخول الموديل:
- RHair وRhout: من 0 إلى 100%.
- CO2air: من 0 إلى 10000 ppm كحد sanity واسع، ويجب مراجعته مقابل Datasheet الحساس.
- VentLee وVentwind: من 0 إلى 100%.
- Rain: مؤشر ثنائي 0/1 مع تطبيع أخطاء floating point الصغيرة فقط.
- Windsp: لا يقبل القيم السالبة؛ لم نضع حدًا أعلى لأن وحدة بيانات التدريب غير موثقة.
- Tair وTout: نطاق sanity هندسي واسع من -50 إلى 60°C، وليس نطاقًا زراعيًا مثاليًا.
- Iglob: من 0 إلى 2000 W/m² كحد sanity واسع، وليس هدفًا زراعيًا.

القيم خارج نطاق التدريب لا يتم قصها؛ تبقى ظاهرة في diagnostics. الحدود الهندسية الواسعة يجب تأكيدها مقابل مواصفات الحساسات قبل تشغيل ميداني.

## Crop Profiles وRules

ملفات الطماطم والخيار لا تزال `legacy_migrated_unverified`، ومراجعها غير موثقة/غير معتمدة بالكامل. فحص Profiles: valid=true، production_ready=false، و11 تحذيرًا.
- Rule 3 يعلن أن تقييم البيئة استشاري وليس verdict زراعيًا معتمدًا.
- Rule 4 يمنع الري عندما تكون عتبة الوسط/طريقة القياس غير verified.
- لم يتم ترقية أي Profile أو عتبة إلى verified دون دليل زراعي ومعايرة فعلية.

## ما لم يتم التحقق منه

- TensorFlow GRU runtime في هذه البيئة.
- أداء الموديل على موسم/صوبة مختلفة أو بيانات حساسات المشروع الفعلية.
- معايرة BH1750 إلى PPFD/DLI.
- ESP32 والحساسات والمضخة والنوافذ ميدانيًا.
- اعتماد Crop Profiles والعتبات من مرجع زراعي مناسب وقياسات محلية.
