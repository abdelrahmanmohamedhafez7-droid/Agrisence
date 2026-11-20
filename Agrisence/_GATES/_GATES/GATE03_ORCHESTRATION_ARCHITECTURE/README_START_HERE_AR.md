# START HERE — Gate 03

الحزمة دي **تصميم معماري مسودة للمراجعة**. Gate02 عندك اجتازت 37/37؛ Step06 يبقى immutable؛ Gate03 لا يغير أي كود.

## مكان الحفظ بالضبط

نزّل ZIP `AgriSense_STEP07_GATE03_ARCHITECTURE_PACK.zip` داخل:

`C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`

واستخرجها في فولدر جديد بالاسم `GATE03_ORCHESTRATION_ARCHITECTURE` داخل نفس `_GATES`. لا تضعها داخل `AgriSense_Unified_Integration_V2`.

## ترتيب القراءة

1. `GATE03_ARCHITECTURE_AND_CONTRACTS_AR.md` — شرح كامل ومقترحات معمارية.
2. `GATE03_CONTRACTS_DRAFT.json` — عقود آلة قابلة للفحص.
3. `GATE03_SIX_JOURNEYS_MATRIX.csv` — حالات الـ6.
4. `GATE03_GATE04_BACKLOG.csv` — خطة تنفيذ Gate04.
5. `GATE03_VERIFY_DESIGN.py` — فحص static فقط.

**عندك:** لا تحتاج تعمل فولدر من نفسك قبل فكه، ولا تحمل أي مصادر محاصيل الآن.

## فحص اختياري بعد استخراج الحزمة

افتح PowerShell **داخل `_GATES`** (اكتب `powershell` في شريط عنوان File Explorer). بعدها استخدم الأمر اللي هيوصلك في المحادثة؛ أداة Gate03 تقرأ Gate02 Evidence وملفات المشروع وتنتج `GATE03_WINDOWS_EVIDENCE.json` في فولدر Gate03 فقط.

لا يُسمح بتعديل الكود أو قبول Gate03 قبل مراجعة قرارات ADR.
