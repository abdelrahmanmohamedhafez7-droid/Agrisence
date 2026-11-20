# AgriSense Gate04 M10B — local NO-OP simulation ACK contract

المشروع: `STEP07_ACTIVE/AgriSense_Unified_Integration_V2` مع قبول M10A HF01 الموثق.

**توضيح:** ده اختبار عقد ACK لحادثة `noop_observation_only` تجريبية. لا يشغّل Simulator حقيقي أو ري، ولا يسجل Lifecycle دائمة. مفيش أوامر Hardware أو جرعات أو تفعيل محاصيل جديدة.

## التشغيل (Windows PowerShell 5.1)

1. اقفل الـ API Server لو شغال.
2. نزّل `AgriSense_STEP07_GATE04_M10B_NOOP_ACK_PATCH.zip` وضعه داخل `STEP07_ACTIVE\_GATES`.
3. افتح PowerShell داخل `_GATES` كما فعلت سابقًا.
4. شغّل **سطر واحد فقط**:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M10B_NOOP_ACK_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M10B_NOOP_ACK' -ErrorAction Stop
```

5. لما يرجع سطر `PS ...\_GATES>` شغّل **السطر الثاني منفصلًا**:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M10B_NOOP_ACK\RUN_M10B_WINDOWS.ps1'
```

هيبدأ Dry-run، ثم التثبيت والـ Backup، ثم `pytest` الكامل وموديلات الخيار والطماطم الحقيقية واختبار M10A History والـ no-op ACK.

**متوقع** حوالي `658 passed, 2 skipped` (قد تختلف skips). لا تعتمد النتيجة حتى الاختبار المحلي على Windows.

لو ظهر FAIL **لا تكرر Installer** ولا تحذف SQLite. أبعت الخطأ.

## الملفات المطلوب رفعها بعد النجاح

من `_GATES\GATE04_IMPLEMENTATION\M10B_NOOP_ACK`:
- `GATE04_M10B_WINDOWS_EVIDENCE.json`
- `GATE04_M10B_REAL_MODELS_WINDOWS_EVIDENCE.json`

## API development guard (not for public deployment)

- `AGRISENSE_ENABLE_DEV_SCOPED_V2=1`
- `AGRISENSE_ENABLE_M10B_SIM_ACK=1`
- localhost فقط؛ `testclient` للاختبارات. Routes: `/api/v2/simulation/scoped/prepare`, `/ack`, `/query`.
- ACK لا تعني أن أي Simulator نفّذ أمرًا. اطلع على `M10B_SCOPE_AND_LIMITS.md`.
