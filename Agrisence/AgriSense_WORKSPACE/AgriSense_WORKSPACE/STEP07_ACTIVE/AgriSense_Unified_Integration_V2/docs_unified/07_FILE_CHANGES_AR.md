# جرد تغييرات إصدار الدمج

## المصدر السائد
- **Team V1.2.4**: كل `rules/`, `models/` الخاصة بالمناخ، `controllers/`, `iot/`, `data_collection/`, `config/` الأصلية، و`api/app.py` مع إضافة API موحد.
- **Disease V1.5**: `agrisense/`, `models/cucumber/v1/`, `models/tomato/v1/`, `vendor/rules/`, `model_registry.json`, `component_registry.json`, واختباراته في `tests_disease/`.

## ملفات الفريق المعدلة لربط المكونات
1. `api/app.py` — Unified Workflow Router وDisease Endpoints وحالة التكامل.
2. `rules/backend_adapter.py` — Rule1/Rule3/Rule4 فريق المناخ تمر عبر Team Core Registry بدل الاستدعاء المباشر.
3. `services/preplanting_service.py` — Rule1/Rule2 فريق المناخ تمر عبر نفس Registry.

## ملفات مضافة
- `api/unified_workflow.py`، `services/workflow_graph.py`، `config/workflow_graph.json`.
- `services/core_component_registry.py`، `config/core_component_registry.json`، اختبارات Lifecycle.
- `services/outdoor_weather_screening.py`، `config/outdoor_weather_screening.json`، اختبارات فحص الطقس.
- `models/cucumber/v1/`, `models/tomato/v1/`, وملفات `agrisense`, `vendor/rules`, `tests_disease/`.
- `components/rule5_guidance/integrated_v1_6/guidance.json`, ونسخة كود Rule5 الأصلية `agrisense/rule5_guidance_v1_5_frozen.py`.
- وثائق الدمج `docs_unified/*` وملف المتطلبات `requirements-unified.txt`.
- `UPSTREAM_TEAM_SHA256SUMS_ORIGINAL.txt` لحفظ Original manifest و`SHA256SUMS.txt` جديد للإصدار المدمج.

## الملفات القديمة المحفوظة والنسخ القابلة للاستعادة
- Rule 5 v1.4 و`builtin_v1` متاحان في Registry النسخ، وكل الأوزان القديمة لم تُعد صياغتها أو تدريبها.
- Legacy Rules 1–4 موجودة فقط لأغراض التوافق في `vendor/rules` و`component_registry.json`، **ولا تدير Rules 1–4 الجديدة**.
- ZIP الفريق الأصلي وZIP الأمراض الأصلي في ملفات المصدر المنفصلة، ولا يلزم تضمين نسخة ثالثة متكررة داخليًا.

## إضافات حماية الاعتماديات
- `services/integration_dependency_gate.py`: يمنع حذف/تعطيل موديلات مناخ مستخدمة في Crop Profile مفعل، ويرفض الاستبدال غير المفحوص للـPipeline النشط عند الكتابة عبر الـAPI.
- `api/app.py`: يفعّل الحماية على PUT/DELETE الخاصة بالموديلات، ويضيف `GET /api/v1/workflow/dependencies`.
- `tests/test_unified_dependency_guard.py`: 4 اختبارات إضافية للحماية.

- `services/outdoor_weather_screening.py`: أضيف `provisional_combined_ranking` لعرض فرز استشاري مشروط بوجود معلومات الطقس ومسنود بتقييم التربة دون اختلاق درجة مناخ.
