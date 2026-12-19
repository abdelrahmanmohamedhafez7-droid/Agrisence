"""G03 refusals and unavailability, typed so callers cannot treat either as success."""
from __future__ import annotations


class G03Refused(RuntimeError):
    """A correspondence failed: the act is refused and nothing is written.

    ``code`` names the exact failed correspondence (see ``services.g03.constants``). A refusal
    is never converted into an empty result, a partial receipt or a "probably fine" default.
    """

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class G03Unavailable(RuntimeError):
    """A required capability is absent (approved model runtime, decoder, store).

    This is the honest degraded path: the caller records ``UNAVAILABLE_OR_DEGRADED`` and
    publishes no result. It exists so "the model is not installed" never becomes a fabricated
    label or a silent success.
    """

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail
