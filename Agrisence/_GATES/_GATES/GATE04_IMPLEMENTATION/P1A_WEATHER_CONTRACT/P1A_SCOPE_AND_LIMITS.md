# P1A Weather Graph + Provider Contract

Base: P0 accepted source capture of M11C and M11D (289 SHA-pinned files + exact manifest). No new crop activation.

Changed: `config/workflow_graph.json`, `services/workflow_graph.py`, `services/weather_context.py`. New: `tests/test_gate04_weather_p1a_contract.py`.

Effects: six plan declarations match existing real weather calls; missing current rainfall/wind is `partial` not false `completed`; no weather suitability scoring, new crop ranking, climate model, Rule4 actuator, real simulator, or DB writes.

Requires Windows validation; live external weather call belongs to P1B and is not implied by deterministic mocks.
