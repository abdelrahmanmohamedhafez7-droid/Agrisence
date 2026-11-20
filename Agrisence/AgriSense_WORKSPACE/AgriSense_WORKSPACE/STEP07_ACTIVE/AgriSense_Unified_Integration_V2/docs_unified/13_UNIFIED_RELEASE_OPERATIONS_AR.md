# دليل إدارة نسخ AgriSense الموحّد — إصدار تطوير محلي

## قراءة الحالة بدون تغيير

من جذر المشروع (Python في البيئة الصحيحة):

```powershell
.\.venv\Scripts\python.exe -m services.unified_release status
.\.venv\Scripts\python.exe -m services.unified_release preflight --plan examples\unified_release_noop_plan.json
.\.venv\Scripts\python.exe -m services.guidance_audit
```

`unified_release_noop_plan.json` **لا يغير شيئًا**؛ يُستخدم لإثبات أن النسخ الحالية متوافقة.

## تغيير إصدار عند وجود نسخة جديدة مسجلة ومراجعة

1. سجّل Rule أو Guidance أو Disease Model بالإدارة المخصصة لها، دون Activation. لا تقبل المنظومة Plugins مجهولة المصدر؛ مراجعة كود Python البشرية مطلوبة.
2. أنشئ ملف JSON يحتوي **مفاتيح النسخ المسجلة فقط**، مثال غير قابل للتنفيذ ما لم تكن النسخ موجودة:

```json
{
  "schema_version": "1.0",
  "activate": {
    "rule3": "reviewed_rule3_v2",
    "rule5_guidance": "approved_research_draft_v2",
    "tomato_disease_model": "reviewed_tomato_v2"
  }
}
```

3. اختبر الخطة، وتأكد من نجاحها ومن توافق فئات الموديل مع Guidance:

```powershell
.\.venv\Scripts\python.exe -m services.unified_release preflight --plan .\my_release_plan.json
```

4. **أوقف الـAPI** وخذ Backup منفصل للمشروع وللسجلات. التفعيل يحتاج موافقة واضحة وأمر CLI محلي:

```powershell
.\.venv\Scripts\python.exe -m services.unified_release activate --plan .\my_release_plan.json --confirm
```

5. احفظ `transaction_id` من النتيجة، وأعد تشغيل الـAPI، واختبر الصور ودورات المناخ والـRules. لا يتم إصدار أجهزة فعلية من هذا الأمر.
6. في حالة ضرورة الرجوع، أوقف الـAPI ثم:

```powershell
.\.venv\Scripts\python.exe -m services.unified_release rollback --transaction-id <TRANSACTION_ID> --confirm
```

7. لو ظهر `Pending multi-component release` بعد انقطاع عملية تفعيل، أبقِ الـAPI متوقفًا ثم استعد سجلات ما قبل المعاملة:

```powershell
.\.venv\Scripts\python.exe -m services.unified_release recover --confirm-recovery
```

**تنبيه:** التفعيل متعدد السجلات ليس Atomic مع API حي؛ الـRollback بعد نجاح التفعيل يمر بـPreflight جديد وقد يُرفض إن تغيرت المتطلبات، بخلاف `recover` الذي يستعيد Snapshots أصلية. لا تحذف ملفات Backups أو سجل Transactions.

## حدود الصلاحيات

- الـCLI الإداري محلي؛ **لا توجد Endpoints HTTP لتفعيل Release كاملة**.
- إدارة Climate Pipeline الجديدة تبقى من اختصاص نظام فريق المناخ، مع منع حذف/تعطيل المحاصيل النشطة مباشرة. لا تعتبر أن هذا الأمر يفعل Climate Model جديدًا.
- لا تضع خادم التطوير بدون مصادقة على شبكة عامة. للإعدادات الإنتاجية يلزم Authentication، Authorization، إدارة Secrets، ومراجعة أمان.
