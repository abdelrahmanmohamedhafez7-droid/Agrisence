import sys, os, datetime as _dt
from unittest import mock
PINNED = _dt.datetime.fromisoformat(sys.argv[1].replace('Z','+00:00'))
V2 = '/tmp/dateproof/AgriSense'
os.chdir(V2); sys.path.insert(0, V2); sys.path.insert(0, V2 + '/tests')
import pytest, tests.test_f03_cp03_connected as T
real = T.datetime
class P:
    def __getattr__(self, n): return getattr(real, n)
    def now(self, tz=None):
        return PINNED.astimezone(tz) if tz is not None else PINNED.replace(tzinfo=None)
TARGET = sys.argv[2] if len(sys.argv) > 2 else 'tests/test_f03_cp03_connected.py::test_B_partial_window_failure_is_conserved'
print('PROBED WALL CLOCK =', sys.argv[1])
with mock.patch.object(T, 'datetime', P()):
    sys.exit(pytest.main(['-p','no:cacheprovider','-q', TARGET]))
