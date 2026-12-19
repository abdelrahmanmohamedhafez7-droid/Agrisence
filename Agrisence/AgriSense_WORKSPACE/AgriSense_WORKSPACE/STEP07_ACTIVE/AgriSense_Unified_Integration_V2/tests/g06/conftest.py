"""GC-G06-S01: the sandbox fixture lives in ``_support`` so the controls read as one story."""
from tests.g06._support import sandbox  # noqa: F401  (re-exported fixture)

__all__ = ["sandbox"]
