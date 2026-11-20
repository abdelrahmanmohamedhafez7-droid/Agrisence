# AgriSense — Gate04 M08 Source Review Kit

**الغرض:** الحصول على الكود الحالي داخل `STEP07_ACTIVE/AgriSense_Unified_Integration_V2` لإعداد Patch M08 النهائية دون الافتراض أن كود Step06 القديم هو نفس الكود الحالي. **هذه ليست حزمة تثبيت M08** ولا تغير أي ملف داخل المشروع.

## المطلوب

1. احفظ `AgriSense_GATE04_M08_SOURCE_REVIEW_KIT.zip` في فولدر `STEP07_ACTIVE\_GATES` الذي تستخدمه بالفعل.
2. افتح فولدر `_GATES` في File Explorer، واكتب `powershell` في شريط العنوان، ثم Enter.
3. فك الحزمة داخل `_GATES\GATE04_IMPLEMENTATION\M08_SOURCE_REVIEW_KIT` بالخطوات الموجودة في رسالة ChatGPT.
4. شغل سكربت Python من بيئة Step06 المثبتة، بنفس المسارات. سيُنشئ مجلد مراجعة جديدًا باسم `M08_SOURCE_REVIEW_<timestamp>_<suffix>` تحت `_GATES\GATE04_IMPLEMENTATION`.
5. افتح ملف `COLLECTION_SUMMARY.json` للتأكد من PASS؛ راجع محتويات Source ZIP للتأكد أنها لا تضم أسرارًا، ثم ارفع **`AgriSense_M08_SOURCE_ONLY_FOR_REVIEW.zip` فقط** في المحادثة.

## ضوابط الأمان

- فحص M07 Evidence ثم SHA256 الملفات الثلاثة التي غيّرتها أو أنشأتها M07.
- لا تعديل للـ Project، لا نسخ ملفات Step06، ولا تشغيل API أو اختبارات موديلات، ولا اتصال خارجي.
- Source-only: `.py` في مجلدات API/Services/Rules/IoT/Controllers/Tests/Config/Models، مع ملفات إعداد محددة. لا صور، بيانات تدريب، `.env`، ولا أوزان موديلات.
- لا يعتبر فحص الأسرار البدائي دليلًا لخلو الكود من الأسرار؛ **راجع ZIP بنفسك قبل رفعه**.
- عند أي `STOP` لا تتجاوز الفحص ولا تعدّل hashes؛ أرسل رسالة الخطأ ونراجعها.

## ماذا بعد رفع ZIP؟

مراجعة العقود الفعلية، ثم بناء M08 patch with dry-run/install/rollback/regression/real-model smoke بالشروط الآمنة: `DecisionBundle`، coordination of Rule 1–5 on valid scopes, fail-closed priorities, optional branches، no physical actuation، compatibility مع v1.
