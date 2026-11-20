# AgriSense Rule 5 Guidance Overlay — V1.2 DEVELOPMENT

**ما اتغيرش:** أوزان الخيار والطماطم، الـPreprocessing، موديلات المناخ المؤجلة، كل ملفات `vendor/rules/` و`SOURCE_INTEGRITY.json`.

**اللي اتغير:** إضافة `agrisense/guidance_v1_2.json` كقائمة مبدئية موسعة، و`agrisense/rule5_guidance.py` كنسخة Adapter خاصة بالتكامل؛ وتعديل `agrisense/rules_bridge.py` لاستخدامها فقط بدل الـRule 5 الأصلي مباشرة.

أسماء الفئات الـ16 الآن ليها Guidance Mapping مبدئي؛ لكن `reviewed=false` لجميع الفئات. لا يُنشر المحتوى كتوصية معتمدة حتى يراجعه مهندس زراعي مختص وتُنقّح ملاءمته لمصر، ونوع الزراعة، والموسم، وتفاصيل كل محصول.

المراجع الخارجية في `source_urls` روابط متابعة/وقاية عامة، وبعضها ليس خاصًا بمصر؛ لا يُنقل منه أي جرعة مبيدات أو أسمدة. `source_verified=true` تعني أن صفحة مرجعية مناسبة للموضوع اتراجعت؛ لا تعني اعتماد التوصية.

إرشادات Rule 5 تُظهر `guidance_status=provisional_unreviewed` عند التصنيف الكافي وفق عتبة 0.60 الأصلية (عتبة غير معايرة)، و`guidance_version=v1.2-draft-20261111` و`source_urls`. وعندما تكون الثقة أقل من العتبة، تظل النتيجة `inconclusive` بدون Actions؛ مع الصور غير الصالحة تُرفض.

### طريقة إضافة الـPatch

1. اوقف سيرفر Uvicorn بـ Ctrl+C داخل نافذته قبل تحديث الملفات.
2. خذ نسخة احتياطية من فولدر `agrisense` و`tests` أو المشروع كله قبل استخراج التحديث.
3. من داخل فولدر `AgriSense_Integration_V1` الأساسي: `Expand-Archive -LiteralPath $Patch -DestinationPath (Get-Location).Path -Force`
4. شغّل `python -m pytest -q tests` و`python verify_source_integrity.py` و`python verify_install.py`.
5. أعد تشغيل Uvicorn؛ اختبر `GET /api/v1/guidance/coverage` ثم صورة مرض كان unmapped مثل Septoria.

### ملاحظة التطوير

الـRule 5 الأصلي يضع `status=suitable_per_available` عند وجود إرشاد حتى لو لم يُراجع. في الاستجابة الجديدة **اعتبر فقط** `details.guidance_status` و`details.guidance_reviewed` لتحديد حالة الاعتماد؛ لا تعرض `status=suitable_per_available` في Flutter بمعنى علاج مثبت. لا يوجد تفعيل أجهزة.

هذا Patch خاص بتكامل Rule 5 أثناء تحميل PlantDoc، وليس تقريرًا لجودة تصنيف الموديلات.

**ملحوظة فحص سلامة المصدر:** الـSOURCE_INTEGRITY.json الأصلي كان بيسرد 13 ملف Python 3.13 `.pyc` مشتق وغير موجود في ZIP. إصدار `verify_source_integrity.py` المصحّح يتحقق من كل الملفات الأصلية والأوزان الحقيقية ويستثني ملفات bytecode المشتقة فقط؛ لا يغيّر الـSHA256 المرجعي.
