# AgriSense AI V1.2.4 — Patch 01 | Clean Handoff

هذه حزمة **Backend + Rules 1–4 + Climate ML + IoT Base** بعد تطبيق Patch 01، وهي نسخة تسليم نظيفة لا تحتوي على قاعدة بيانات جلسات الاختبار أو ملفات Cache الخاصة بالكمبيوتر.

## إثبات التحقق
- نسخة العمل الأصلية اختُبرت على Windows / Python 3.11.9: **191 passed, 1 warning**.
- جرى اختبار API مباشرًا: BUG-07 وBUG-08 وBUG-09، واستقبال ست قراءات، وتنبؤ الطماطم، وقرارات Rule 3 و4، و`recommendation_only`.
- هذه الحزمة نُسخت من نفس ملفات المشروع المرفوعة بدون تعديل ملفات المصدر أو الموديلات، وأُعيد بناء `SHA256SUMS.txt` لنسخة التسليم النظيفة.
- على جهاز المستلم يجب تثبيت الاعتماديات وإعادة الاختبارات؛ هذه ليست شهادة تشغيل هاردوير فعلي.

## التشغيل لدى المستلم (Windows PowerShell)
1. فك ZIP ثم افتح PowerShell داخل مجلد `AgriSense_AI_V1.2.4_Patch01_Handoff`.
2. يُنصح باستخدام Python 3.12 كما في `INSTALL_AR.md` / `requirements.txt`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools\preflight.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

## أين يربط الكود؟
- `api/` واجهات REST الحالية؛ `system_orchestrator.py` نقطة تنظيم دورة التنبؤ.
- `rules/` القواعد الحالية 1–4، و`services/` خدمات ما قبل الزراعة والحفظ.
- `models/`, `artifacts/`, `config/` خدمات الموديلات ونماذج الطماطم/الخيار وعقود المدخلات والإعدادات.
- `data_collection/` استقبال ودمج وتحضير القراءات، و`controllers/` توصيات أجهزة فقط.
- `iot/` عقد Telemetry 1.0 ومحاكاة/تعطيل ESP32؛ ليس Driver حقيقيًا.
- `tests/` الاختبارات التي يجب إعادتها عند أي إضافة أو تغيير.

## حدود التسليم — مهمة للفريق
- لا توجد في هذه الحزمة موديلات **صور الأمراض / شدة الإصابة**، ولا **Rule 5**، ولا واجهة Frontend متكاملة.
- لا يوجد MQTT/Serial Driver ولا Firmware أو اتصال ESP32 أو تشغيل مضخة/مراوح أو حماية هاردوير مستقلة.
- ملفات الحدود الزراعية ما زالت غير معتمدة. لا تفعّل أجهزة حقيقية؛ أبقِ جميع الـ Controllers في `recommendation_only`.
- نماذج المناخ تأخذ **6 قراءات × 10 Features** بفاصل 5 دقائق وتنتج توقعًا بعد 10 دقائق؛ لا تغير العقد دون تحديث النماذج والاختبارات.
- قاعدة SQLite التشغيلية `data/agrisense_state.sqlite3` لم تُنقل عمدًا؛ يُنشئها التطبيق عند بدء التشغيل.
- أزيلت ملفات Cache المولدة على جهاز صاحب النسخة، وأرشيف Patch v1.2.3 الداخلي القديم لتجنب الخلط.
- لا تغيّر هذه النسخة المرجعية عند إضافة Rule 5 أو الـ Frontend أو الهاردوير؛ اعمل على نسخة تطوير جديدة وأعد جميع الاختبارات.
