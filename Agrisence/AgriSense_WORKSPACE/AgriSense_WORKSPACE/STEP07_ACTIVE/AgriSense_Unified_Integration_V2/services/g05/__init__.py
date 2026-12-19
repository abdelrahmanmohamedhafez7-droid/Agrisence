"""G05 -- component replacement hardening (GC-G05-S01).

G05 is a *consumer* package. It adds no registry, no workflow engine, no database authority and no
plugin loader: every capability it exercises is an existing accepted implementation, driven through
its public functions inside an isolated allocation. What G05 contributes is the executable
replacement evidence the V4 acceptance matrix (MOD-01..MOD-12) asks for, and a record of what could
not be executed.

The package deliberately contains no rule, model, calibration or transport logic of its own. If a
control needed such logic to pass, that would be a finding to report, not code to add here.
"""

__all__ = ["allocation", "constants", "inventory", "models", "rules", "graph", "sensors",
           "transport", "concurrency", "a6"]
