# AgriSense — M11D Real Disease Weights Smoke (Read-only)

**ليه المرحلة دي؟** اختبار M11B/M11C استخدم Mock Predictor للصور. هنا نتحقق على Windows من تشغيل **أوزان موديلات الأمراض المثبتة بالفعل** عبر مسار `M11B` مع Rule5، بدون أي Mock أو تغيير للمشروع.

**حدود مهمة:** الوضع الافتراضي بيولّد رسمة ورقة صناعية في الذاكرة لاختبار تحميل الأوزان ومسار الـ API **فقط**. النتيجة المتوقعة من رسمه صناعية لا تثبت تشخيص مرض، دقة نموذج أو كفاءة علاج. لو متوفر صورتا أوراق حقيقيتان مُصرّح باستخدامهما، يمكن تشغيل نفس Python script مع `--cucumber-image` و`--tomato-image` بدل الصور الصناعية؛ لا تُحفظ أي صورة في الـ Evidence.

## تعليمات Windows

1. حمّل ZIP وحطه في `STEP07_ACTIVE\_GATES`، وافتح PowerShell في نفس الفولدر.
2. نفّذ سطر فك الضغط ثم انتظر الرجوع إلى علامة `PS ...\_GATES>`.
3. نفّذ سطر التشغيل.

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M11D_REAL_DISEASE_SMOKE.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M11D_REAL_DISEASE_SMOKE' -ErrorAction Stop
```

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M11D_REAL_DISEASE_SMOKE\RUN_M11D_WINDOWS.ps1'
```

**المخرجات**: `GATE04_IMPLEMENTATION\M11D_REAL_DISEASE_SMOKE\GATE04_M11D_REAL_DISEASE_WINDOWS_EVIDENCE.json`.

**هذه ليست Patch تثبيت**: لا تضيف ولا تعدل أي ملف داخل مشروع `AgriSense_Unified_Integration_V2`، ولا حاجة لإعادة تشغيل M11C. تقرأ فقط بصمات ملفات M11C المقبولة ثم تنفّذ Predict + Rule5 من خلال TestClient محلية مع طقس مُدخل غير معتمد. ما فيهش شبكة طقس، ولا Simulator أو Hardware أو كتابة لقاعدة بيانات المشروع.

**لو FAIL:** الفحص نفسه لم يغير المشروع. ارفع Evidence مع ناتج PowerShell للتحليل. متفترضش إن فشل اختبار الصورة الصناعية معناه عطل الموديل أو أن الصورة مناسبة تشخيصيًا.

**بعد PASS:** لسه محتاجين اختبار صور حقيقية مناسبة، بحث واستكمال Crop Profiles/Ranking، تكامل Simulator الزملاء، واختبارات Gate05–07. لا يتم الادعاء باكتمال Gate04 لمجرد نجاح هذا الفحص.
