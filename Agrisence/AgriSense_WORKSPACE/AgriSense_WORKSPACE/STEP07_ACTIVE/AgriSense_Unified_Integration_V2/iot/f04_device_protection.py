"""Supervised, in-process simulation timeout processing; never hardware safety."""
from datetime import datetime, timezone
from threading import Event, Lock, Thread


class SimulationProtectionLoop:
    """Process persisted deadlines independently of MQTT or incoming commands.

    The owning supervisor MUST monitor ``failure``/``is_alive`` and restart or
    fail closed on a stopped loop. A process that is not running cannot operate a
    timer; starting again evaluates the persisted deadline immediately. A clock
    regression is recorded as a failure, not hidden by fabricating timestamps.
    """
    def __init__(self, *, receiver, node, interval_s=0.1, clock=None):
        if not 0 < interval_s <= 1:
            raise ValueError('protection interval must be > 0 and <= 1 second')
        self.receiver, self.node = receiver, node
        self.interval_s = interval_s
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._stop = Event()
        self._lock = Lock()
        self._failure = None
        self._thread = None

    @property
    def failure(self):
        with self._lock:
            return self._failure

    @property
    def is_alive(self):
        return self._thread is not None and self._thread.is_alive()

    def _tick(self):
        return self.receiver.protection_tick(self.node, now=self.clock())

    def start(self):
        if self._thread is not None:
            raise RuntimeError('protection loop may only be started once')
        # Recover an expired operation before reporting the loop ready.
        try:
            self._tick()
        except Exception as exc:
            with self._lock:
                self._failure = exc
            raise
        self._thread = Thread(target=self._run, name='f04-simulation-protection', daemon=True)
        self._thread.start()
        return self

    def _run(self):
        while not self._stop.wait(self.interval_s):
            with self._lock:
                try:
                    self._tick()
                except Exception as exc:
                    self._failure = exc
                    return

    def consume_if_healthy(self, *, receiver, node, effect):
        """Serialize a local simulator effect with the required protection loop.

        This is not a network lock or a physical safety guarantee. A fresh
        protection tick checks trusted UTC/high-water and any persisted deadline
        before the local effect. A stopped, failed, or foreign supervisor refuses.
        """
        with self._lock:
            if (receiver is not self.receiver or node is not self.node or
                    self._failure is not None or self._stop.is_set() or
                    self._thread is None or not self._thread.is_alive()):
                raise RuntimeError('required simulation supervision is not healthy')
            try:
                self._tick()
            except Exception as exc:
                self._failure = exc
                self._stop.set()
                raise RuntimeError('required simulation supervision failed') from exc
            return effect()

    def close(self, *, timeout=5):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)
            if self._thread.is_alive():
                raise RuntimeError('protection loop did not stop')

    def __enter__(self):
        return self.start()

    def __exit__(self, *args):
        self.close()
