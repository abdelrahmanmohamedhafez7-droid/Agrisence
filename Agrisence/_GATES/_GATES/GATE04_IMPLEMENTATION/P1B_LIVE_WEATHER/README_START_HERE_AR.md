# AgriSense — Gate04 P1B Live Weather Read-only Smoke

**P1A مقبولة:** 877 Passed / 2 Skipped؛ والـ Weather Contract Smoke: 109 Passed.

المرحلة P1B مش Installer. هتجرب الـ Open-Meteo الحقيقي مرة واحدة على موقع **افتراضي عام في وسط القاهرة**؛ وبعدها هتختبر 6 رحلات من خلال API الـ Scoped الحقيقية باستخدام Cache لنفس النتيجة. كده مفيش 6 طلبات خارجية متكررة طالما الخدمة شغالة. **الطقس الفعلي لا يساوي اعتماد زراعي لقرار الزراعة.**

- مفيش Model Weights أو Profile أو History أو Rule اتغيرت.
- مفيش أجهزة أو مضخات أو محاكي فعلي، وكل Safety Flags لازم تفضل False.
- لازم يكون اتصال HTTPS مع `api.open-meteo.com` مسموح من جهازك.
- لو الخدمة وقعت أو رجعت بيانات ناقصة هتشوف `BLOCKED_PROVIDER_DATA` مش `PASS`، وكده نحدد السبب من Evidence. **متعيدش نفس الـ Runner لو Evidence اتكتبت**؛ ابعتلنا النتيجة علشان نعمل retest-only kit آمنة لو محتاجين.

## PowerShell — افتح من `_GATES` وشغّل أمر واحد في كل مرة

الأمر الأول:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_P1B_LIVE_WEATHER_VERIFY.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\P1B_LIVE_WEATHER' -ErrorAction Stop
```

الأمر الثاني:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\P1B_LIVE_WEATHER\RUN_P1B_WINDOWS.ps1'
```

بعدها ابعتلي ناتج PowerShell وارفع الملف:
`GATE04_IMPLEMENTATION\P1B_LIVE_WEATHER\GATE04_P1B_LIVE_WEATHER_WINDOWS_EVIDENCE.json`

P1B مبتكتبش في مشروع Step07، ومش بتعيد تثبيت P1A.
