# تقرير التحقق النهائي — AgriSense AI V1.2.3_FINAL

## التغييرات

1. إضافة حدود تحقق لمدخلات الموديل العشرة، مع رفض القيم غير المقبولة وعدم قص القيم خارج نطاق التدريب.
2. استبدال scaler pickle بملفات JSON parameter artifacts.
3. تحويل نماذج الخيار إلى LightGBM text وXGBoost JSON وExtraTrees NPZ.
4. معالجة تحذيرات أسماء Features في LightGBM عبر native Booster.
5. إضافة إدارة إغلاق XGBoost Booster قبل إغلاق Python.
6. تثبيت سياسة الحرارة للطماطم على Persistence fallback بعد أن أظهر CatBoost أداءً أضعف من Persistence على Test التاريخي.
7. الحفاظ على Profiles غير المعتمدة كـ advisory/blocking بدل ترقيتها دون دليل.
8. تصحيح manifest البصمات في حزمة الإصدار.

## نتائج الاختبارات

- `python -m pytest -q`: **107 passed, 0 failed** (6.47 ثانية، دون تحذيرات).
- `python tools/smoke_test_dual_crop.py` باستخدام Keras/Torch fallback: PASS للطماطم والخيار، مع بقاء actuator execution معطلاً.
- `python tools/smoke_test_api.py` مع API server محلي: PASS؛ استقبل 6 قراءات ونفذ دورة تنبؤ للطماطم.
- `python tools/preflight.py`: جميع فحوص العقود والـ artifacts وGRU runtime البديل وCucumber inference وProfiles نجحت؛ النتيجة: 0 failures، 3 warnings متوقعة، 0 blocked؛ تفاصيلها موضحة أدناه.
- اختبارات تحويل النماذج: تطابق LightGBM وXGBoost تمامًا على عينة المقارنة؛ ExtraTrees بفروق floating-point أقل من 1.6e-15.
- Scaler JSON مقابل scaler pickle القديم: فرق التحويل والـ inverse-transform = 0 على عينات المقارنة.
- Crop profile validation: valid=true، production_ready=false، 11 تحذيرًا متوقعًا بسبب غياب الاعتماد الزراعي.
- CatBoost historical Test: MAE 0.39094، RMSE 0.59282، R² 0.97329؛ Persistence MAE 0.32383، RMSE 0.48311، R² 0.98226.

## قيود بيئة التحقق

بيئة البناء المتاحة تعمل بـ Python 3.13.5، NumPy 2.3.5، Pandas 2.2.3، LightGBM 4.6.0، XGBoost 3.1.3، CatBoost 1.2.8، Keras 3.13.2، ولا تحتوي TensorFlow. لذلك:
- GRU runtime تم تشغيله عبر Keras/PyTorch backend بنجاح، لكن ذلك لا يثبت تطابق TensorFlow backend.
- NumPy الحالي 2.3.5 يختلف عن الإصدار المثبت في `requirements.txt` وهو 2.1.3؛ الاختبارات هنا اجتازت، لكن يجب اعتماد بيئة نظيفة بالإصدارات المثبتة قبل التسليم النهائي.
- تحذير Profiles متوقع: `valid=true`, `production_ready=false`, وعدد التحذيرات 11 لأن الاعتماد الزراعي غير متوفر.
- يجب إعادة تشغيل `python tools/preflight.py` بعد تثبيت `requirements.txt` لتأكيد TensorFlow 2.20.0 القياسي.

## السلامة وحدود الاعتماد

هذه النسخة لا تتضمن Firmware أو Hardware validation. لا يتم إرسال أوامر تشغيل فعلية للمضخة أو النوافذ. Crop Profiles والعتبات الزراعية لا تزال غير معتمدة؛ لا يجوز اعتبار النسخة جاهزة للتحكم الزراعي الفعلي قبل اعتماد القيم والمعايرة الميدانية.
