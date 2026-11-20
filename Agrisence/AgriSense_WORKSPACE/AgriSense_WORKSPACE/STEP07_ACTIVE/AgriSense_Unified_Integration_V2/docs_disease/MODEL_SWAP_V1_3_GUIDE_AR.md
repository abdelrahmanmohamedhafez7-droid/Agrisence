# AgriSense — V1.3: تبديل الموديلات بأمان (Development)

## إحنا حلّينا إيه؟

- كل محصول له سجل نسخ داخل `model_registry.json`. تقدر تسجل `v2` وتسيب `v1` من غير تعديل الأوزان القديمة.
- الـAPI الحالي ثابت: `POST /api/v1/disease/predict` مع `crop_type` وصورة، و`model_version=v2` اختياري. لو سايبه فاضي هيستخدم `active`.
- `Rule 5` أصبح يراجع فئات **النسخة اللي نفذت فعلًا** باستخدام `model_registry_key`، مش يفترض دائمًا الـActive model. الفئات الجديدة بدون guidance مرجعية تستمر `not_mapped` ولا يختلق لها علاج.
- اختيار الـAdapter واضح: `tomato_efficientnet_b0`، أو `cucumber_hybrid_v1`، أو `python_plugin_v1` للمعماريات الجديدة.
- تسجيل نسخة جديدة بيحسب SHA-256 للـweights والـplugin، ويرفض استبدال نسخة مسجلة أو ملفات خارج فولدر الإصدار.
- فحص تقني بـ`preflight`، والتفعيل `activate` لا يغيّر النسخة النشطة لو تشغيل المرشح فشل. الرجوع لـ`v1` هو `activate` لها مجددًا.
- `release_status` بيظهر للـFlutter مع معلومات الموديل. الطماطم V1 معلّمة `validation_blocked_development_only` بسبب تجربة PlantDoc؛ ده **مش** منع للتجارب البرمجية لكنه يمنع ادعاء دقة زراعية موثقة.

## تشغيل أول فحص عندك على المشروع الموجود

داخل `AgriSense_Integration_V1` ومن غير إعادة تحميل بيانات أو تعديل أوزان:

```powershell
.\.venv\Scripts\python.exe -m agrisense.model_lifecycle status
.\.venv\Scripts\python.exe -m agrisense.model_lifecycle preflight --crop tomato --key v1
.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe verify_source_integrity.py
.\.venv\Scripts\python.exe verify_install.py
```

`preflight` يشغّل صورة لون موحد ليتأكد من التحميل والـinput/output contract **فقط**. دي مش تجربة تشخيص ولا قياس Accuracy. تشغيل Cucumber V1 الحقيقي يحتاج المكتبات والـYOLO الموجودة على جهازك، وممكن تستخدم الصورة الأصلية لو عندك:

```powershell
.\.venv\Scripts\python.exe -m agrisense.model_lifecycle preflight --crop cucumber --key v1 --smoke-image "C:\path\to\your\leaf.jpg"
```

## لما حد من الفريق يسلّم موديل أفضل فعلًا

**ما تستبدلش `models/tomato/v1/` أو `models/cucumber/v1/` في مكانهم**. احفظ النسخة الجديدة مثلًا داخل `models/tomato/v2/` مع كود inference والوزن والـspec.

مثال `models/tomato/v2/model_spec.json` لموديل معماريته مختلفة (فقط غيّر المسارات والفئات الفعلية؛ لا تنسخ أمثلة كأنها حقائق):

```json
{
  "architecture": "Your actual model architecture",
  "version": "tomato-model-v2.0.0",
  "adapter_type": "python_plugin_v1",
  "weights": "models/tomato/v2/best_model.pth",
  "implementation": "models/tomato/v2/inference.py",
  "classes": ["Tomato___healthy", "Tomato___Early_blight"],
  "confidence_unit": "probability",
  "preprocessing": {
    "classifier_input": [224, 224],
    "method": "Describe the EXACT transformation used while training"
  }
}
```

⚠️ أسماء الفئات فوق **مثال توضيحي فقط**، وليست فئات v2 المكتملة. لازم تكتب كل الفئات وترتيبها الصحيحين من صاحب الموديل، بالذات لو EfficientNet مختلف أو فيه Detect+Classify. ممنوع ترتيبها أبجديًا بالصدفة. لا تفرض transform 224×224 لو النسخة الجديدة مبنية بشكل مختلف.

ملف `inference.py` للنسخة الجديدة لازم يصدّر:

```python
# models/tomato/v2/inference.py - interface sketch only; NOT a trained classifier
# The teammate owning V2 must implement loading + preprocessing as trained.
def create_adapter(entry):
    class ModelV2:
        def predict(self, image):
            # image: RGB PIL Image; model version returns its own label & confidence
            # Replace this placeholder with strict, tested real inference.
            raise NotImplementedError("Implement version-specific V2 inference")
    return ModelV2()
```

الـAdapter الفعلي يرجع قاموسًا بالشكل التالي؛ `confidence` لازم يكون قابل للتفسير حسب `confidence_unit`:

```json
{
  "predicted_class": "Tomato___Early_blight",
  "confidence": 0.88,
  "status": "accepted",
  "model_version": "tomato-model-v2.0.0"
}
```

لازم المسارات كلها داخل `models/tomato/v2/`، والـPython plugin **كود محلّي موثوق** بعد مراجعته من الفريق، لأنه بيتنفّذ فعلًا داخل الـBackend. تجنب تحميل نماذج/كود Python من روابط غير موثوقة وقت الـinference.

### Register → Preflight → Activate → Rollback

من مجلد المشروع، بعد تجهيز ملفات v2:

```powershell
.\.venv\Scripts\python.exe -m agrisense.model_lifecycle register --crop tomato --key v2 --spec ".\models\tomato\v2\model_spec.json"
.\.venv\Scripts\python.exe -m agrisense.model_lifecycle preflight --crop tomato --key v2
```

بعد فحص الـAPI والـRules على `model_version=v2` (والصور الحقيقية/صحة النتائج هتتراجع بمرحلة منفصلة):

```powershell
.\.venv\Scripts\python.exe -m agrisense.model_lifecycle activate --crop tomato --key v2
```

**لازم توقف وتعيد تشغيل FastAPI بعد التفعيل**؛ لأن كائنات الموديلات متخزنة في cache. واحتفظ بالنسخ الأصلية. لو ظهرت مشكلة وأردت ترجع للنسخة السابقة:

```powershell
.\.venv\Scripts\python.exe -m agrisense.model_lifecycle activate --crop tomato --key v1
```

ثم أعد تشغيل الـBackend. لو الأمر رفض التفعيل، الـActive لن يتغير. قبل كل عملية التسجيل أو التفعيل البرنامج يحفظ نسخة من `model_registry.json` باسم `model_registry.json.before_last_release.bak` ويسجل الأحداث في `MODEL_RELEASE_HISTORY.jsonl`. احتفظ بنسخة احتياطية خارجية قبل تغييرات كبيرة.

## ضمانات مهمة وحدودها

- **التسجيل لا يساوي التفعيل، والتفعيل لا يساوي الاعتماد الزراعي.** `preflight` يتحقق من وجود وتحميل الأوزان ومن الـoutput contract والـSHA، مش من Accuracy أو calibration أو صحة بيانات التدريب.
- الاختبارات الجديدة تتحقق من عدم حدوث تبديل صامت للـClasses أو الموديل، ومن سيناريو تسجيل وتفعيل وعودة افتراضية لنسخ Plugin مختلفة.
- لا تستخدم الـprediction للتحكم التلقائي بالري أو السماد أو المبيدات. Rule 3/4 API مقترحات بدون real actuation.
- قواعد 1–4 مستقلة عن جاهزية موديلات الأمراض. نموذج 3/4 للمناخ مؤجل، وواجهات المحاكاة stateful تحتاج فريق المحاكاة يحدث الحالة بين كل خطوة.
- قبل استعمال زراعي فعلي: نحتاج بيانات مستقلة، صحة التسميات، مراجعة مختص للإرشادات، calibration، تقييم الأمان ومعايرة أجهزة ESP32.
