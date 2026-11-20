# M11B — ربط Disease Model وRule5 بنفس Scoped Decision Bundle

## قبل التشغيل
1. M11A اتقبلت فعلاً: Windows **790 passed, 2 skipped** وReal Models / six journeys PASS.
2. اقفل الـAPI Server لو شغال.
3. نزّل `AgriSense_STEP07_GATE04_M11B_SCOPED_IMAGE_PATCH.zip` وحطه في:
   `C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`
4. افتح PowerShell من جوّه فولدر `_GATES`. متشغّلش أي Installer من المراحل القديمة.

## سطر واحد لكل خطوة

**1 — فك الحزمة:**

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M11B_SCOPED_IMAGE_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M11B_SCOPED_IMAGE' -ErrorAction Stop
```

**2 — التثبيت والاختبارات:**

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M11B_SCOPED_IMAGE\RUN_M11B_WINDOWS.ps1'
```

المتوقع مع نفس Baseline حوالي **817 passed, 2 skipped**. ده توقع، ونقبل المرحلة بس بعد دليل Windows.

## أرسل بعد النجاح
- `GATE04_M11B_WINDOWS_EVIDENCE.json`
- `GATE04_M11B_REAL_MODELS_WINDOWS_EVIDENCE.json`
- نص PowerShell.

## الأمان وحدود الاختبار
- endpoint جديدة اختيارية في localhost فقط. تستخدم V1 disease image/Rule5، ولا تغير الأوزان أو المعالجة.
- صور الاختبارات على Windows تستخدم Predictor تجريبي مع **image validation وRule5 الحقيقيين**؛ الموديلات الحقيقية التي يعاد اختبارها في Smoke هي *موديلات المناخ*. إعادة اختبار أوزان Disease Model بصور ورق حقيقية خطوة مستقلة مطلوبة.
- بدون قاعدة بيانات جديدة أو محاكي مياه أو أجهزة أو ترشيح محاصيل جديدة.
- إذا ظهر `FAIL` بعد `INSTALLED`: **وقف، ولا تعيد الأمر الثاني**. ابعت النتيجة كاملة عشان نعمل Hotfix محدود.
