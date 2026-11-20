# Step06 — الإقفال الفني وخطة الأعمال المتبقية

## 1. حالة كل مرحلة

| المرحلة | النتيجة |
|---|---|
| 1. Baseline | مكتملة — نسخة دمج منفصلة |
| 2. Unified API | مكتملة — واجهة واحدة مع تصحيح اختبارات FastAPI على Windows |
| 3. Workflow | مكتملة — 10/10 أمثلة Live API، حالة بدون صورة محفوظة |
| 4. Disease + Rule5 | مكتملة تقنيًا — smoke حقيقي للطماطم والخيار وامتناع آمن |
| 5. Lifecycle | مكتملة ضمن حدود الأداة؛ لا atomic climate multi-registry swap |
| 6. Windows validation & handoff | مكتملة تقنيًا — 393 passed, 1 skipped, 1 warning؛ المناخ، الأمراض، Rule4 safety، الحماية |

## 2. قبول مشروط بالمتابعة

- راجع سبب الـSkipped Test `pytest -rs` ولماذا تم تخطيه (السبب غير مثبت في السجل المستخدم).
- لا تنقل SQLite الخاصة بالتجارب أو صور المستخدم الشخصية إلى ZIP عام.
- احفظ السجلات الكاملة PowerShell/CLI بشكل منفصل إذا احتجت دليل مراجعة، مع إخفاء مسارات المستخدم أو المعلومات الخاصة عند المشاركة.
- أضف المصادقة وتفويض الأدوار قبل نشر أي endpoint يسمح بتعديل Profiles/Models/Sensors.
- لا تسمح بتفعيل أي مضخة أو تعديل زراعي مؤثر قبل التحقق من القياسات والـsafety interlocks واعتماد الحدود.
- ضع خطة external validation للموديلات (صور مرض مستقلة ومتنوعة وبيئات إضاءة مختلفة؛ تنبؤات مناخ على بيانات زمنية مستقلة).

## 3. التوثيق والملفات المرجعية

`README_UNIFIED_START_HERE_AR.md`, `RELEASE_INFO.json`, `INTEGRATION_INVENTORY.json`, `SHA256SUMS.txt`,
`docs_unified/14_STEP06_WINDOWS_ACCEPTANCE_AR.md`, `docs_unified/13_UNIFIED_RELEASE_OPERATIONS_AR.md`, `docs_unified/04_KNOWN_LIMITATIONS_AND_GATES_AR.md`.

**ممنوع اعتبار نجاح pytest وحده أو HTTP 200 تصريح نشر أو اعتماد زراعي.**
