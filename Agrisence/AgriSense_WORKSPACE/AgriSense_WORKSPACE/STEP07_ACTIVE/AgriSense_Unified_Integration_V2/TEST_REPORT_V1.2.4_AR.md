# تقرير التحقق — AgriSense AI V1.2.4

## النتيجة الإجمالية
- مجموعة pytest: **145 passed**.
- compileall: نجح لجميع حزم التطبيق والاختبارات.
- Profile schema: صالح بنيويًا، 0 أخطاء و11 تحذيرًا.
- CatBoost artifact contract/inference smoke: نجح.
- GRU archive structure: نجح (input `[None, 6, 10]`, output 2).
- GRU runtime inference: نجح باستخدام Keras/Torch fallback، وليس TensorFlow parity.
- Cucumber ensemble inference: نجح.
- Crop model registry: Tomato وCucumber موجودان.

## اختبارات الإصلاح الجديدة
- EC 2000 µS/cm يتحول إلى 2.0 mS/cm.
- EC 2500 µS/cm يقبل عند الحد الأعلى الشامل 2.5 mS/cm.
- EC 2501 µS/cm يصنف أعلى من الحد بعد التحويل.
- رفض تقييم EC عند غياب وحدة المصدر إذا كان الـ Profile يشترط وحدة.
- تمييز measurement_invalid عن measurement_missing في Rule 2.
- Score يصبح null عند التقييم الجزئي، مع partial_score وcoverage_pct.
- رفض growing_medium غير المعروف أو غير المدعوم للبيئة.
- اختبار الأوساط الستة المعلنة للصوبة.
- رفض Coco في Open Field وفق allowed_media الحالي.
- Rule 1 يعلن partial_assessment عند وجود قراءات ناقصة.
- Rule 3 وRule 4 لا يعلنان التنفيذ في pre-planting؛ يتم فقط تسجيل وصول الملاحظات.
- توضيح أن weather غير مقيم عند غياب thresholds موثقة.

## نتائج preflight والتحفظات
- بيئة الاختبار: Python 3.13.5.
- NumPy المثبت 2.3.5 بينما إصدار بناء النماذج المسجل 2.1.3؛ ظهر تحذير توافق إصدار.
- TensorFlow غير مثبت؛ تم اختبار GRU عبر Keras/Torch fallback، لذلك لم نثبت تطابق TensorFlow runtime.
- ملفات Crop Profiles: صالحة بنيويًا لكن `production_ready=false`، مع 11 تحذيرًا تشمل بيانات محصول/مراجع غير متحققة وحد ري غير متحقق.
- لا يمكن إثبات صحة التوصيات الزراعية أو سلامة جرعات الري برمجيًا وحده. تظل هذه الوظائف استشارية/محجوبة حتى اعتماد البيانات والحدود.

## حدود الاختبار
لم يتم توصيل ESP32 أو حساسات فعلية أو مضخة فعلية في بيئة الاختبار. لا يدعي هذا التقرير اختبار العتاد الفيزيائي أو تشغيل المضخة.
