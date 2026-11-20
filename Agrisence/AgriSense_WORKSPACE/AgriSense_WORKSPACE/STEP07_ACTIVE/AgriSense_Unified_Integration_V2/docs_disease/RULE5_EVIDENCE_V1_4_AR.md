
# AgriSense — Rule 5, reference-checked IPM advisory (V1.4)

**تاريخ مراجعة المصادر: 2026-11-11.**

## قرار النطاق

- مراجعة **16 فئة** (6 خيار + 10 طماطم) على مصادر إرشاد زراعي جامعية منشورة. ملف `RULE5_EVIDENCE_MATRIX_V1_4.csv` بيربط كل فئة بالمصدر الدقيق.
- `guidance_v1_4.json` هو المرجع النشط؛ احتفظنا بـ`guidance_v1_2.json` للتتبع ولا نغير ملف الـVendor الأصلي أو موديلات AI.
- الإرشادات عبارة عن **IPM monitoring + cultural prevention + referral**. لا مبيدات أو جرعات أو خلطات أو إزالة محصول أو تصرف أجهزة.
- **مراجعة المراجع العلمية ليست اعتمادًا من مهندس زراعي محلي.** `research_evidence_checked=true` مع `reviewed=false` و`specialist_signoff=false` مقصود وصادق.
- تقييم دقة موديل الطماطم مؤجل ومش معتمد؛ لذلك كل Label مش تشخيص نهائي، حتى مع Confidence مرتفع.
- لتفادي كسر تكامل Flutter لاحقًا، حافظنا على `guidance_status=provisional_unreviewed`، وأضفنا `evidence_status=reference_checked_nonchemical_specialist_signoff_pending` و`source_urls` و`confirmation_checks`.
- لا تُستخدم قراءة RH واحدة لإثبات أو نفي عدوى، ولا تعالج العدوى الفيروسية أو الآفات بتغيير الرطوبة.

## تغطية المصادر

| Crop | Class | Authoritative original source |
|---|---|---|
| Cucumber | Anthracnose | https://ipm.ucanr.edu/agriculture/cucurbits/anthracnose/ |
| Cucumber | Bacterial Wilt | https://extension.umn.edu/agriculture/specialty-crops/vegetable-farming/disease-management/bacterial-wilt |
| Cucumber | Downy Mildew | https://ipm.ucanr.edu/agriculture/cucurbits/downy-mildew/ |
| Cucumber | Healthy | https://ipm.ucanr.edu/agriculture/cucurbits/vegetative-growth/ |
| Cucumber | Powdery Mildew | https://ipm.ucanr.edu/agriculture/cucurbits/powdery-mildew/ |
| Cucumber | Gummy Stem Blight | https://extension.umn.edu/agriculture/specialty-crops/vegetable-farming/disease-management/gummy-stem-blight-and-black-rot |
| Tomato | Bacterial Spot | https://ipm.ucanr.edu/agriculture/tomato/bacterial-spot/ |
| Tomato | Early Blight | https://ipm.ucanr.edu/agriculture/tomato/early-blight/ |
| Tomato | Late Blight | https://ipm.ucanr.edu/agriculture/tomato/late-blight/ |
| Tomato | Leaf Mold | https://extension.umn.edu/agriculture/specialty-crops/vegetable-farming/disease-management/tomato-leaf-mold |
| Tomato | Septoria Leaf Spot | https://www.extension.umd.edu/resource/septoria-leaf-spot-tomatoes |
| Tomato | Two-spotted Spider Mite | https://ask.ifas.ufl.edu/publication/IN169 |
| Tomato | Target Spot | https://ask.ifas.ufl.edu/publication/PP351 |
| Tomato | Tomato Yellow Leaf Curl Virus | https://ipm.ucanr.edu/agriculture/tomato/tomato-yellow-leaf-curl/ |
| Tomato | Tomato Mosaic Virus | https://ipm.ucanr.edu/agriculture/tomato/tobacco-mosaic/ |
| Tomato | Healthy | https://ipm.ucanr.edu/agriculture/tomato/planting-to-prebloom/ |

## 5 تصحيحات علمية مهمة مقابل V1.2

1. **Powdery mildew:** العدوى لا تشترط ماء حر على الورقة؛ لذلك ممنوع اختزالها لنصيحة «خفض البلل فقط».
2. **Bacterial wilt:** مرض وعائي مرتبط بحشرات ناقلة في المصادر المذكورة؛ صورة ورقة وحدها لا تثبته، وانتشار المسببات قد يختلف جغرافيًا.
3. **Tomato mosaic / TYLCV:** الأول غالبًا ميكانيكي النقل، الثاني ينقله الذباب الأبيض؛ ممنوع نصيحة ناقل غير مطابق.
4. **Two-spotted spider mite:** آفة مفصلية مش فطر؛ فحص أسفل الورقة والآفة ضروري.
5. **Humidity:** قراءة واحدة حتى لو منخفضة لا تنفي إصابة حدثت في ظروف سابقة؛ الملاحظة فقط ولا تصدر أوامر تلقائية.

## الوضع النهائي

**REFERENCE CONTENT LOCKED for conservative nonchemical advisory**: لا نقص في خرائط الفئات ولا مصادرها داخل النطاق الحالي، بدون تعديل للموديلات أو الـVendor. لكن **FIELD/LOCAL AGRONOMIST APPROVAL PENDING** قبل ادعاء التشخيص النهائي أو التوصية العلاجية المحلية.

عند وصول موديل V2 بفئات جديدة، يحتاج مراجعة تطابق الفئات وإضافة مصدر فئتها؛ لا تستخدم fallback بين فئات مختلفة.

## التركيب والفحص

1. أغلق الـBackend مؤقتًا قبل الكتابة.
2. خذ نسخة احتياطية من `agrisense/rules_bridge.py` و`agrisense/rule5_guidance.py` ومن `tests/test_guidance_overlay_v1_2.py` ثم افك الـPatch في جذر `AgriSense_Integration_V1` مع الاستبدال.
3. شغّل `python -m pytest -q tests` ثم `python verify_rule5_evidence.py` ثم `python verify_source_integrity.py` مع استخدام `.\.venv\Scripts\python.exe`.
4. لا تحدّث أي `model_registry.json` أو Weight Files بسبب هذا التحديث.
