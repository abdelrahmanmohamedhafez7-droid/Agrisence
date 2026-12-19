"""The one refusal type G04 exposes, carrying a stable code and a human reason."""
from __future__ import annotations


class G04Refused(RuntimeError):
    """A G04 operation was refused for a named reason. Never raised for an unexpected error."""

    def __init__(self, code: str, detail: str = "") -> None:
        self.code = str(code)
        self.detail = detail or ""
        super().__init__(f"{self.code}: {self.detail}" if self.detail else self.code)

    def as_json(self) -> dict:
        return {"code": self.code, "detail": self.detail}


__all__ = ["G04Refused"]
