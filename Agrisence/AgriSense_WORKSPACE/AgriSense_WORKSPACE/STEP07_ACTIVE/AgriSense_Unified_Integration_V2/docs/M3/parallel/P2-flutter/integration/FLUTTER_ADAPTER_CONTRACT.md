# Flutter adapter contract — CP02B-R3 integration architecture (NOT ACCEPTED)

Status: implementation recommendation for the external Flutter team. `PROPOSED_MOCK_ONLY` where it touches `G01`–`G06`, `CURRENT_OBSERVED`/`CURRENT_SOURCE_DERIVED` where it touches the pinned backend routes. No Flutter or Dart SDK is installed in this environment, so **every Dart snippet below is illustrative and has not been compiled, analysed or run**; no build, widget test or app test was performed. Nothing here is a production approval, and nothing here authorises live staging traffic.

Read with: `integration/API_INTEGRATION_SEQUENCES.md` (ordered wire sequences), `integration/CURRENT_API_CONSUMER_INDEX.md` (the 57 current routes), `integration/ERROR_AND_RETRY_POLICY.md` (failure model), `integration/ENVIRONMENT_CONFIGURATION.md` (profiles), `mock/SCENARIO_MATRIX.md` (mock behaviour), `contracts/SCREEN_FIELD_BINDING_MATRIX.json` (112 screen bindings).

## 1. What the adapter must guarantee

1. Screen logic never talks to HTTP, never parses JSON and never knows whether the transport is the loopback mock or a future approved backend.
2. One transport is active at a time. There is no automatic live→mock fallback and no header, flag or retry that can create one.
3. A wire value that is absent, null or unknown stays unknown. It is never coerced to `0`, `false`, `""` or "OK".
4. A `202`, an intent id or a `REQUESTED` stage is a **submission**, never a physical result. Only a terminal, state-derived record may be shown as delivered, failed or unknown.
5. Every response is checked for contract identity and version before it reaches a view-model; a mismatch is a client-side refusal, not a degraded guess.
6. Nothing is written offline. There is no actuator command queue, no optimistic confirmation and no background mutation retry.

## 2. Layer boundaries (feature-first)

```
lib/
  core/
    environment/         EnvConfig, ContractProfile, ProfileBanner
    contract/            ContractMeta, ContractPins, CompatibilityChecker
    transport/           AgriTransport, WireRequest/WireResponse, DioTransport, MockTransport,
                         UnapprovedLiveTransport, decorators (correlation, retry, redaction)
    failure/             AppFailure (sealed), FailureMapper, FailurePresenter
    cache/               ScopedReadCache (read-only, TTL, stale marking)
    logging/             RedactingLogger, CorrelationScope
    di/                  Riverpod providers
  features/
    auth/                session_controller, token_store, sign-in screen + view-model
    scope/               farm/unit selector, scoped record repositories
    crops/               crop catalogue, compatibility, pre-planting evaluation
    preplant/            pre-planting record persistence
    monitoring/          existing-cultivation dashboard
    irrigation/          intent, stop, accounting view-model
    ventilation/         independent window A/B view-models
    disease/             capture, receipt/upload, inference job
    alerts/              list, acknowledge, resolve
    automation/          scheduler status, pause/recovery
    history/             telemetry history, image history, reports
    settings/            notification preferences, locale/theme (local only)
    diagnostics/         component rollout (authorized operators only)
```

Rules: `presentation` depends only on its own `application` view-model; view-models depend on `domain` + repository interfaces; `data` implements those interfaces over `AgriTransport` and owns DTO parsing. A widget may import a view-model, never a DTO. A repository may import DTOs, never `dart:ui`, `go_router` or a widget.

Feature verticals map onto the 40 screens (`design/screen-contracts.json`) and the six journeys (`design/journey-screen-map.json`): `A` bootstrap, `B` scope, `C` crop/pre-planting, `D` monitoring, `E` irrigation, `F` ventilation, `G` disease, `H` alerts/automation, `I` history/settings/diagnostics.

## 3. One recommended default stack

| Concern | Recommendation | Why this one |
|---|---|---|
| State + DI | Riverpod 2 (`Provider`, `StateNotifier`, `AsyncValue`) | compile-time safe DI, test overrides, no `BuildContext` in view-models |
| Routing | `go_router` | declarative, deep-link ready, guarded redirects for session state |
| HTTP | `dio` | interceptors for correlation, redaction and retry, plus test `HttpClientAdapter` |
| DTOs | `freezed` + `json_serializable` | explicit `fromJson`, unknown members tolerated, value equality for tests |
| Localisation | `flutter_localizations` + `intl` ARB files | AR/EN from the same keys as `design/localization-contract.json` |
| Secure storage | `flutter_secure_storage` | tokens never in `SharedPreferences` |
| Logging | `logging` + a redaction wrapper | allowlist-based records, no third-party upload |
| Testing | `flutter_test`, `mocktail`, recorded mock payloads as golden fixtures | the R3 example pack is directly usable |

These are recommendations, not requirements imposed on the team. What is required is the boundary set in §1–§2 and the failure model in §9. Do not add a second state-management, routing or HTTP library "just in case"; one of each keeps the package coherent and reviewable.

## 4. Wire DTOs versus domain models

- **Wire DTO** mirrors the envelope exactly: `contract`, `request_id`, `correlation_id`, `scope`, `data` or `error`. Generated, immutable, `additionalProperties: false` in the schemas, so an unexpected key is a parse failure the team must see, not silently ignore.
- **Domain model** is what the screen needs, in local units and local vocabulary: `IrrigationOperation`, `WindowOperation`, `Capture`, `Receipt`, `InferenceJob`, `AlertRecord`, `SchedulerState`, `CropSession`, `CropCandidate`.
- Mapping lives in `data/mappers/`, one function per DTO → domain, pure and unit-testable.
- Quantities are measurements, not bare numbers: `{value, unit, unit_status, state, reason_code, observed_at_utc}` as defined by `schemas/proposed/common/measurement.json`. The domain model therefore keeps the state (`KNOWN`, `UNKNOWN`, `NOT_APPLICABLE`, …) instead of flattening the measurement into a `double?`.
- Inference confidence is `PROBABILITY_0_TO_1` (0.0–1.0); a percentage must be formatted for display only and never parsed back as the wire value.
- No implicit litre/°C conversion and no derivation of CO₂, PPFD, Iglob, tank percentage or litres-from-pulses anywhere in Flutter.
- Three-state values replace nullable booleans and sentinel numbers:

```dart
// Illustrative Dart (not compiled: no Dart SDK in this environment).
sealed class WireValue<T> {
  const WireValue();
  factory WireValue.fromJson(Object? json, T Function(Object?) decode) =>
      json == null ? const Unknown('absent_or_null') : Known(decode(json));
}

final class Known<T> extends WireValue<T> {
  const Known(this.value);
  final T value;
}

final class Unknown<T> extends WireValue<T> {
  const Unknown(this.reason);
  final String reason; // 'absent_or_null' | 'not_applicable' | 'unmapped_enum'
}

final class NotApplicable<T> extends WireValue<T> {
  const NotApplicable(this.reason);
  final String reason; // e.g. indoor-only quantity on an open-field unit
}
```

An unmapped enum member never throws and never becomes the first member:

```dart
// Illustrative Dart (not compiled).
enum LifecycleStage { requested, authorized, dispatched, acknowledged, confirmed, failed, unknownStage, cancelled, unmapped }

LifecycleStage parseStage(String? raw) => switch (raw) {
      'REQUESTED' => LifecycleStage.requested,
      'AUTHORIZED' => LifecycleStage.authorized,
      'DISPATCHED' => LifecycleStage.dispatched,
      'ACKNOWLEDGED' => LifecycleStage.acknowledged,
      'CONFIRMED' => LifecycleStage.confirmed,
      'FAILED' => LifecycleStage.failed,
      'UNKNOWN' => LifecycleStage.unknownStage,
      'CANCELLED' => LifecycleStage.cancelled,
      null => LifecycleStage.unmapped,
      _ => LifecycleStage.unmapped, // keep the raw string in the DTO for diagnostics
    };
```

## 5. Environment configuration (example 1)

```dart
// Illustrative Dart (not compiled).
enum ContractProfile { mock, approvedStagingCandidate }

final class EnvConfig {
  const EnvConfig({
    required this.profile,
    required this.baseUrl,
    required this.contractProfile,
    required this.pinnedContractVersion,
    required this.pinnedSchemaVersion,
    required this.requestTimeout,
    required this.batchSize,
    required this.allowScenarioHeaders,
  });

  final ContractProfile profile;
  final Uri baseUrl;                 // http://127.0.0.1:8765 for the mock profile only
  final String contractProfile;      // 'PROPOSED_MOCK_ONLY' | 'CURRENT_AND_PROPOSED'
  final String pinnedContractVersion; // '1.0.0'
  final String pinnedSchemaVersion;   // '1.0.0'
  final Duration requestTimeout;
  final int batchSize;
  final bool allowScenarioHeaders;   // mock profile only; false for any approved transport

  static const mock = EnvConfig(
    profile: ContractProfile.mock,
    baseUrl: Uri(scheme: 'http', host: '127.0.0.1', port: 8765),
    contractProfile: 'PROPOSED_MOCK_ONLY',
    pinnedContractVersion: '1.0.0',
    pinnedSchemaVersion: '1.0.0',
    requestTimeout: Duration(seconds: 20),
    batchSize: 50,
    allowScenarioHeaders: true,
  );

  // The staging candidate is deliberately not constructible from a build flag: an approved
  // endpoint, contract version, authentication scheme and scope must arrive from General Central.
  static EnvConfig approvedStagingCandidate({required Uri endpoint}) => EnvConfig(
        profile: ContractProfile.approvedStagingCandidate,
        baseUrl: endpoint,
        contractProfile: 'CURRENT_AND_PROPOSED',
        pinnedContractVersion: '1.0.0',
        pinnedSchemaVersion: '1.0.0',
        requestTimeout: Duration(seconds: 20),
        batchSize: 50,
        allowScenarioHeaders: false,
      );
}
```

Rules: no secrets in code or in `--dart-define` files that ship; the mock token is a synthetic constant (`mock-access-token-0001`) that exists only for the mock profile; the staging candidate has no credential at all until Central supplies one through secure storage. The application must show the active profile and the contract profile on every debug build (see `integration/ENVIRONMENT_CONFIGURATION.md`).

## 6. Contract profile selection and compatibility (example 2)

```dart
// Illustrative Dart (not compiled).
final class ContractMeta {
  const ContractMeta({
    required this.contractId,
    required this.contractVersion,
    required this.schemaVersion,
    required this.classification,
    required this.productionApproved,
  });

  final String contractId;
  final String contractVersion;
  final String schemaVersion;
  final String classification; // 'PROPOSED_MOCK_ONLY' | 'CURRENT_OBSERVED' | ...
  final bool productionApproved;

  static ContractMeta fromJson(Map<String, Object?> json) => ContractMeta(
        contractId: json['contract_id']! as String,
        contractVersion: json['contract_version']! as String,
        schemaVersion: json['schema_version']! as String,
        classification: json['classification']! as String,
        productionApproved: json['production_approved']! as bool,
      );
}

final class CompatibilityChecker {
  const CompatibilityChecker(this.pins);

  final ({String contractVersion, String schemaVersion, ContractProfile profile}) pins;

  /// Returns null when the response may be used, or the reason it must be refused.
  String? check(String expectedContractId, ContractMeta meta) {
    if (meta.contractId != expectedContractId) {
      return 'unexpected_contract:${meta.contractId}';
    }
    if (meta.contractVersion != pins.contractVersion ||
        meta.schemaVersion != pins.schemaVersion) {
      return 'version_mismatch:${meta.contractVersion}/${meta.schemaVersion}';
    }
    if (pins.profile == ContractProfile.mock && meta.classification != 'PROPOSED_MOCK_ONLY') {
      return 'classification_mismatch:${meta.classification}';
    }
    if (pins.profile == ContractProfile.approvedStagingCandidate && meta.productionApproved) {
      return 'production_flag_unexpected_for_candidate_profile';
    }
    return null;
  }
}
```

A refusal is a first-class outcome: the screen shows "this build expects contract version 1.0.0 and the service answered 1.1.0 — update the app or the contract", and no data from that response is presented.

## 7. Transport abstraction (examples 3–5)

```dart
// Illustrative Dart (not compiled).
final class WireRequest {
  const WireRequest({
    required this.contractId,
    required this.method,
    required this.path,
    this.query = const {},
    this.body,
    this.idempotencyKey,
    this.journey,
    this.requiresAuth = true,
  });

  final String contractId;
  final String method;   // GET | POST | PUT
  final String path;     // '/api/v2/units/{unit_id}/irrigation/intent' already interpolated
  final Map<String, String> query;
  final Map<String, Object?>? body;
  final String? idempotencyKey; // required for every mutation that declares idempotent=true
  final String? journey;        // mock-only context header
  final bool requiresAuth;
}

final class WireResponse {
  const WireResponse({required this.status, required this.body, required this.headers});

  final int status;
  final Map<String, Object?> body; // decoded JSON object, never a string
  final Map<String, String> headers;
}

abstract interface class AgriTransport {
  Future<WireResponse> send(WireRequest request);
  Future<void> close();
}

/// Mock transport: loopback HTTP to mock/server.py. Never used outside the mock profile.
final class MockTransport implements AgriTransport {
  MockTransport(this._client, this._base, {required bool scenarioMode})
      : _scenarioMode = scenarioMode;

  final Dio _client;
  final Uri _base;
  final bool _scenarioMode;

  @override
  Future<WireResponse> send(WireRequest request) async {
    final response = await _client.request<Map<String, Object?>>(
      '${_base}${request.path}',
      data: request.body,
      queryParameters: request.query,
      options: Options(
        method: request.method,
        headers: {
          'X-Request-Id': CorrelationScope.next(),
          'X-Mock-Mode': _scenarioMode ? 'scenario' : 'replay',
          if (request.journey != null) 'X-Mock-Journey': request.journey!,
          if (request.idempotencyKey != null) 'X-Idempotency-Key': request.idempotencyKey!,
          if (request.requiresAuth) 'Authorization': 'Bearer mock-access-token-0001',
        },
        validateStatus: (_) => true,
      ),
    );
    return WireResponse(
      status: response.statusCode ?? 0,
      body: response.data ?? const {},
      headers: response.headers.map.map((k, v) => MapEntry(k, v.join(','))),
    );
  }

  @override
  Future<void> close() async => _client.close(force: true);
}

/// Live boundary: exists so the seam is real, and refuses until an approved endpoint exists.
final class UnapprovedLiveTransport implements AgriTransport {
  UnapprovedLiveTransport(this._reason);
  final String _reason;

  @override
  Future<WireResponse> send(WireRequest request) {
    throw UnapprovedTransportException(
        'no approved live transport: $_reason. This build must not reach a backend.');
  }

  @override
  Future<void> close() async {}
}
```

A single resolver picks exactly one transport at startup; there is no chain, no fallback decorator and no `catch` that swaps transports:

```dart
// Illustrative Dart (not compiled).
AgriTransport resolveTransport(EnvConfig env, Dio client) {
  switch (env.profile) {
    case ContractProfile.mock:
      return MockTransport(client, env.baseUrl, scenarioMode: true);
    case ContractProfile.approvedStagingCandidate:
      // Fails closed: the approved endpoint, TLS policy and authentication arrive together.
      return UnapprovedLiveTransport('approved staging endpoint not supplied by General Central');
  }
}
```

## 8. Repository interfaces (example 6)

```dart
// Illustrative Dart (not compiled).
abstract interface class IrrigationRepository {
  /// Submits one intent. Never retried blindly; the caller owns the idempotency key.
  Future<Result<IrrigationOperation>> submitIntent({
    required String unitId,
    required String cropSessionId,
    required int? requestedVolumeMl,
    required IntentTrigger trigger,
    required String reasonCode,
    required String idempotencyKey,
  });

  Future<Result<IrrigationOperation>> stop({
    required String unitId,
    required String intentId,
    required String reasonCode,
    required String idempotencyKey,
  });

  /// Reads the authoritative lifecycle record; polling lives in the view-model, not here.
  Future<Result<IrrigationOperation>> read({required String unitId, required String intentId});
}

final class IrrigationRepositoryHttp implements IrrigationRepository {
  IrrigationRepositoryHttp(this._transport, this._compatibility);

  final AgriTransport _transport;
  final CompatibilityChecker _compatibility;

  @override
  Future<Result<IrrigationOperation>> submitIntent({
    required String unitId,
    required String cropSessionId,
    required int? requestedVolumeMl,
    required IntentTrigger trigger,
    required String reasonCode,
    required String idempotencyKey,
  }) async {
    final response = await _transport.send(WireRequest(
      contractId: 'G02-PUMP-INTENT-V1',
      method: 'POST',
      path: '/api/v2/units/$unitId/irrigation/intent',
      idempotencyKey: idempotencyKey,
      body: {
        'crop_session_id': cropSessionId,
        'trigger': trigger.wire,
        'requested_volume_ml': requestedVolumeMl,
        'reason_code': reasonCode,
        'note': null,
      },
    ));
    return decodeEnvelope(response, 'G02-PUMP-INTENT-V1', _compatibility,
        (data) => IrrigationOperationDto.fromJson(data['intent']! as Map<String, Object?>));
  }
}
```

`Result<T>` is `Success<T> | Failure(AppFailure)`; repositories never throw for wire outcomes, and only transport-level catastrophes surface as `Failure(TransportFailure…)`.

## 9. DTO parsing, unknown fields and nulls (examples 7–8)

```dart
// Illustrative Dart (not compiled).
final class Measurement {
  const Measurement({
    required this.value,
    required this.unit,
    required this.unitStatus,
    required this.state,
    required this.reasonCode,
    required this.observedAtUtc,
  });

  final WireValue<double> value;   // null in the wire means unknown, never zero
  final String? unit;             // 'mL', '°C', 'kPa', … as the service states it
  final String unitStatus;        // DOCUMENTED | EXPECTED_TRAINING_UNIT | UNAVAILABLE
  final ValueState state;         // KNOWN | UNKNOWN | NOT_APPLICABLE | PARTIAL
  final String? reasonCode;
  final WireValue<DateTime> observedAtUtc;

  static Measurement fromJson(Map<String, Object?> json) => Measurement(
        value: WireValue.fromJson(json['value'], (v) => (v! as num).toDouble()),
        unit: json['unit'] as String?,
        unitStatus: json['unit_status']! as String,
        state: parseValueState(json['state'] as String?),
        reasonCode: json['reason_code'] as String?,
        observedAtUtc: WireValue.fromJson(json['observed_at_utc'],
            (v) => DateTime.parse(v! as String)),
      );
}

final class IrrigationIntentDto {
  const IrrigationIntentDto({
    required this.intentId,
    required this.cropSessionId,
    required this.stage,
    required this.authorizedVolume,
    required this.confirmedAtUtc,
  });

  final String intentId;
  final String cropSessionId;
  final LifecycleStage stage;
  final Measurement authorizedVolume; // the only water quantity this contract carries
  final WireValue<DateTime> confirmedAtUtc;

  /// Parses exactly the keys the contract declares. `authorized_volume` is a measurement; the
  /// proposed contract has no delivered-water field, so a screen must not invent one.
  static IrrigationIntentDto fromJson(Map<String, Object?> json) => IrrigationIntentDto(
        intentId: json['intent_id']! as String,
        cropSessionId: json['crop_session_id']! as String,
        stage: parseStage((json['lifecycle'] as Map<String, Object?>?)?['stage'] as String?),
        authorizedVolume: Measurement.fromJson(
            json['authorized_volume']! as Map<String, Object?>),
        confirmedAtUtc: WireValue.fromJson(
            ((json['lifecycle'] as Map<String, Object?>?)?['timestamps']
                as Map<String, Object?>?)?['confirmed_at_utc'],
            (v) => DateTime.parse(v! as String)),
      );
}

enum ValueState { known, unknownState, notApplicable, partial, unmapped }

enum WaterState { reserved, known, partial, unknownState, notApplicable, unmapped }

WaterState parseWaterState(String? raw) => switch (raw) {
      'RESERVED' => WaterState.reserved,
      'KNOWN' => WaterState.known,
      'PARTIAL' => WaterState.partial,
      'UNKNOWN' => WaterState.unknownState,
      'NOT_APPLICABLE' => WaterState.notApplicable,
      _ => WaterState.unmapped,
    };
```

Presentation rule for a measurement: `state: KNOWN` renders the value with its `unit`; `UNKNOWN` renders "غير متاح / Not available" plus the reason code; `NOT_APPLICABLE` renders "لا ينطبق / Not applicable". A dash, a zero or an empty bar chart are all forbidden substitutes for unknown. The mock's scenario-only operation record (`/mock/scenario/operations/{id}`) additionally carries `reserved_ml`/`delivered_ml`/`uncertain_ml`; those names are **mock diagnostics**, not proposed contract fields, and may never be bound as if a backend returned them.

## 10. Normalized application failure (example 9)

```dart
// Illustrative Dart (not compiled).
sealed class AppFailure {
  const AppFailure({required this.message, this.correlationId, this.retryable = false});
  final String message;         // user-facing, localised by FailurePresenter
  final String? correlationId;  // support reference, never a token
  final bool retryable;
}

final class InvalidInput extends AppFailure {
  const InvalidInput(super.message, {required this.pointers, super.correlationId})
      : super(retryable: false);
  final List<String> pointers; // '/body/season', '/query/feature_key'
}

final class Unauthenticated extends AppFailure {
  const Unauthenticated({super.correlationId})
      : super(message: 'session_required', retryable: false);
}

final class SessionExpired extends AppFailure {
  const SessionExpired({super.correlationId})
      : super(message: 'session_expired', retryable: false);
}

final class ForbiddenScope extends AppFailure {
  const ForbiddenScope({super.correlationId})
      : super(message: 'outside_your_scope', retryable: false);
}

final class NotFound extends AppFailure { /* … */ }

final class UnsupportedCapability extends AppFailure {
  const UnsupportedCapability({required this.capability, super.correlationId})
      : super(message: 'capability_not_offered', retryable: false);
  final String capability;
}

final class Conflict extends AppFailure { /* terminal state */ }

final class DuplicateOperation extends AppFailure { /* same idempotency key, same operation */ }

final class ServiceUnavailable extends AppFailure {
  const ServiceUnavailable({this.retryAfter, super.correlationId})
      : super(message: 'service_unavailable', retryable: true);
  final Duration? retryAfter;
}

final class ProviderDegraded extends AppFailure { /* advisory provider unavailable */ }

final class TransportFailure extends AppFailure {
  const TransportFailure(super.message, {required this.kind, super.correlationId})
      : super(retryable: true);
  final TransportKind kind; // timeout | offline | dns | tls | cancelled
}

final class VersionIncompatible extends AppFailure {
  const VersionIncompatible({required this.expected, required this.observed})
      : super(message: 'contract_version_mismatch', retryable: false);
  final String expected;
  final String observed;
}

final class UnknownOutcome extends AppFailure {
  const UnknownOutcome({required this.operationId, super.correlationId})
      : super(message: 'outcome_unknown', retryable: false);
  final String operationId;
}

/// The wire emitted a declared code this build does not model. Keep it visible; never rewrite it
/// into a friendlier meaning.
final class UnmappedWireFailure extends AppFailure {
  const UnmappedWireFailure({required this.code, required this.httpStatus, super.correlationId})
      : super(message: 'unmapped_wire_failure', retryable: false);
  final String code;
  final int httpStatus;
}
```

The mapping table is in `integration/ERROR_AND_RETRY_POLICY.md` §3. Two rules are absolute: a declared wire code is never re-mapped to a different meaning, and no generic "something went wrong" replaces a contract-specific refusal.

## 11. Independent operation lifecycle view-model (example 10)

```dart
// Illustrative Dart (not compiled).
final class OperationViewState {
  const OperationViewState({
    required this.operationId,
    required this.kind,
    required this.stage,
    required this.authorizedVolume,
    required this.lastUpdatedUtc,
    required this.polling,
    required this.terminal,
  });

  final String operationId;   // int-… or window intent id
  final OperationKind kind;   // irrigation | windowA | windowB
  final LifecycleStage stage;
  final Measurement authorizedVolume;
  final WireValue<DateTime> lastUpdatedUtc;
  final bool polling;
  final bool terminal;

  /// Delivery is never derived from an authorization. The proposed contract does not carry a
  /// delivered-water quantity, so this getter can only report the authorized amount.
  bool get showsAuthorizedVolume => authorizedVolume.state == ValueState.known;
}

final class OperationController extends StateNotifier<OperationViewState> {
  OperationController(super.initial, this._repository, this._unitId);

  final IrrigationRepository _repository;
  final String _unitId;
  Timer? _timer;
  int _attempt = 0;

  /// One controller instance per operation id. Window A and window B have separate controllers,
  /// so a green window A can never colour window B.
  Future<void> refresh(String intentId) async {
    final result = await _repository.read(unitId: _unitId, intentId: intentId);
    switch (result) {
      case Success(value: final operation):
        state = OperationViewState(
          operationId: operation.intentId,
          kind: state.kind,
          stage: operation.stage,
          authorizedVolume: operation.authorizedVolume,
          lastUpdatedUtc: operation.confirmedAtUtc,
          polling: !_isTerminal(operation.stage),
          terminal: _isTerminal(operation.stage),
        );
        _scheduleNextPoll();
      case Failure(failure: final failure):
        // Keep the last known stage; surface the failure without inventing progress.
        state = state.copyWith(polling: false);
        throw OperationReadFailure(failure);
    }
  }

  static bool _isTerminal(LifecycleStage stage) => switch (stage) {
        LifecycleStage.confirmed ||
        LifecycleStage.failed ||
        LifecycleStage.unknownStage ||
        LifecycleStage.cancelled => true,
        _ => false,
      };

  void _scheduleNextPoll() {
    _timer?.cancel();
    if (state.terminal) return;
    // Bounded backoff: 2s, 4s, 8s, 15s, then 15s. It stops at ten attempts and shows "unknown".
    final delay = Duration(seconds: _attempt >= 4 ? 15 : 2 << _attempt);
    if (_attempt >= 10) {
      state = state.copyWith(polling: false);
      return;
    }
    _attempt += 1;
    _timer = Timer(delay, () => refresh(state.operationId));
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }
}
```

Polling is a presentation concern and never mutates. Cancelling the controller stops the polling, not the physical operation, and the UI says so.

## 12. Scoped read-only cache

- One cache per `(farmId, unitId)` scope, cleared on scope switch, sign-out and profile switch.
- Keys: `(contractId, path, query)`. Values: parsed DTOs plus `fetchedAtUtc`.
- TTL: 30 s for status reads, 5 min for catalogue reads, no TTL eviction for immutable references (crop catalogue) beyond the session.
- Stale data may be **shown with an explicit "as of HH:mm" marker**; it is never presented as current and never used to answer a mutation result.
- No mutation is queued, replayed or optimistically applied. When offline, mutations are unavailable with an explicit message (`offline_no_commands`).

## 13. Logging and redaction

- Record: contract id, method, path **template** (not the interpolated ids), status, declared error code, correlation id, duration, transport kind, retry attempt.
- Never record: `Authorization`, `X-Idempotency-Key` values beyond a hash prefix, credentials, refresh tokens, image bytes, base64 payloads, free-text user notes, or a full response body.
- Redaction is by allowlist in one wrapper (`RedactingLogger`), not by regex denial in every call site.
- Diagnostics use the correlation id echoed by the server; that id is safe to show and to paste into a support ticket.

## 14. Dependency injection and testability

- `agriTransportProvider`, `contractPinsProvider`, `sessionControllerProvider`, one provider per repository, one per view-model family (`StateNotifierProvider.family` keyed by unit or operation id).
- Tests override the transport with `FakeTransport` loaded from recorded payloads. The R3 example pack (`evidence/cp02b-r3/integration-examples.json`) is a ready source: 208 journey/lifecycle exchanges plus 13 supplementary refusals with exact statuses and bodies.
- Golden rule: a widget test may never open a socket. If a test needs the mock, it uses the mock transport pointed at an in-process fake, never a live loopback server in CI.
- For each journey, one integration test replays the recorded exchanges in order and asserts the same screen states the journey document describes.

## 15. Unresolved field guidance (18 fail-closed bindings)

Source: `contracts/SCREEN_FIELD_BINDING_MATRIX.json` (`UNRESOLVED_FAIL_CLOSED`, 18 of 112). None of these blocks its screen: the screen ships, the field renders as unavailable, and the rest of the screen works.

| Screen | Binding | Purpose | Missing contract or evidence | Required UI state | Resolver | Safe guidance | Rendered state |
|---|---|---|---|---|---|---|---|
| `SCR-C03` | `factor_checks[]` | parameter vs optimal range rows | no proven response pointer or adapter in pinned observed fixtures; requires handler/service DTO review or an approved proposed schema | hide the row block, show "not available yet" with a reason code; no inferred limits | General Central source/contract review | render the remaining suitability verdict and limiting factors that *are* proven; never invent ranges | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-C03` | `region_trust` | regional trust indicator | same: no proven wire pointer | neutral placeholder, no badge colour | General Central review | do not use colour to imply trust | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-C03` | `limitations[]` | agronomic limitations list | same | empty-state with reason, not an empty list pretending "none" | General Central review | distinguish "none reported" from "not available" | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-D03` | `sensor.type` | sensor type label | device records are proposed-only; no current typed field | show sensor id only | G01 devices/sensors contract | never infer type from the id string | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-D03` | `sensor.calibration_status` | calibration state | no current or proposed typed field | unavailable chip | future sensors contract | do not infer calibration from readings quality | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-D03` | `sensor.last_reading` | last reading time | proposed telemetry history only, per feature | unavailable timestamp | G02 telemetry history | do not substitute "now" | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-D05` | `climate.buffer_ready` | buffer readiness | no typed field anywhere | unavailable banner | future climate contract | never imply readiness from scheduler state | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-D05` | `branches.rule3` | ventilation branch status | proposed automation status does not expose branches | hide branch chips | G02 automation status extension | do not derive branch state from alerts | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-D05` | `branches.rule4` | irrigation branch status | same | hide | same | same | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-D05` | `branches.rule5` | disease branch status | same | hide | same | same | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-E01` | `irrigation_state.tank_switches` | tank switch states | trusted-internal adapter only; excluded from the consumer surface | unavailable panel | internal adapter decision | never derive tank percentage from a switch | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-E01` | `rule4.recommended_dose` | recommended dose | advisory dose is a trusted-adapter path (`/irrigation/confirmed-dose` excluded) | unavailable dose card | contract review + safety approval | do not compute a dose in Flutter | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-E02` | `operation.expires_at_utc` | expiry time of an intent | the intent schema carries `expires_at_utc`, but the *binding* has no proven observation for this screen | show the field only when the response proves it; otherwise unavailable | observed-fixture review | never count down to an invented expiry | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-F01` | `dwell_constraint` | dwell constraint | ventilation evaluation is simulation-only | unavailable hint | future approved contract | no client-side dwell computation | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-F01` | `weather_safety` | weather safety gate | no typed field | unavailable hint | future approved contract | never infer safety from local weather guesses | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-F04` | `interlocks[]` | interlock list | no typed field | unavailable list | future approved contract | do not fabricate interlock names | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-F04` | `refusal_reasons[]` | refusal reasons | refusals exist as error codes, not as a typed list | show the error message and code instead | error-model extension | map the declared code; do not invent extra reasons | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |
| `SCR-I02` | `session.summary` | session summary card | no typed aggregate | unavailable card | future reports contract | do not aggregate on the client | `UNAVAILABLE` (fail-closed; no number, no colour, no empty list) |

Implementation rule: one `Unavailable(reason)` widget reused across all eighteen, always with the reason code and a stable test key, so a later contract change is a one-line swap.

## 15.1 Contract gaps the team must not paper over

- `G02-PUMP-INTENT-V1` carries `authorized_volume` (a measurement) and the lifecycle, but **no delivered-water quantity**. Delivery accounting exists only on the mock's scenario-only operation record. A screen must therefore show "authorized" and the lifecycle stage, and must not display a delivered volume as if the contract provided one.
- The lifecycle enum has no `PENDING`, `DENIED`, `STOPPED` or `EXPIRED` member; the mock maps those onto `REQUESTED`/`CANCELLED`/`UNKNOWN` plus refusal codes (`mock/SCENARIO_MATRIX.md`).
- The upload receipt has no inference job id; job discovery is scenario-only in the mock.
- Scheduler recovery is a mock-local event observed through `automation/status`.
- No proposed contract exposes tank level, dose recommendation, interlock state or weather-safety gate; all of those remain `UNRESOLVED_FAIL_CLOSED` (§15).

Every row above ends in the same rendered state: `UNAVAILABLE`. `UNAVAILABLE` is a value the widget must display, not an exception to swallow — the tile is present, the field is not.

## 16. What this document does not contain

No compiled Dart, no generated code, no Flutter application, no build output, no live transport, no credential, no production approval and no claim that any of it has been executed. When the Flutter team implements it, the missing evidence is theirs to produce: `flutter analyze`, `flutter test`, and a signed device run against the mock profile.
