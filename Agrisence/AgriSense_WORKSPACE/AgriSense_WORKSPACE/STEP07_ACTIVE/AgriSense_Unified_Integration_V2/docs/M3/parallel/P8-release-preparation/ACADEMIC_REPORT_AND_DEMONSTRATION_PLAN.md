# Academic report outline and evidence-led demonstration plan

**Status:** preparation template. No academic claims, demonstration recording, live endpoint session, model inference or hardware demonstration was executed for CP04. The Dec 11 Central handoff and source tree are engineering inputs, not peer-reviewed scientific evidence.

## Academic report outline

1. **Title, abstract and scope.** Describe a software architecture and bounded engineering implementation; state whether each result is design, static source inspection, synthetic fixture, historical lane result or integrated execution. No production/physical results unless separately measured.
2. **Problem and objectives.** Decision support for cultivation scenarios; versioned rules/models, explicit evidence quality, workflow separation and safe integration. Avoid promises of yield improvement or autonomous production readiness.
3. **Related work and scientific basis.** Cite reviewed primary sources for each crop range, sensor conversion, model dataset, labels, calibration, disease guidance and irrigation/ventilation policy. Record source version, population, region, limitations and review date. No unsupported conversion or citation by inference.
4. **Requirements and threat model.** J1–J6, G01–G06, MOD-01–12; identity/scope, availability, safety, privacy, model integrity, transport replay, operator boundaries and failure modes. Map every requirement to exact test/evidence and owner.
5. **Architecture and implementation.** Distinguish current source architecture (`CURRENT_BACKEND_ARCHITECTURE.md`) from proposed integration (`TARGET_INTEGRATED_ARCHITECTURE.md`). Identify exact commit/tree, source blobs, data stores, APIs, data flows and authority boundaries. Explicitly note no proof from diagram alone.
6. **Data and methods.** Define crop/domain labels, data provenance, units, calibration, missingness, feature contracts, training/evaluation split, contamination controls, baseline and statistical methods. If unavailable, state no scientific evaluation conducted.
7. **Software verification.** List exact interpreter, dependencies, commands, collected node IDs, test source/commit, fixtures, logs, result and unrun population. Separate historical accepted tests from CP04-new runs and synthetic from owner/field data.
8. **Model evaluation (only when authorized).** Exact artifact/model/scaler hash, dataset version and license, class mapping, preprocessing, reference metrics, confidence calibration, domain shift and human review. Do not infer real-model performance from registry metadata or synthetic fixtures.
9. **Results.** Present only measured values with denominators, uncertainty, test environment, logs and reproducible calculation. Label source presence or design as not experimental results.
10. **Safety, ethics, privacy and limitations.** Advisory vs diagnosis, no unverified sensor inference, no physical effects without separate validation, bias/coverage, image/identity handling, degraded operation, key custody and known external dependencies.
11. **Discussion and conclusion.** Bound conclusions to the tested immutable subject; list integration, runtime, target hardware, owner decision and scientific work still pending.
12. **Appendices.** Traceability matrix, interface and dictionary, exact manifests, test outputs, deviation register, protocols, data/model artifacts, reviewer decisions and full change history.

## Demonstration sequence (future authorized recording)

Use a resettable isolated synthetic dataset first. Record screen plus exact API/service logs and immutable build identity. The demonstrator must not edit policy to fake a passing outcome, invoke physical controls, or use manual Swagger as a substitute for client integration.

1. Show version/commit/manifest and explicit environment = synthetic.
2. Select J1 or J2; enter sourced/quality-tagged synthetic readings; show Rule 1/2 response, coverage, provenance and unsupported/missing evidence behavior.
3. Select J3 or J6; show independent optional branches, one unavailable failure, exact registry/model version and advisory status.
4. Show invalid image rejection and a synthetic accepted image path only if separately authorized; distinguish upload, durable receipt and inference states.
5. Show a simulated pump/window request through an isolated fixture only; show requested/authorized/acknowledged/result statuses separately and no real device. Demonstrate offline => unknown.
6. Show permission/scope refusal, duplicate/replay refusal and model/rule integrity mismatch without modifying active version.
7. Show history and trace IDs; export only permitted synthetic evidence; capture logs and hashes.
8. End with all known limitations, owner decisions, unrun tests and unqualified integration gates on-screen.

## Demonstration evidence record

- Authorized date, operator/reviewer and scope: `TBD`
- Exact client/API/service commits and build hashes: `TBD`
- Synthetic fixture identity and reset procedure: `TBD`
- Exact scenarios/steps and expected outcomes: `TBD`
- Recording path/digest and log/test digests: `TBD`
- Failed/omitted steps and deviations: `TBD`
- Accessibility/privacy review and redactions: `TBD`
- Explicit statement of no field validation / no physical actuation unless separately proven: `TBD`
