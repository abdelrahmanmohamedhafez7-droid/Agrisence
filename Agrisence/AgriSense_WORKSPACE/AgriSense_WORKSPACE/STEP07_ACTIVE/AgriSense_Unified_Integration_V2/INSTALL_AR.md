# تثبيت AgriSense AI V1.2.4 Patched

## المتطلبات
- Windows 10/11.
- Python 3.12.x (الموصى به) أو 3.13.x.
- اتصال إنترنت لتثبيت المكتبات.
- مساحة كافية لمكتبة TensorFlow.

## التثبيت النظيف من PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

لو منع PowerShell تفعيل البيئة، استخدم `.venv\Scripts\python.exe` مباشرة.

## التحقق قبل التشغيل

```powershell
python -m pytest -q
python tools\preflight.py
python tools\smoke_test_api.py
python tools\smoke_test_dual_crop.py
```

إذا ظهر `[BLOCKED] GRU runtime inference` فهذا يعني أن TensorFlow غير مثبت أو أن بيئة التشغيل لم تكتمل؛ لا تعتمد مسار الطماطم حتى ينجح فحص GRU runtime.

## ملاحظات الإصدارات والـ artifacts
- Scalers بصيغة JSON، ولا تحتاج scikit-learn أو joblib في Runtime.
- XGBoost محفوظ بصيغة JSON الأصلية.
- LightGBM محفوظ بصيغة model text الأصلية.
- ExtraTrees محفوظ كـ NPZ يحتوي بنية الأشجار فقط، دون pickle.
- الإصدارات المثبتة: NumPy 2.1.3 وPandas 2.2.3 وCatBoost 1.2.8 وXGBoost 3.1.3 وLightGBM 4.6.0 وKeras 3.13.2 وTensorFlow 2.20.0.

## السلامة
- لا توصل المضخة أو أي actuator أثناء اختبارات البرامج.
- لا يتم تشغيل أي Hardware في V1.2.4.
- Profiles المحاصيل والعتبات الزراعية غير معتمدة؛ Rule 3 استشاري وRule 4 يحجب الري غير المعتمد.
