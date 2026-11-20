# AgriSense AI — IoT / Embedded Base (Patch 01)

هذا أساس برمجي **غير متصل بأي جهاز**؛ ليس Firmware ولا درايفر ESP32 حقيقيًا، ولا اعتمادًا لتشغيل مضخة/مراوح.

## المتاح حاليًا

- `iot/contracts.py`: عقد Telemetry بإصدار `1.0`، به `device_id` و`sequence` و`timestamp` بمنطقة زمنية و`readings`، وكل قراءة فيها `value` و`unit` و`quality` اختياري.
- `iot/adapters.py`: واجهة `ESP32Adapter` قابلة للاستبدال. التنفيذ الافتراضي `DisabledESP32Adapter` يرفض جميع الأوامر والاستقبال. `SimulatedESP32Adapter` يحاكي استقبال الرسائل في الذاكرة فقط، يمنع تكرار `sequence` وأقدمية `timestamp`، ويتحقق من انتهاء الـ heartbeat.
- `GET /api/v1/iot/status`: حالة الاتصال **الحقيقي**؛ دائمًا `connected=false` و`actuation_enabled=false` في هذه النسخة.
- `GET /api/v1/iot/contracts`: شكل رسالة تجريبية **للتوثيق فقط**؛ لا تعني وجود بيانات فعلية.
- `controllers/base.py`: ما زال `recommendation_only` (`command=None`, `executed=False`).
- اختبارات `tests/test_patch_iot_base.py` و`tests/test_patch_rule3_device_safety.py` تعمل بدون شبكة أو UART أو GPIO أو ESP32.

## مثال رسالة Telemetry مستقبلية

```json
{
  "schema_version": "1.0",
  "device_id": "esp32-gh-01",
  "sequence": 12,
  "timestamp": "2026-11-16T12:00:00+02:00",
  "readings": {
    "Tair": {"value": 25.3, "unit": "°C", "quality": "ok"},
    "Rhair": {"value": 64.0, "unit": "%RH", "quality": "ok"}
  }
}
```

**تنبيه:** المثال ليس رسالة من جهاز، ولا توجد واجهة POST لإنشاء اتصال فعلي بهذا الإصدار. `timestamp` في الرسائل الحقيقية لازم يكون حديثًا.

## قبل الربط الفعلي بالـ ESP32

1. تحديد بروتوكول MQTT/HTTP/Serial، والتوثيق/المصادقة، واستراتيجية إعادة الاتصال، وقواعد TLS وفق البيئة الفعلية.
2. تثبيت وحدات الحساسات في `config/sensors_registry.json` و`config/feature_mapping.json` بعد مراجعة وحدة التدريب؛ **لا تخمّن** وحدات `VentLee` أو `Ventwind` أو `Windsp` أو ترميز `Rain`.
3. معايرة الحساسات والتحقق من جودة قراءاتها، التوقيت المتزامن، الفقد والرسائل المكررة/المتأخرة.
4. فصل حالة `executable` التي ينتجها Rule 3 عن تصريح التنفيذ النهائي؛ يجب إضافة watchdog وmanual override وfail-safe وhardware interlocks خارج منطق ML والـ API.
5. إضافة آلية توقيع/مطابقة `command_id` وAcknowledgment حقيقي وأوقات انتهاء (TTL) وحدود التشغيل قبل السماح بأي `send_command` فعلي.
6. إجراء اختبارات الأجهزة أولًا في بيئة اختبار معزولة، بعد اعتماد الحدود الزراعية. ملف `config/profiles_dynamic_draft.json` يظل **غير معتمد للإنتاج**، ولا يتم تغيير `verified` بغرض تشغيل أي actuator.

**حدود هذه النسخة:** الـ Simulator لا يرسل بيانات تلقائيًا إلى `SensorsManager` أو قاعدة SQLite أو Rule 4؛ لا يوجد MQTT broker أو Firmware أو ESP32 متصل. المقصود المحافظة على واجهة اتصال جاهزة للتوسعة بأمان لاحقًا.
