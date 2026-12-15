"""Single-owner execution for Paho's public network and publication APIs.

Normal admission and authority remain in their respective owners. The worker
drives the Paho loop, subscription and lifecycle. It can park at a reservation
so the authority-owning caller invokes publish exclusively and retains its
handoff until that invocation returns.
"""
from __future__ import annotations

import queue
import threading
import time
from contextlib import contextmanager

from iot.f04_transport import TransportUnavailable


class LifecycleStopped(TransportUnavailable):
    pass


class _Call:
    def __init__(self, func, args, kwargs):
        self.func, self.args, self.kwargs = func, args, kwargs
        self.done = threading.Event()
        self.value = None
        self.error = None

    def run(self):
        try:
            self.value = self.func(*self.args, **self.kwargs)
        except BaseException as exc:
            self.error = exc
        finally:
            self.done.set()


class _PublicationReservation:
    """Rendezvous: readiness precedes authority validation; no later queue wait."""
    def __init__(self, owner):
        self.owner = owner
        self.state = 'NOT_STARTED'
        self.ready = threading.Event()
        self.proceed = threading.Event()
        self.done = threading.Event()
        self.caller_thread = None
        self.value = None
        self.error = None

    def cancel_locked(self):
        if self.state in ('NOT_STARTED', 'READY'):
            self.state = 'CANCELLED_BEFORE_START'
            self.ready.set()
            self.proceed.set()

    def run(self):
        with self.owner._guard:
            if self.state == 'CANCELLED_BEFORE_START' or self.owner._closed:
                self.cancel_locked()
                self.owner._reservations.discard(self)
                self.done.set()
                return
            self.state = 'READY'
            self.ready.set()
        self.proceed.wait()
        with self.owner._guard:
            self.owner._reservations.discard(self)
            self.done.set()

    def call(self, func):
        with self.owner._guard:
            if self.owner._closed or self.state != 'READY':
                raise LifecycleStopped('publication reservation cancelled before start')
            self.caller_thread = threading.current_thread()
            self.state = 'STARTED'
        # The caller owns the existing authority lease. The network worker is
        # parked at this rendezvous, so executing here is exclusive and removes
        # the second thread-scheduling/queue wait after the authority observation.
        try:
            self.value = func()
        except BaseException as exc:
            self.error = exc
        finally:
            with self.owner._guard:
                self.state = 'COMPLETED'
                self.proceed.set()
        if self.error is not None:
            raise self.error
        return self.value


class MqttNetworkOwner:
    """Drive the connected Paho client using its public non-threaded loop.

    No external client loop may run concurrently. A caller never times out a
    queued publication and then releases its authority while the queued call is
    still able to execute. Disconnect/reconnect does not make an application
    publish and the Paho client retains its normal in-flight state.
    """
    def __init__(self, client):
        self.client = client
        self._queue = queue.Queue()
        self._guard = threading.Lock()
        self._stop = threading.Event()
        self._reconnect_allowed = threading.Event()
        self._reconnect_allowed.set()
        self._closed = False
        self._reservations = set()
        self._failure = None
        self._thread = threading.Thread(target=self._run, name='f04-mqtt-network-owner', daemon=True)

    def start(self):
        self._thread.start()

    def call(self, func, *args, **kwargs):
        if threading.current_thread() is self._thread:
            raise LifecycleStopped('reentrant network owner call refused')
        with self._guard:
            if any(r.state == 'STARTED' and r.caller_thread is threading.current_thread()
                   for r in self._reservations):
                raise LifecycleStopped('reentrant network owner call refused')
        job = _Call(func, args, kwargs)
        with self._guard:
            if self._closed or self._failure is not None:
                raise LifecycleStopped('network owner is stopped')
            self._queue.put(job)
        job.done.wait()
        if job.error is not None:
            raise job.error
        return job.value

    @contextmanager
    def reserve_publication(self, timeout=10.0):
        """Reserve the network executor before caller-owned authority is read.

        The worker waits at READY while the caller checks authority. Cancellation
        before STARTED is final under _guard. A started call is never abandoned.
        """
        if threading.current_thread() is self._thread:
            raise LifecycleStopped('reentrant network owner reservation refused')
        reservation = _PublicationReservation(self)
        with self._guard:
            if self._closed or self._failure is not None:
                raise LifecycleStopped('network owner is stopped')
            self._reservations.add(reservation)
            self._queue.put(reservation)
        if not reservation.ready.wait(timeout):
            with self._guard:
                reservation.cancel_locked()
            raise LifecycleStopped('publication reservation timed out before start')
        try:
            with self._guard:
                if reservation.state != 'READY' or self._closed:
                    raise LifecycleStopped('publication reservation cancelled before start')
            yield reservation
        finally:
            with self._guard:
                reservation.cancel_locked()

    def pause_reconnect(self):
        """Suspend reconnect attempts without touching Paho client state."""
        self._reconnect_allowed.clear()

    def resume_reconnect(self):
        self._reconnect_allowed.set()

    def close(self, timeout=6.0):
        with self._guard:
            self._closed = True
            self._stop.set()
            for reservation in tuple(self._reservations):
                reservation.cancel_locked()
        self._thread.join(timeout)
        if self._thread.is_alive():
            raise LifecycleStopped('network owner did not stop within deadline')

    def _run(self):
        retry_at = None
        try:
            while not self._stop.is_set():
                # Process a bounded number before servicing network I/O.
                for _ in range(32):
                    if self._stop.is_set():
                        break
                    try:
                        job = self._queue.get_nowait()
                    except queue.Empty:
                        break
                    job.run()
                if self._stop.is_set():
                    break
                if retry_at is not None:
                    if not self._reconnect_allowed.is_set():
                        self._stop.wait(0.1)
                        continue
                    delay = max(0.0, retry_at - time.monotonic())
                    if delay:
                        self._stop.wait(min(delay, 0.1))
                        continue
                    try:
                        result = self.client.reconnect()
                        if int(result) != 0:
                            retry_at = time.monotonic() + 1.0
                            continue
                        retry_at = None
                    except OSError:
                        retry_at = time.monotonic() + 1.0
                        continue
                result = self.client.loop(timeout=0.1)
                if int(result) != 0:
                    retry_at = time.monotonic() + 1.0
        except BaseException as exc:
            self._failure = exc
        finally:
            try:
                self.client.disconnect()
            except Exception:
                pass
            with self._guard:
                self._closed = True
                while True:
                    try:
                        job = self._queue.get_nowait()
                    except queue.Empty:
                        break
                    job.error = LifecycleStopped('network owner stopped before call')
                    if isinstance(job, _PublicationReservation):
                        job.cancel_locked()
                        self._reservations.discard(job)
                    job.done.set()
