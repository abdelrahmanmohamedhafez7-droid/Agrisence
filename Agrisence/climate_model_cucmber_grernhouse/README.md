# 🌱 التنبؤ بدرجة حرارة ورطوبة الصوبة بعد 10 دقايق

جزء الصوبة من مشروع التخرج الزراعي. الموديل بياخد **آخر 6 قراءات (30 دقيقة، كل 5 دقايق)** من حساسات الصوبة والطقس بره، ويتنبأ بـ **درجة الحرارة (`Tair`)** و**الرطوبة النسبية (`RHair`)** بعد **10 دقايق** من آخر قراءة.

> 📘 **للتفاصيل الكاملة** (الداتا، الـ features، كل الموديلات، فحص الـ overfitting، القرارات): اقرأ [`PROJECT_DOCUMENTATION.md`](PROJECT_DOCUMENTATION.md).

---

## النتيجة في سطرين

الموديل النهائي: **Ensemble من LightGBM + XGBoost + Extra Trees**، اتقيّم على آخر 15% من الداتا (فترة ما اتدرّبش عليها، من 19 نوفمبر لـ 7 ديسمبر 2018):

| | MAE | RMSE | R² | MAE الـ baseline* | التحسن |
|---|---|---|---|---|---|
| **Tair** (°C) | **0.168** | 0.236 | 0.988 | 0.193 | ~13% |
| **RHair** (%) | **0.666** | 0.992 | 0.884 | 0.716 | ~7% |

\* الـ baseline (Persistence) = "القيمة بعد 10 دقايق هي نفس آخر قراءة". الصوبة بتتغير ببطء فالـ baseline قوي، وده سبب إن المكسب المطلق صغير.

⚠️ **اقرأ قبل ما تعتمد على الأرقام:** الداتا **موسم واحد وصوبة واحدة** (أغسطس–ديسمبر 2018)، وفي **overfitting خفيف** (مش مؤثر على أداء الاختبار). التفاصيل في القسم [القيود](#القيود-المهمة).

---

## 1. التثبيت

محتاج **Python 3.9+** (اتجرّب على 3.13).

```bash
pip install -r requirements.txt
```

الملف بينزّل: `numpy` و`pandas` و`openpyxl` و`scikit-learn` و`xgboost` و`lightgbm` و`joblib` و`matplotlib`.

---

## 2. محتويات الفولدر

حط **كل الملفات في نفس الفولدر**:

```
📁 project/
├── README.md                    ← الملف ده
├── PROJECT_DOCUMENTATION.md     ← المرجع الكامل
├── requirements.txt             ← المكتبات
├── Cucumber_Data.xlsx           ← الداتا (لازم تضيفها بنفسك)
│
├── predict.py                   ← ⭐ دالة التنبؤ (اللي بيستخدمها باقي المشروع)
├── greenhouse_model.joblib      ← ⭐ الموديل النهائي المحفوظ (~90 ميجا)
├── load_and_predict.py          ← مثال تحميل الموديل والتنبؤ
│
├── retrain_final_model.py       ← إعادة تدريب الموديل النهائي
├── train_models.py              ← مقارنة كل الموديلات
├── make_plots.py                ← رسمة results.png
│
├── overfitting_check.py         ← فحص الـ overfitting (1)
├── regularization_check.py      ← فحص الـ overfitting (2)
├── verify_final_model.py        ← فحص الموديل النهائي
│
├── lstm_gru_pytorch.py          ← LSTM/GRU (⚠️ غير مجرّب)
└── results.json / results.png   ← نتايج المقارنة
```

---

## 3. الاستخدام السريع

### أ) جرّب إن كل حاجة شغّالة
```bash
python load_and_predict.py Cucumber_Data.xlsx
```
المتوقع (آخر قراءة، التنبؤ، الفعلي):
```
آخر قراءة           : Tair=19.60 °C | RH=90.2 %
التنبؤ بعد 10 دقايق : Tair=19.61 °C | RH=90.3 %
الفعلي              : Tair=19.60 °C | RH=90.2 %
```
> لو اسم ملف الإكسيل عندك فيه مسافة (`Cucumber Data.xlsx`)، اكتبه بين علامتين تنصيص: `python load_and_predict.py "Cucumber Data.xlsx"`.

### ب) استخدام الموديل في الكود

```python
from load_and_predict import predict_from_sensors

# 6 قراءات (كل 5 دقايق)، من الأقدم للأحدث. كل صف = 10 قيم بالترتيب ده بالظبط:
# Tair, RHair, CO2air, VentLee, Ventwind, Tout, Rhout, Windsp, Rain, Iglob
readings = [
    [20.1, 82.4, 438, 0, 1.2, 17.7, 87.8, 3.2, 0, 0],
    [20.1, 82.6, 440, 0, 1.2, 17.6, 88.0, 3.0, 0, 0],
    [20.0, 83.0, 441, 0, 1.2, 17.5, 88.1, 3.1, 0, 0],
    [20.0, 83.3, 441, 0, 1.2, 17.4, 88.3, 2.9, 0, 0],
    [19.9, 83.5, 442, 0, 1.2, 17.4, 88.5, 2.8, 0, 0],
    [19.9, 83.8, 443, 0, 1.2, 17.3, 88.6, 2.8, 0, 0],
]
result = predict_from_sensors(readings, "2018-11-20 10:00")   # وقت آخر قراءة
print(result)   # {'Tair': ..., 'RHair': ...}  ← بعد 10 دقايق من الوقت ده
```

(الأرقام فوق مثال توضيحي مش من الداتا.)

أو استخدم الدالة الأساسية مباشرة: `from predict import predict_10min`.

---

## 4. شكل الـ Input (مهم جداً)

مصفوفة **6 × 10** (6 قراءات × 10 حساسات). **الترتيب والوحدات إجباريين:**

| # | العمود | المعنى | الوحدة |
|---|---|---|---|
| 1 | `Tair` | حرارة هوا الصوبة | °C |
| 2 | `RHair` | رطوبة نسبية جوه الصوبة | % |
| 3 | `CO2air` | CO₂ جوه الصوبة | ppm |
| 4 | `VentLee` | فتحة التهوية (جهة lee) | % (0–100) |
| 5 | `Ventwind` | فتحة التهوية (جهة الريح) | % (0–100) |
| 6 | `Tout` | حرارة بره | °C |
| 7 | `Rhout` | رطوبة نسبية بره | % |
| 8 | `Windsp` | سرعة الريح | m/s |
| 9 | `Rain` | مطر (1 = مطر، 0 = جاف) | 0/1 |
| 10 | `Iglob` | الإشعاع الشمسي | W/m² |

- الصفوف من **الأقدم للأحدث**، والفاصل بينهم **5 دقايق بالظبط**.
- التاريخ/الوقت المطلوب هو وقت **آخر (أحدث) قراءة**. الموديل بيستخدم الساعة منه كـ feature.
- ⚠️ لو الترتيب أو الوحدات غلط، **التنبؤ هيطلع غلط من غير ما يظهر أي خطأ**.
- لو في `NaN` أو الشكل مش 6×10، الدالة بترفع `ValueError`. **املا الفجوات القصيرة** (مثلاً بآخر قراءة سليمة) قبل ما تستدعيها.

## 5. شكل الـ Output
```python
{'Tair': 19.61, 'RHair': 90.23}   # °C و % بعد 10 دقايق من آخر قراءة
```
الرطوبة دايماً بين 0 و100.

---

## 6. إعادة تدريب الموديل

محتاج `Cucumber_Data.xlsx` جنب السكريبت.

```bash
python retrain_final_model.py                       # بيدوّر على Cucumber_Data.xlsx
python retrain_final_model.py "path/to/data.xlsx"   # أو حدد المسار
```
- بياخد من دقيقتين لـ 4 دقايق على CPU عادي.
- بيطبع نتيجة الاختبار (المتوقع: `Tair` MAE ≈ 0.168 و`RHair` MAE ≈ 0.666) ويحفظ `greenhouse_model.joblib` **جنب السكريبت** (بيستبدل القديم).

## 7. إعادة إنتاج التجارب والفحوصات

```bash
python train_models.py            # مقارنة كل الموديلات → results.json
python make_plots.py              # → results.png
python overfitting_check.py       # train/val/test + walk-forward CV
python regularization_check.py    # مقارنة قوة الـ regularization
python verify_final_model.py      # فحص الموديل النهائي (محتاج greenhouse_model.joblib)
```
كل سكريبت بياخد مسار الإكسيل كـ argument اختياري، وبيحفظ مخرجاته جنبه. شرح كل نتيجة في `PROJECT_DOCUMENTATION.md` (الأقسام 10 و11).

## 8. على Google Colab

1. ارفع الملفات (`Cucumber_Data.xlsx` وكل ملفات `.py` و`requirements.txt`) من أيقونة الفولدر.
2. شغّل:
```python
!pip install -q -r requirements.txt
!python retrain_final_model.py "Cucumber_Data.xlsx"
```
3. اختبر:
```python
!python load_and_predict.py "Cucumber_Data.xlsx"
```
(لو الملف اتسمّى عند الرفع `Cucumber Data.xlsx` بمسافة، استخدم الاسم ده بالظبط.)

---

## الموديلات اللي اتجرّبت (على الـ Test)

| الموديل | Tair MAE (°C) | RHair MAE (%) |
|---|---|---|
| Persistence (baseline) | 0.193 | 0.716 |
| Ridge | 0.192 | 0.820 |
| Random Forest | 0.183 | 0.692 |
| Extra Trees | 0.182 | 0.679 |
| XGBoost | 0.178 | 0.690 |
| LightGBM | 0.176 | 0.689 |
| MLP (شبكة عصبية) | 0.187 | 0.716 |
| Ensemble (4 موديلات) | 0.176 | 0.677 |

(الجدول الكامل بـ RMSE وR² في `PROJECT_DOCUMENTATION.md`، القسم 10.) **LSTM/GRU** ما اتجرّبوش.

---

## القيود المهمة

- **موسم واحد وصوبة واحدة** (14 أغسطس – 7 ديسمبر 2018). الدقة في موسم/صوبة تانية **غير مضمونة**.
- في **overfitting خفيف** (الموديل أحسن على التدريب منه على الاختبار)، لكن ما بيأثرش على أداء الاختبار ولا على فوز الموديل على الـ baseline في 5 فترات زمنية متتالية.
- المكسب على الـ baseline **صغير** (~13% حرارة، ~7% رطوبة).
- الموديل اتجرّب على الداتا بس، **مش على حساسات حقيقية**.
- التنبؤ **بعد 10 دقايق بس**.

---

## مشاكل شائعة

| المشكلة | الحل |
|---|---|
| `FileNotFoundError: Cucumber_Data.xlsx` | حط الإكسيل جنب السكريبتات، أو مرّر مساره كـ argument. لو اسمه فيه مسافة اكتبه بين `"..."`. |
| خطأ أو تحذير بعد تحميل `greenhouse_model.joblib` (مثلاً عن version) | نسخ المكتبات عندك مختلفة عن اللي اتدرّب بيها. شغّل `python retrain_final_model.py`. |
| `FileNotFoundError: greenhouse_model.joblib` | الموديل مش جنب `predict.py`. حطّه جنبه أو شغّل `retrain_final_model.py`. |
| `UserWarning: X does not have valid feature names...` | **تحذير بس**، مش خطأ، ومش بيأثر على النتيجة. `load_and_predict.py` بيخفيه. |
| `ValueError: window must be 6x10` | لازم 6 قراءات × 10 حساسات بالظبط. |
| `ValueError: NaN in window` | في قراءة ناقصة. املاها قبل الاستدعاء. |
| تنبؤات غريبة من غير أي خطأ | راجع **ترتيب الأعمدة والوحدات** (القسم 4). |
| `ModuleNotFoundError` | `pip install -r requirements.txt`. |
| `lstm_gru_pytorch.py` مش شغال | محتاج `pip install torch`. السكريبت غير مجرّب أصلاً. |

---

## للمطوّر الجاي

- `train_models.py` (الدالة `eng`) و`predict.py` (الدالة `_features`) بيحسبوا **نفس الـ 122 feature**. **لو غيّرت واحدة، غيّر التانية بنفس الطريقة بالظبط**، وإلا التنبؤ هيطلع غلط من غير ما حد ياخد باله، وأعد تدريب الموديل.
- أفكار للتطوير (إضافة أعمدة زي حرارة الأنابيب والإضاءة، LSTM/GRU، أفق تنبؤ تاني، ...) في `PROJECT_DOCUMENTATION.md` القسم 17.
