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
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional


class RuntimeRefused(Exception):
    """The runtime could not start, or was asked to do something unsafe."""


class RuntimeFailed(Exception):
    """A worker failed. Carries the original exception, never swallows it."""

    def __init__(self, message, *, cause=None, worker=None):
        super().__init__(message)
        self.cause = cause
        self.worker = worker


@dataclass
class RuntimeCounters:
    """What the runtime actually did. Reported, not inferred."""

    ingress_delivered: int = 0
    ingress_admitted: int = 0
    ingress_refused: int = 0
    receipts_admitted: int = 0
    receipts_refused: int = 0
    commands_issued: int = 0
    outbox_claimed: int = 0
    outbox_dispatched: int = 0
    dispatch_refused: int = 0
    loops: int = 0
    idle_polls: int = 0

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
        config = getattr(transport, '_config', None)
        if config is not None:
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
        kind = getattr(delivery, 'delivery_kind', None)
        try:
            if kind == 'receipt':
                source_id = (getattr(delivery, 'observed_topic', '') or '').rsplit('/', 1)[-1]
                outcome = self._gateway.admit_receipt(delivery, source_id=source_id)
                admitted = outcome.get('outcome') == 'accepted'
                if admitted:
                    self._counters.receipts_admitted += 1
                else:
                    self._counters.receipts_refused += 1
                self._record(index, 'receipt', admitted=admitted,
                             outcome=outcome.get('outcome'),
                             reason=outcome.get('reason'))
                return
            outcome = self._gateway.ingest(delivery)
            admitted = outcome.get('outcome') == 'accepted'
            if admitted:
                self._counters.ingress_admitted += 1
            else:
                self._counters.ingress_refused += 1
            self._record(index, 'ingest', kind=kind, admitted=admitted,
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

        The outbox owns claim semantics (including possibly-sent and duplicate rules).
        This runtime only asks it for work and reports what happened.
        """
        if self._drain_outbox is None:
            return
        try:
            result = self._drain_outbox()
        except Exception as exc:                      # noqa: BLE001
            self._failure_worker = 'outbox'
            raise RuntimeFailed(
                f'outbox drain failed: {type(exc).__name__}: {exc}',
                cause=exc, worker='outbox') from exc
        if not result:
            return
        claimed = bool(result.get('claimed'))
        dispatched = bool(result.get('dispatched'))
        if claimed:
            self._counters.outbox_claimed += 1
        if dispatched:
            self._counters.outbox_dispatched += 1
        elif claimed:
            self._counters.dispatch_refused += 1
        self._record(index, 'dispatch', claimed=claimed, dispatched=dispatched,
                     reason=result.get('reason'))
