# تثبيت وتشغيل النسخة المدمجة على Windows — بدون المساس بـ V1.5 الأصلية

## نسخة آمنة
1. **لا تفك ZIP فوق `01_ACTIVE_PROJECT\...\AgriSense_Integration_V1` مباشرة**.
2. احتفظ بنسخة V1.5 القديمة وملفات الفريق الأصلية تحت `02_UPDATES_ARCHIVE`.
3. فك ZIP في فولدر **جديد** داخل `01_ACTIVE_PROJECT` اسمه `AgriSense_Unified_Integration_V2` (فولدر الجذر داخل ZIP يحمل الاسم نفسه).
4. افتح PowerShell في المجلد الذي يحتوي على `api`, `agrisense`, `models`, `tests`, `tests_disease`.

## اختيار بيئة Python
في Windows نوصي ببيئة Python **3.12.x نظيفة** للمشروع الموحّد؛ لا تعِد استخدام `.venv` القديمة. TensorFlow 2.20 وTorch CUDA وUltralytics يحتاجون تحققًا من توافق CUDA/PyTorch ومواصفات GPU المحلية.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
# للـGPU: ثبّت Torch/Torchvision المتوافقين مع GPU/CUDA أولًا حسب تعليمات PyTorch الرسمية.
.\.venv\Scripts\python.exe -m pip install -r requirements-unified.txt
```

لو أظهر pip تعارضًا بين TensorFlow وTorch، عالجه في البيئة الجديدة **ولا تغيّر البيئة القديمة المثبت نجاحها**. يمكن استعمال CPU أولًا للتحقق الوظيفي؛ الاختبارات العلمية تحتاج مقارنة GPU/Backend.

## قبل الـAPI
```powershell
.\.venv\Scripts\python.exe -m pytest -q tests tests_disease
.\.venv\Scripts\python.exe tools\preflight.py
.\.venv\Scripts\python.exe -m services.core_component_registry status
.\.venv\Scripts\python.exe -m agrisense.component_lifecycle status
.\.venv\Scripts\python.exe -m agrisense.component_lifecycle preflight --component rule5_guidance --key integrated_v1_6
.\.venv\Scripts\python.exe -m agrisense.component_lifecycle preflight --component rule5 --key integrated_v1_6
.\.venv\Scripts\python.exe -m agrisense.model_lifecycle preflight --crop cucumber --key v1
.\.venv\Scripts\python.exe -m agrisense.model_lifecycle preflight --crop tomato --key v1
.\.venv\Scripts\python.exe tools\smoke_test_dual_crop.py
```

**مهم:** في بيئة تطوير تفتقد TensorFlow، يمكن إجراء Smoke مناخ تجريبي بـ`$env:KERAS_BACKEND='torch'` ثم تشغيل الاختبار. هذا لا يعادل فحص TensorFlow القياسي ولا يُعتمد كبديل في تسليم الإنتاج. على جهاز Windows تحقق من Backend TensorFlow كما يحدد الفريق.

## تشغيل سيرفر واحد
```powershell
.\.venv\Scripts\python.exe -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```
Swagger: `http://127.0.0.1:8000/docs`. نفس App متاح عبر `main:app` للاعتياد القديم.

## خطوات قبول التسليم
- `/api/v1/components` يظهر Rules 1–4 من الفريق `team_v1_2_4` وRule5 Guidance `integrated_v1_6`.
- `/api/v1/models/crops` يعرض الطماطم والخيار للمناخ، و`/api/v1/models` يعرض موديلات صور الأوراق.
- اختبر صور الخيار والطماطم على `/api/v1/disease/predict` وتحقق أن `automatic_treatment=false` و`agronomist_approved=false`.
- اختبر الحالات العشرة، وmissing images، والطقس الناقص، وموديلات المناخ عند 6 قراءات صحيحة.
- لا تفعل Hardware أو مبيدات أو نسخ بديلة إلا بعد الـPreflight والمراجعة واختبارات التراجع.
