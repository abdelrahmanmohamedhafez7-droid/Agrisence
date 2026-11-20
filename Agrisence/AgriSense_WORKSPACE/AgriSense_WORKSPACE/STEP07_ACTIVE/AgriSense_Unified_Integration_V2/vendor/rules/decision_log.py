"""Decision log (plan page 9): every decision is stored with its reason,
data source and time. Standard library only; JSON Lines file or in memory."""
import json
from datetime import datetime, timezone

SOURCES = ("sensor", "simulation", "recorded")


class DecisionLog:
    def __init__(self, path=None):
        self.path = path
        self.entries = []

    def record(self, result, *, now=None, command=None, context=None):
        """result: a common.Result (or its dict). command: optional device
        command produced by the rule. Returns the stored entry."""
        d = result.to_dict() if hasattr(result, "to_dict") else dict(result)
        srcs = list(d.get("data_sources") or [])
        bad = [s for s in srcs if s not in SOURCES]
        if bad or not srcs:
            raise ValueError("data source must be written explicitly, one of "
                             f"{SOURCES}; got {srcs}")
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError("timestamp must be timezone-aware")
        entry = {
            "time": now.isoformat(),
            "rule": d.get("rule"),
            "status": d.get("status"),
            "reasons": list(d.get("reasons") or []),
            "missing": list(d.get("missing") or []),
            "references": list(d.get("references") or []),
            "data_sources": srcs,
            "command": command,
            "context": context or {},
        }
        self.entries.append(entry)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    @staticmethod
    def load(path):
        with open(path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
