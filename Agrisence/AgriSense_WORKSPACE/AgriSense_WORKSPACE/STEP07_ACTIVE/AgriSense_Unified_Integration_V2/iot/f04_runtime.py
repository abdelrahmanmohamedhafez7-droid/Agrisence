"""F04 CP03 — continuous connected runtime.

One bounded, restartable loop that drives real ingress, real command dispatch and real
durable state. It owns NO authority of its own: every decision is delegated to the
existing accepted owners.

Explicitly not re-implemented here (each already exists and is used as-is):

* authorization  -> ``Gateway.issue_command`` reads current F03 authority itself
* command ledger -> ``iot.f03_ledger`` / ``iot.f03_schema``
* outbox         -> ``iot.f03_outbox.claim_next`` / ``dispatch``
* science/rules  -> ``rules`` and ``services``
* transport      -> ``MqttTransport`` (trusted forwarding required)

What this module adds is *orchestration*: a supervisor that pumps the ingress queue,
drains the outbox, routes receipts back through ``Gateway.admit_receipt``, and shuts
everything down deterministically.

Design constraints and why each exists
--------------------------------------
Bounded everywhere. Every wait has a deadline and a maximum iteration count. A runtime
that blocks forever cannot be tested, cannot be shut down, and hides a hung worker
behind a healthy-looking process.

Failures propagate. A worker exception is recorded and re-raised by ``run()``; it is
never swallowed into a log line. ``stop()`` is safe to call from the raising path.

No virtual-clock cheating. The scenario clock and the network timeout budget are
separate. ``receive(timeout_s=...)`` uses real elapsed time; the application clock
advances only when the scenario says so. Conflating them is how a test "proves" a
timeout that never happened.

One owner per sandbox. ``SimulationExecutor`` owns the F02 sandbox for the runtime's
lifetime; nothing else opens a ``ManagedSimulation`` lease concurrently.
"""

from __future__ import annotations

import threading
import uuid
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional

from iot.f04_transport import INBOUND_DELIVERY_KINDS, TransportRefused


class RuntimeRefused(Exception):
    """The runtime could not start, or was asked to do something unsafe."""


class RuntimeFailed(Exception):
    """A worker failed. Carries the original exception, never swallows it."""

    def __init__(self, message, *, cause=None, worker=None):
        super().__init__(message)
        self.cause = cause
        self.worker = worker


#: Delivery kinds that F02 ingress owns. These are the only kinds ``Gateway.ingest``
#: will accept, and the transport must have classified the delivery as one of them.
_INGEST_KINDS = frozenset({'telemetry', 'heartbeat'})

#: Delivery kinds that the F03 receipt boundary owns. An ACK acknowledges a command;
#: a result records what the device reports it did. Neither is a completion, and
#: neither is the same claim as the other.
#: CP03: ``operation_evidence`` is routed exactly like ``result`` -- through the
#: gateway, the F02 principal derivation, the trusted-authority boundary and the durable
#: inbox. It is NOT special-cased into a shortcut, precisely so it cannot bypass the
#: predicates the other receipts must satisfy.
_RECEIPT_KINDS = frozenset({'ack', 'result', 'operation_evidence'})

#: Every inbound kind this runtime recognises, taken from the transport's own
#: constant rather than restated here -- a local copy could drift from the boundary
#: it is supposed to describe. A kind outside this set is refused at the transport
#: boundary rather than forwarded to a boundary chosen by guesswork.
_INBOUND_KINDS = frozenset(INBOUND_DELIVERY_KINDS)


def _receipt_source_id(delivery) -> str:
    """Server-derived identity for where a receipt actually came from.

    C4: the previous expression sliced the last path segment off ``observed_topic``.
    That made a device-influenced string into a receipt source identity, and it made
    two different publishers on different routes collide whenever their topic tails
    matched. This version uses only fields the *server* owns:

    * the stable, independently-verified transport provenance recorded on the
      delivery context (``provenance['topic']`` is the forwarding namespace the
      broker plugin assigned, not the topic the payload claims);
    * the authenticated principal reference and credential version;
    * the node and boot the F01 frame names, which the gateway has already validated.

    If the provenance needed to establish origin is absent, this REFUSES rather than
    falling back to the topic string: an identity that cannot be established is not
    an identity that may be defaulted.

    C01: the accepted broker verifier records this as ``'source_topic'``; an earlier
    revision of this function looked only for ``'topic'``, so *no* real
    broker-forwarded receipt could ever supply it. Both keys are accepted, but neither
    is invented: the value must still be the forwarding namespace the broker assigned,
    and a delivery carrying neither still refuses.
    """
    context = getattr(delivery, 'principal_context', None)
    provenance = dict(getattr(context, 'provenance', {}) or {})
    forwarded_from = provenance.get('topic') or provenance.get('source_topic')
    if not forwarded_from:
        raise RuntimeRefused(
            'a receipt carries no server-recorded forwarding provenance; refusing to '
            'derive a receipt source identity from the delivery topic, because the '
            'topic is not a statement about who published the message')
    principal_ref = getattr(context, 'principal_ref', '') or ''
    credential_version = getattr(context, 'credential_version', None)
    if not principal_ref or not isinstance(credential_version, int):
        raise RuntimeRefused(
            'a receipt carries no authenticated principal identity; a receipt whose '
            'publisher cannot be named cannot be attributed')
    # The digest is over server-owned facts only. Two receipts from different
    # publishers, or through different trusted namespaces, cannot collide here.
    import hashlib
    import json
    material = json.dumps({
        'forwarded_from': forwarded_from,
        'principal_ref': principal_ref,
        'credential_version': credential_version,
        'environment': getattr(context, 'environment', ''),
    }, sort_keys=True, separators=(',', ':'))
    return 'f04receipt:' + hashlib.sha256(material.encode('utf-8')).hexdigest()[:32]


class IngressClassification:
    """What one inbound delivery actually did, in the gateway's own vocabulary.

    C2 exists because the runtime used to test ``outcome == 'accepted'`` for both
    boundaries. ``Gateway.admit_receipt`` never returns ``accepted``: it returns
    ``acknowledged`` for an ACK, ``recorded`` for a result, and
    ``reconciliation_required`` when the ordering boundary observed authority move.
    Treating those as failures made every genuine ACK look refused; treating a
    transport acceptance as success would have made any ACK look like completion.
    The distinction is kept here in named fields so no caller has to re-derive it.
    """

    __slots__ = ('name', 'admitted', 'duplicate', 'acknowledged', 'recorded',
                 'unknown', 'reconciliation_required')

    def __init__(self, name, *, admitted=False, duplicate=False, acknowledged=False,
                 recorded=False, unknown=False, reconciliation_required=False):
        self.name = name
        self.admitted = admitted
        self.duplicate = duplicate
        self.acknowledged = acknowledged
        self.recorded = recorded
        self.unknown = unknown
        self.reconciliation_required = reconciliation_required

    def __repr__(self):
        return f'IngressClassification({self.name!r}, admitted={self.admitted})'


def _classify_ingest(outcome, disposition=None) -> IngressClassification:
    """Classify an F02 ingest outcome without promoting it to a stronger claim.

    CP03 §5.1: ``outcome='accepted'`` is the FROZEN contract for "the ingest boundary
    processed this delivery", and it is NOT a statement that the delivery was new. A
    QoS1 duplicate arrives as ``accepted`` with ``disposition='duplicate'`` -- correct,
    and deliberately unchanged at the gateway. What was wrong was the runtime: it read
    only ``outcome``, so every duplicate was counted as a fresh admission and the
    duplicate counter could never move.

    The two facts are therefore projected separately: admitted counts what the boundary
    accepted, duplicate counts what it recognised as already seen. A delivery does not
    stop being a duplicate because it was accepted.
    """
    if outcome == 'accepted':
        if disposition == 'duplicate':
            return IngressClassification('duplicate', duplicate=True,
                                         admitted=True)
        return IngressClassification('accepted', admitted=True)
    if outcome == 'duplicate':
        # A QoS1 duplicate that the application deduplication boundary has already
        # seen. It was not admitted again, and it is NOT a refusal of the device.
        return IngressClassification('duplicate', duplicate=True)
    if outcome == 'refused':
        return IngressClassification('refused')
    if outcome == 'reconciliation_required':
        return IngressClassification('reconciliation_required',
                                     reconciliation_required=True)
    return IngressClassification('unknown', unknown=True)


def _classify_receipt(outcome, *, duplicate=False) -> IngressClassification:
    """Classify an F03 receipt outcome in its own vocabulary.

    ``acknowledged`` means the device says it received the command. It does not mean
    the command succeeded, and it does not mean the domain operation completed.
    ``recorded`` means the device's result was recorded. Only the domain reconciler
    turns either into completion.

    ``duplicate`` is the inbox's own verdict that this is an IDENTICAL_REPLAY of a
    receipt already stored. It is a property OF the delivery, independent of whether the
    boundary processed it -- exactly as on the ingress side. Carrying it here is what
    lets a redelivery be counted as processed without being counted as new.
    """
    if outcome == 'acknowledged':
        return IngressClassification('acknowledged', admitted=True, acknowledged=True,
                                     duplicate=duplicate)
    if outcome == 'recorded':
        return IngressClassification('recorded', admitted=True, recorded=True,
                                     duplicate=duplicate)
    if outcome == 'refused':
        return IngressClassification('refused')
    if outcome == 'reconciliation_required':
        return IngressClassification('reconciliation_required',
                                     reconciliation_required=True)
    if outcome == 'possibly_sent':
        # The dispatch boundary could not establish whether the frame left the host.
        # That is an uncertain outcome, never a refusal and never a success.
        return IngressClassification('possibly_sent', unknown=True)
    return IngressClassification('unknown', unknown=True)


@dataclass
class RuntimeCounters:
    """What the runtime actually did. Reported, not inferred.

    The counter set deliberately separates claims that are easy to conflate:

    * ``ingress_admitted`` / ``ingress_refused`` / ``ingress_duplicate`` -- F02 ingress.
    * ``receipts_acknowledged`` / ``receipts_recorded`` / ``receipts_refused`` /
      ``receipts_uncertain`` -- the F03 receipt boundary. An ACK is not a result.
    * ``reconciliation_required`` -- the ordering boundary saw authority move. This is
      not a transient error and must not be retried blindly.
    """

    ingress_delivered: int = 0
    #: Deliveries the ingress boundary PROCESSED. Includes duplicates: the boundary did
    #: handle them, and conflating "handled" with "new" is the defect this fixes.
    ingress_processed: int = 0
    #: Deliveries that produced a NEW durable fact. A duplicate never does.
    ingress_newly_admitted: int = 0
    #: ``ingress_admitted`` counts the accepted disposition and is kept for continuity.
    #: Read ``ingress_newly_admitted`` when the question is "how many new facts".
    ingress_admitted: int = 0
    ingress_refused: int = 0
    ingress_duplicate: int = 0
    receipts_admitted: int = 0
    receipts_refused: int = 0
    #: Receipt deliveries the boundary PROCESSED, including identical replays.
    receipts_processed: int = 0
    #: Of those, the ones that produced a NEW durable receipt row. A redelivery of the
    #: same receipt must not move this; that is the whole point of the counter.
    receipts_newly_durable: int = 0
    #: Kept unchanged for continuity: the acknowledged-disposition count.
    receipts_acknowledged: int = 0
    receipts_recorded: int = 0
    receipts_uncertain: int = 0
    reconciliation_required: int = 0
    commands_issued: int = 0
    outbox_claimed: int = 0
    outbox_dispatched: int = 0
    dispatch_refused: int = 0
    dispatch_possibly_sent: int = 0
    loops: int = 0
    idle_polls: int = 0

    def count_ingest(self, classification: IngressClassification) -> None:
        """Count one inbound delivery, separating PROCESSED from NEWLY DURABLE.

        The accepted Gateway pairing is unchanged: ``outcome='accepted'`` with
        ``disposition='duplicate'``. But "accepted" means the boundary processed the
        delivery, NOT that it created a durable fact. A QoS1 redelivery is processed
        and creates nothing.

        So the two questions are answered by two counters and neither is derived from
        the other:

        * ``ingress_processed`` -- deliveries handled, duplicates included;
        * ``ingress_newly_admitted`` -- deliveries that became a NEW durable fact.

        A duplicate therefore advances ``ingress_processed`` and ``ingress_duplicate``
        and leaves ``ingress_newly_admitted`` untouched. ``ingress_admitted`` is kept
        as the accepted-disposition count so no existing reader's meaning changes.
        """
        if classification.duplicate:
            self.ingress_duplicate += 1
        if classification.admitted:
            self.ingress_processed += 1
            self.ingress_admitted += 1
            # A duplicate was processed but produced no new durable fact.
            if not classification.duplicate:
                self.ingress_newly_admitted += 1
        elif classification.duplicate:
            # A duplicate the boundary did not accept is still processed, not refused.
            self.ingress_processed += 1
        else:
            self.ingress_refused += 1
        if classification.reconciliation_required:
            self.reconciliation_required += 1

    def count_receipt(self, classification: IngressClassification) -> None:
        """Count one receipt delivery, separating PROCESSED from NEWLY DURABLE.

        R14 shows one durable receipt across two network deliveries. If the receipt side
        counted both as admissions, a reader taking ``receipts_acknowledged == 2`` would
        conclude two durable facts existed. They would be wrong, and the counters would
        have said so.

        So: a redelivery resolved as a duplicate advances ``receipts_processed`` and
        leaves ``receipts_newly_durable`` alone. ``reconciliation_required`` remains
        distinct -- it is an authority state, not a delivery.
        """
        if classification.acknowledged:
            self.receipts_processed += 1
            self.receipts_acknowledged += 1
            self.receipts_admitted += 1
            if not classification.duplicate:
                self.receipts_newly_durable += 1
        elif classification.recorded:
            self.receipts_processed += 1
            self.receipts_recorded += 1
            self.receipts_admitted += 1
            if not classification.duplicate:
                self.receipts_newly_durable += 1
        elif classification.unknown:
            self.receipts_processed += 1
            self.receipts_uncertain += 1
        else:
            self.receipts_refused += 1
        if classification.reconciliation_required:
            self.reconciliation_required += 1

    def as_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class RuntimeObservation:
    """One turn of the loop, for evidence. Kept small and finite."""

    loop_index: int
    phase: str
    detail: dict = field(default_factory=dict)


class ContinuousRuntime:
    """Supervise the connected loop over an already-constructed Gateway.

    The caller owns construction and destruction of the Gateway, the executor and the
    ledger assignment, because those have their own accepted entry points and their own
    ownership rules. This object owns only the loop.
    """

    #: Hard ceiling on loop turns when ``run()`` is called without an explicit bound.
    #: A development convenience, never a substitute for a scenario's own bound.
    DEFAULT_MAX_LOOPS = 200

    def __init__(self, *, gateway, transport, clock,
                 max_loops: Optional[int] = None,
                 idle_sleep_s: float = 0.02,
                 receive_timeout_s: float = 0.25,
                 drain_outbox: Optional[Callable] = None,
                 issue_command: Optional[Callable] = None,
                 now_utc: Optional[Callable] = None):
        if gateway is None:
            raise RuntimeRefused(
                'a continuous runtime needs a gateway; constructing one without a '
                'gateway would mean inventing an authority')
        if transport is None:
            raise RuntimeRefused('a continuous runtime needs a transport')
        if not callable(clock):
            raise RuntimeRefused(
                'a continuous runtime needs an application clock; defaulting to wall '
                'time would silently couple scenario time to the host calendar')
        # An integrated runtime must not be able to reach a broker on a path that does
        # not carry broker-origin publisher identity. This is the A2 invariant, checked
        # at construction so it cannot be lost later in the run.
        # C3: this check used to be skipped whenever the transport had no ``_config``,
        # which meant a look-alike transport could establish a "trusted" runtime by
        # simply omitting the attribute. Absence of configuration is not an exemption:
        # a transport that cannot declare a trusted forwarding namespace cannot be
        # admitted here at all.
        config = getattr(transport, '_config', None)
        if config is None:
            raise RuntimeRefused(
                'the integrated runtime requires a transport that declares its trusted '
                'forwarding configuration; a transport without one cannot prove that '
                'broker-origin publisher identity reaches this process, and absence of '
                'configuration is not an exemption from that requirement')
        if not getattr(config, 'trusted_prefix', ''):
            raise RuntimeRefused(
                'the integrated runtime requires a trusted forwarding namespace '
                'on its transport; a transport without one would reconstruct the '
                'publisher from the subscriber side, which CP03 does not accept')
        if not getattr(config, 'require_trusted_forwarding', False):
            raise RuntimeRefused(
                'the integrated runtime requires require_trusted_forwarding=True; '
                'without it the transport is permitted to fall back to '
                'subscriber-side reconstruction')

        self._gateway = gateway
        self._transport = transport
        self._clock = clock
        self._max_loops = int(max_loops or self.DEFAULT_MAX_LOOPS)
        self._idle_sleep_s = float(idle_sleep_s)
        self._receive_timeout_s = float(receive_timeout_s)
        self._drain_outbox = drain_outbox
        self._issue_command = issue_command
        # C4: identity of this runtime as an outbox owner. It is stable for the life of
        # the object and is the only owner token passed to the durable outbox, so a
        # claim taken here cannot be re-dispatched under a different owner identity.
        self._owner_token = 'f04-runtime-' + uuid.uuid4().hex
        # Dispatch is enabled when the gateway can actually serve the durable outbox.
        # An explicitly injected callback is retained ONLY as a diagnostic double and
        # is never what the integrated path uses (see `owns_outbox`).
        self._dispatch_enabled = bool(
            getattr(gateway, 'claim_next', None) is not None
            and getattr(gateway, 'dispatch_claimed', None) is not None)
        self._now_utc = now_utc or (lambda: self._clock().isoformat().replace('+00:00', 'Z'))

        self._counters = RuntimeCounters()
        self._observations: list[RuntimeObservation] = []
        self._stop = threading.Event()
        self._started = False
        self._closed = False
        self._failure: Optional[BaseException] = None
        self._failure_worker: Optional[str] = None

    # -- introspection ------------------------------------------------------ #
    @property
    def counters(self) -> RuntimeCounters:
        return self._counters

    @property
    def observations(self) -> tuple[RuntimeObservation, ...]:
        return tuple(self._observations)

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    def stop(self) -> None:
        """Ask the loop to finish after the current turn. Idempotent."""
        self._stop.set()

    def close(self) -> None:
        """Release the transport exactly once. Safe after a failure."""
        if self._closed:
            return
        self._closed = True
        self._stop.set()
        try:
            self._transport.close()
        except Exception:                              # noqa: BLE001
            # Closing a transport that is already broken must not mask the real
            # failure this runtime is about to re-raise.
            pass

    def _record(self, loop_index: int, phase: str, **detail) -> None:
        # Bounded retention: a long run must not grow evidence without limit.
        if len(self._observations) < 500:
            self._observations.append(
                RuntimeObservation(loop_index=loop_index, phase=phase,
                                   detail=dict(detail)))

    # -- the loop ----------------------------------------------------------- #
    def run(self, *, max_loops: Optional[int] = None,
            run_for_s: Optional[float] = None) -> RuntimeCounters:
        """Pump until a bound is reached, ``stop()`` is called, or a worker fails.

        Every exit is a deliberate bound or a propagated failure -- never an
        unbounded block.
        """
        if self._closed:
            raise RuntimeRefused('this runtime has already been closed')
        if self._started:
            raise RuntimeRefused(
                'this runtime has already been run once; a second run would reuse '
                'consumed attestations and is refused rather than silently failing')
        self._started = True

        limit = int(max_loops if max_loops is not None else self._max_loops)
        deadline = None if run_for_s is None else (time.monotonic() + float(run_for_s))

        try:
            for index in range(limit):
                if self._stop.is_set():
                    break
                if deadline is not None and time.monotonic() >= deadline:
                    break
                self._turn(index)
                self._counters.loops += 1
        except BaseException as exc:                  # noqa: BLE001 - recorded, re-raised
            self._failure = exc
            self._record(self._counters.loops, 'worker_failed',
                         worker=self._failure_worker or 'unknown',
                         error=f'{type(exc).__name__}: {exc}',
                         traceback=traceback.format_exc()[-2000:])
            raise
        finally:
            # Whatever happened, the transport must not outlive the loop.
            self.close()

        return self._counters

    def _turn(self, index: int) -> None:
        """One loop turn: ingress first, then outbox, then receipts.

        Ingress precedes dispatch so that an ACK/result already sitting on the wire is
        consumed before new work is created. That ordering matters for the unknown-
        outcome rules: a result must be able to reconcile a dispatch that this same
        turn would otherwise duplicate.
        """
        self._pump_ingress(index)
        self._drain(index)
        self._pump_ingress(index)

    def _pump_ingress(self, index: int) -> None:
        """Take at most one delivery. Bounded, never a busy loop.

        ``receive`` is given a short real deadline. A timeout is a normal idle
        observation, not an error -- but it is counted so that "the runtime did
        nothing" is visible rather than indistinguishable from "the runtime worked".
        """
        try:
            delivery = self._transport.receive(timeout_s=self._receive_timeout_s)
        except TransportRefused as exc:
            # ------------------------------------------------------------------ #
            # CP03 §5.2: a malformed message is contained, not fatal.
            #
            # The adapter refuses ONE payload -- it is not a structurally valid F01 v3
            # message, so its kind cannot be established and is not guessed. That is a
            # per-message verdict. Treating it as a transport failure stopped the whole
            # loop, so a single poisoned frame on the shared uplink could take the
            # runtime down: any publisher could halt a node by sending junk.
            #
            # The carrier is still up, so the loop continues. The refusal is counted and
            # recorded, and NOTHING is admitted -- a payload whose kind cannot be
            # established must never reach a boundary that would have to assume one.
            # ------------------------------------------------------------------ #
            self._counters.ingress_refused += 1
            self._record(index, 'ingress', admitted=False,
                         reason='malformed_message_contained',
                         stage='transport',
                         detail=f'{type(exc).__name__}: {str(exc)[:200]}')
            return
        except Exception as exc:                      # noqa: BLE001
            self._failure_worker = 'ingress'
            raise RuntimeFailed(
                f'ingress receive failed: {type(exc).__name__}: {exc}',
                cause=exc, worker='ingress') from exc
        if delivery is None:
            self._counters.idle_polls += 1
            if self._idle_sleep_s:
                time.sleep(self._idle_sleep_s)
            return

        self._counters.ingress_delivered += 1
        self._route_delivery(index=index, delivery=delivery)

    def _route_delivery(self, *, index: int, delivery) -> None:
        """Route one delivered message to the boundary that owns its kind.

        Extracted from ``_pump_ingress`` so a control can exercise the routing decision
        without racing a real broker into the receive path. The extraction is
        behaviour-preserving: ``_pump_ingress`` calls exactly this method.
        """
        kind = getattr(delivery, 'delivery_kind', None)
        # Direction is an independent transport boundary: a kind routed by a
        # downstream owner must still be explicitly admissible on ingress.
        if kind not in _INBOUND_KINDS:
            self._counters.ingress_refused += 1
            self._record(index, 'ingest', kind=kind, admitted=False,
                         reason='unsupported_delivery_kind', stage='transport')
            return
        try:
            # C1: F04's accepted inbound kinds are telemetry, heartbeat, ack and result
            # (plus capture_status on the camera path). There is no accepted inbound
            # 'receipt': the transport's own default of 'telemetry' is a *delivery*
            # classification, not an authority predicate, and a payload that claims a
            # kind the transport did not classify is refused here rather than silently
            # relabelled. The routing decision is made from the transport's delivery
            # kind plus the frame's validated kind below, never from the payload alone.
            if kind in _RECEIPT_KINDS:
                source_id = _receipt_source_id(delivery)
                outcome = self._gateway.admit_receipt(delivery, source_id=source_id)
                # C2: admit_receipt returns 'acknowledged' for an ACK and 'recorded'
                # for a result, plus 'reconciliation_required' when the ordering
                # boundary saw authority move. None of those is 'accepted'.
                # The inbox's applied verdict distinguishes an IDENTICAL_REPLAY from a
                # first-time application. Without it the receipt side cannot tell a
                # redelivery from a second durable fact.
                applied = outcome.get('applied') or {}
                duplicated = applied.get('outcome') == 'duplicate'
                classification = _classify_receipt(outcome.get('outcome'),
                                                  duplicate=duplicated)
                self._counters.count_receipt(classification)
                self._record(index, 'receipt', kind=kind, admitted=classification.admitted,
                             outcome=outcome.get('outcome'),
                             classification=classification.name,
                             acknowledged=classification.acknowledged,
                             recorded=classification.recorded,
                             reason=outcome.get('reason'))
                return
            if kind not in _INGEST_KINDS:
                # Not an F02 ingress kind and not a receipt kind. Refuse and say so
                # instead of guessing a boundary for it.
                self._counters.ingress_refused += 1
                self._record(index, 'ingest', kind=kind, admitted=False,
                             reason='unsupported_delivery_kind',
                             stage='transport')
                return
            outcome = self._gateway.ingest(delivery)
            classification = _classify_ingest(outcome.get('outcome'),
                                              outcome.get('disposition'))
            self._counters.count_ingest(classification)
            self._record(index, 'ingest', kind=kind, admitted=classification.admitted,
                         duplicate=classification.duplicate,
                         reason=outcome.get('reason'),
                         stage=outcome.get('stage'))
        except Exception as exc:                      # noqa: BLE001
            # A gateway exception is a real failure, not a refusal. Refusals come
            # back as outcome dicts; anything raised here is unexpected and must
            # stop the runtime rather than be counted as a routine refusal.
            self._failure_worker = 'gateway'
            raise RuntimeFailed(
                f'gateway failed handling a {kind!r} delivery: '
                f'{type(exc).__name__}: {exc}',
                cause=exc, worker='gateway') from exc

    def _drain(self, index: int) -> None:
        """Dispatch at most one ready command through the accepted outbox.

        C4: the integrated runtime no longer takes an injected drain callback as its
        normal path. It drives the two accepted gateway boundaries directly --
        ``Gateway.claim_next`` then ``Gateway.dispatch_claimed`` -- which is the same
        durable F03 route the accepted F03 tests use. No second outbox is introduced,
        and no caller-supplied receipt metadata is trusted.

        The outbox owns the claim semantics (reservation, expiry, current authority,
        issued-wire binding, possibly-sent). This runtime only asks it for work and
        reports what the outbox decided.
        """
        if not self._dispatch_enabled:
            return
        try:
            claim = self._gateway.claim_next(owner_token=self._owner_token)
        except Exception as exc:                      # noqa: BLE001
            # A claim failure is a real fault: the outbox could not be read, which is
            # not the same as "there is no work". Record it and stop rather than spin.
            self._failure_worker = 'outbox'
            raise RuntimeFailed(
                f'outbox claim failed: {type(exc).__name__}: {exc}',
                cause=exc, worker='outbox') from exc
        if claim is None:
            return
        self._counters.outbox_claimed += 1
        try:
            outcome = self._gateway.dispatch_claimed(claim, owner_token=self._owner_token)
        except Exception as exc:                      # noqa: BLE001
            self._failure_worker = 'dispatch'
            raise RuntimeFailed(
                f'outbox dispatch failed: {type(exc).__name__}: {exc}',
                cause=exc, worker='dispatch') from exc

        # ``Gateway.dispatch_claimed`` returns a plain dict in the outbox's own
        # vocabulary -- {'outcome': 'dispatched'|'refused'|'failed'|'possibly_sent',
        # 'reason': ..., 'retry_eligible': bool, ...}. Reading it with ``getattr``
        # silently produced None for every field, which made a real dispatch look
        # refused and a possibly-sent look like a clean failure. Read the contract.
        if not isinstance(outcome, dict):
            raise RuntimeFailed(
                f'dispatch_claimed returned {type(outcome).__name__}, not the '
                f'outbox outcome mapping; the runtime cannot classify what it cannot '
                f'read', worker='dispatch')
        decision = outcome.get('outcome')
        dispatched = decision == 'dispatched'
        if dispatched:
            self._counters.outbox_dispatched += 1
        elif decision == 'possibly_sent' or outcome.get('possibly_sent') is True:
            # The frame may have reached the broker. That is not a refusal and must
            # never be retried as though nothing had been sent.
            self._counters.dispatch_possibly_sent += 1
        else:
            self._counters.dispatch_refused += 1
        self._record(index, 'dispatch', claimed=True, dispatched=dispatched,
                     decision=decision, reason=outcome.get('reason'),
                     retry_eligible=outcome.get('retry_eligible'),
                     possibly_sent=outcome.get('possibly_sent'))
