"""Replaceable controller contracts. V1 defaults are recommendation-only."""
from abc import ABC, abstractmethod
from typing import Any

class Controller(ABC):
    @abstractmethod
    def evaluate(self, decision: dict) -> dict:
        raise NotImplementedError

class RecommendationController(Controller):
    def __init__(self, device: str):
        self.device = device
    def evaluate(self, decision: dict) -> dict:
        return {"device": self.device, "mode": "recommendation_only",
                "command": None, "source_decision": decision,
                "executed": False,
                "reason": "Hardware driver and verified interlocks are not configured."}

class IrrigationController(RecommendationController):
    def __init__(self): super().__init__("irrigation")

class VentilationController(RecommendationController):
    def __init__(self): super().__init__("ventilation")
