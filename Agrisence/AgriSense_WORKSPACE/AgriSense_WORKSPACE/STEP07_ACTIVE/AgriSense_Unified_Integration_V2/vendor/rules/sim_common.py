"""Shared helpers for the AgriSense simulations (page 7 = sim 6, page 8 = sim 7).

Standard library only. Everything here is SIMULATION: a passing run proves the
software behaves as designed inside the declared assumptions; it does not prove
the real greenhouse behaves the same way (that needs measurement and
calibration after installation).
"""
import random
from bisect import bisect_right
from datetime import datetime, timedelta, timezone

from common import Reading

# Arbitrary start of "local day" for every run (tz-aware, as the rules require).
T0 = datetime(2026, 10, 25, 0, 0, tzinfo=timezone.utc)


def clock(t_s):
    """Simulation second -> tz-aware datetime."""
    return T0 + timedelta(seconds=float(t_s))


class SensorModel:
    """Turns a true value into Reading objects, with realistic defects.

    noise_sd / bias / delay_s : normal measurement behaviour
    dropouts     [(start_s, end_s)] no new sample; the last Reading goes stale
    stuck        [(start_s, end_s)] value frozen, timestamp keeps updating
    disconnected [(start_s, end_s)] value is None (wire off)
    spikes       [(start_s, end_s, offset)] offset added to the sample
    Readings are tagged source="simulation".
    """

    def __init__(self, unit, method=None, period_s=60.0, noise_sd=0.0,
                 bias=0.0, delay_s=0.0, lo=None, hi=None, seed=0):
        if period_s <= 0 or noise_sd < 0 or delay_s < 0:
            raise ValueError("period_s must be > 0; noise_sd, delay_s >= 0")
        self.unit, self.method = unit, method
        self.period_s, self.noise_sd = float(period_s), float(noise_sd)
        self.bias, self.delay_s = float(bias), float(delay_s)
        self.lo, self.hi = lo, hi
        self.dropouts, self.stuck = [], []
        self.disconnected, self.spikes = [], []
        self._rng = random.Random(seed)
        self._ht, self._hv = [], []
        self._next = 0.0
        self._last = None
        self._frozen = None

    @staticmethod
    def _active(windows, t):
        return any(w[0] <= t < w[1] for w in windows)

    def _delayed(self, t_s):
        i = bisect_right(self._ht, t_s - self.delay_s) - 1
        return self._hv[max(i, 0)]

    def read(self, t_s, true_value):
        """Call every simulation step; returns the latest Reading (or None)."""
        self._ht.append(t_s)
        self._hv.append(true_value)
        if t_s + 1e-9 < self._next:
            return self._last
        self._next = t_s + self.period_s
        if self._active(self.dropouts, t_s):
            return self._last                      # stale: old timestamp stays
        if self._active(self.disconnected, t_s):
            self._last = Reading(None, self.unit, self.method, clock(t_s),
                                 "ok", "simulation")
            return self._last
        if self._active(self.stuck, t_s):
            if self._frozen is None:
                self._frozen = (self._last.value if self._last
                                and self._last.value is not None
                                else self._delayed(t_s))
            value = self._frozen
        else:
            self._frozen = None
            value = (self._delayed(t_s) + self.bias
                     + self._rng.gauss(0.0, self.noise_sd))
            for a, b, off in self.spikes:
                if a <= t_s < b:
                    value += off
        if self.lo is not None:
            value = max(self.lo, value)
        if self.hi is not None:
            value = min(self.hi, value)
        self._last = Reading(value, self.unit, self.method, clock(t_s),
                             "ok", "simulation")
        return self._last
