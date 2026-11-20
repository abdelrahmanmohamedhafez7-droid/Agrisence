# AgriSense Gate04 — M10A HF01 SQLite handle closure (Windows)

## السبب

الـ Regression الأصلي نجح بـ **621 passed و2 skipped**. فشل Smoke بعد نجاح الموديلات بسبب `WinError 32`: ملف SQLite موجود تحت Windows TEMP وكان اتصال SQLite لا يزال مفتوحًا عند محاولة `TemporaryDirectory` حذفه. استخدام `with sqlite3.connect(...) as conn` وحده يُنهي الـ transaction لكنه **لا يغلق الاتصال**.

## ما الذي يتغير؟

- `services/scoped_history_m10a.py` — تحويل `_connection` إلى Context Manager يغلق SQLite في `finally` مع الاحتفاظ بالـ Commit/Rollback.
- `tests/test_gate04_scoped_history_m10a.py` — اختبار إغلاق الاتصال على حالات الحفظ، وإعادة الحفظ، والبحث، وخطأ التعارض؛ وتصحيح استخدام اتصال فحص الـ schema وإضافة اختبار حذف SQLite المؤقت.
- `SHA256SUMS.txt` — تحديث بصمتي الملفين فقط.

**لا تتغير**: `api/app.py`, `api/scoped_history_m10a.py`, Rule1/2/3/4/5, ملفات المحاصيل، أوزان الموديلات، قواعد الري، السجل القديم، مفاتيح API، أو قواعد البيانات الموجودة. لا تُرسل أوامر فعلية أو محاكاة. الـ History ما زالت مقفولة افتراضيًا.

## خطوات التنفيذ — Windows PowerShell 5.1

1. اقفل الـ API Server الخاص بالمشروع لو شغال. **ممنوع إعادة تشغيل ملف `RUN_M10A_WINDOWS.ps1` الأصلي** أو إعادة تثبيت M10A.
2. ضع `AgriSense_STEP07_GATE04_M10A_HF01_SQLITE_CLOSE_PATCH.zip` داخل:

   `C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`

3. افتح PowerShell داخل `_GATES` (من File Explorer افتح الفولدر واكتب `powershell` في شريط العنوان واضغط Enter).
4. شغّل **السطر الأول وحده**:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M10A_HF01_SQLITE_CLOSE_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M10A_HF01_SQLITE_CLOSE' -ErrorAction Stop
```

5. بعد رجوع `PS ...\_GATES>`، شغّل **السطر الثاني وحده**:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M10A_HF01_SQLITE_CLOSE\RUN_M10A_HF01_WINDOWS.ps1'
```

الأمر الثاني ينفذ: (1) فحص الـ Evidence الأصلي والبصمات بدون تعديل؛ (2) نسخة احتياطية ثم إصلاح الملفين فقط؛ (3) `pytest` كامل؛ (4) إعادة تشغيل **الـ Smoke الأصلي فقط** دون تثبيت جديد أو حذف قاعدة بيانات المستخدم.

الـ Regression المتوقع **623 passed و2 skipped** (قد تختلف الـ Skips)، ثم تظهر رسالة `M10A HF01 WINDOWS + REAL MODELS + SQLITE HISTORY: PASS` بعد النجاح الفعلي.

لا تكرر أي أمر تثبيت بعد ظهور `INSTALLED`. لو حصل خطأ، وقف وابعت السجل.

## الملفات المطلوبة للمراجعة

داخل `GATE04_IMPLEMENTATION\M10A_HF01_SQLITE_CLOSE`:

- `GATE04_M10A_HF01_WINDOWS_EVIDENCE.json`
- `GATE04_M10A_HF01_REAL_MODELS_WINDOWS_EVIDENCE.json`

ابعت الملفين وناتج PowerShell. ما نعتبرش M10A مقبولة بالكامل قبل نجاح الـ Smoke على Windows.

## ضمانات الإصدارات

Installer يرفض أي مشروع غير المسار Step07 الصحيح، أو Evidence غير ناجح، أو ملف لم تطابق بصمته الإصدار M10A الأصلي. كل تعديل يسبقُه Backup. توجد أداة تراجع مقيدة بالبصمات (`GATE04_M10A_HF01_ROLLBACK.py`) **للطوارئ فقط**؛ لا تستخدمها بدون تشخيص.

## التحقق المحلي

تم اختبار 26 اختبارًا لخدمة M10A داخل بيئة Test معزولة، بما فيها اختبارات HF01. وتمت تجربة الـ Installer (dry-run + install + رفض تثبيت مكرر) والـ Rollback وتأكيد إغلاق SQLite بعد المسارات الناجحة والاستثنائية. نتائج Windows الفعلية متروكة لبيئة المستخدم لأنها تحتوي على الموديلات وبيانات تشغيلها.
