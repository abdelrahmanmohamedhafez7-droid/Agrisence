# Gate05 G5A — حدود المرحلة

- **الهدف:** تسجيل Input/Output لكل حالة من العشر المرجعية (Open Field وGreenhouse، discovery/selected cucumber+tomato/monitor cucumber+tomato).
- تنفيذ الطلبات يحدث في FastAPI TestClient داخل بيئة Windows المحلية، وبـ Source المشروع بعد P2B، وبدون تعديل الكود أو الأوزان.
- Ground truth للمدخلات هي `examples/unified_10_workflow_requests.json` مع تطبيع مُعلن: Scoped Identity تجريبية، وإحداثيات عامة وسط القاهرة، وطابع زمني صناعي لقراءات التربة، وإزالة الـWeather legacy من الطلب حتى يمكن تمرير نتيجة Weather fixture محددة.
- **طقس G5A ليس Live**: `weather_service.resolve` يستبدَل أثناء هذه العملية فقط بـ deterministic provider-shaped fixture. خاصية `source=open_meteo` موجودة داخل الـFixture لتفعيل عقد P2B كما هو؛ لا تمثل Fetch حيًا. P1B هو Evidence الاتصال الحي السابق.
- Inputs الحساسات الحالية Simulated/Unverified؛ ليست قياسات ميدانية.
- G5A لا تشغّل Image Classifier/Rule5، ولا 6-sample Scoped Climate/Rule3/Rule4. هذه الفروع لها G5B، بينما G5C تتناول failure/scope/history/virtual ACK.
- تقارير الحالات في `G5A_VIEW_CASES.html` (صفحة محلية، بلا JS أو اتصال شبكة)، والطلب والرد الكامل لكل حالة في مجلد `CASES`.
- لا توجد صلاحية زراعة أو ري أو pesticide أو hardware. ترتيب P2B بحثي؛ المحاصيل الإضافية غير مفعلة.
- **Gate05 لا تعتبر منتهية، وGate06/07 لن تبدآ حتى استعراض جميع النتائج وموافقة المستخدم الصريحة.**
- نجاح HTTP 200 أو الاختبارات التقنية لا يكفي للموافقة الزراعية.
