"""Explicitly disabled hardware boundary and a pure in-memory ESP32 simulator.

Do NOT replace DisabledESP32Adapter with a real transport until authentication,
command acknowledgments, physical interlocks, watchdog and manual override have
been designed and independently tested on commissioned hardware.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from iot.contracts import TelemetryRejected, validate_telemetry, TELEMETRY_SCHEMA_VERSION


class HardwareNotCommissioned(RuntimeError):
    """The application has no authorized physical actuator or transport."""


class ESP32Adapter(ABC):
    @abstractmethod
    def status(self) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def ingest(self, payload: dict, *, now: datetime | None = None) -> dict:
        raise NotImplementedError

    @abstractmethod
    def send_command(self, command: dict) -> dict:
        raise NotImplementedError


class DisabledESP32Adapter(ESP32Adapter):
    """Production default: always offline; never transmits anything."""

    def status(self) -> dict[str, Any]:
        return {
            "mode": "disabled",
            "connected": False,
            "actuation_enabled": False,
            "telemetry_schema_version": TELEMETRY_SCHEMA_VERSION,
            "reason": "ESP32 driver, credentials and independent safety interlocks are not commissioned",
        }

    def ingest(self, payload: dict, *, now: datetime | None = None) -> dict:
        raise HardwareNotCommissioned("ESP32 telemetry transport is not configured")

    def send_command(self, command: dict) -> dict:
        raise HardwareNotCommissioned("ESP32 actuation is disabled")


class SimulatedESP32Adapter(ESP32Adapter):
    """Offline-only telemetry and heartbeat simulator; never executes commands.

    A monotonic sequence plus timestamp catches replay/duplicates; heartbeat
    freshness is evaluated when status is queried. The simulator is deliberately
    not wired into /api/v1/cycle, actuators, or persistent state.
    """

    def __init__(self, heartbeat_timeout_s: float = 30.0):
        if isinstance(heartbeat_timeout_s, bool) or not isinstance(heartbeat_timeout_s, (int, float)) or not 0 < heartbeat_timeout_s <= 3600:
            raise ValueError("heartbeat_timeout_s must be in (0, 3600]")
        self.heartbeat_timeout_s = float(heartbeat_timeout_s)
        self._device_id: str | None = None
        self._last_sequence: int | None = None
        self._last_seen: datetime | None = None
        self._latest = None

    def ingest(self, payload: dict, *, now: datetime | None = None) -> dict:
        reference = now or datetime.now(timezone.utc)
        frame = validate_telemetry(payload, now=reference)
        if self._device_id is not None and frame.device_id != self._device_id:
            raise TelemetryRejected("Simulator is bound to a different device_id")
        if self._last_sequence is not None and frame.sequence <= self._last_sequence:
            raise TelemetryRejected("Replay/duplicate or out-of-order telemetry sequence")
        if self._latest is not None and frame.timestamp <= self._latest.timestamp:
            raise TelemetryRejected("Telemetry timestamps must be strictly increasing")
        self._device_id = frame.device_id
        self._last_sequence = frame.sequence
        self._last_seen = reference
        self._latest = frame
        return {
            "status": "simulated_telemetry_received",
            "device_id": frame.device_id,
            "sequence": frame.sequence,
            "readings_count": len(frame.readings),
            "simulated": True,
            "actuator_execution_performed": False,
        }

    def status(self, *, now: datetime | None = None) -> dict[str, Any]:
        reference = now or datetime.now(timezone.utc)
        if reference.tzinfo is None or reference.utcoffset() is None:
            raise ValueError("now must be timezone-aware")
        age = None if self._last_seen is None else (
            reference.astimezone(timezone.utc) - self._last_seen.astimezone(timezone.utc)
        ).total_seconds()
        alive = age is not None and 0 <= age <= self.heartbeat_timeout_s
        return {
            "mode": "simulation_only",
            "connected": False,  # never claim a real ESP32 is connected
            "simulated_heartbeat_alive": alive,
            "device_id": self._device_id,
            "last_sequence": self._last_sequence,
            "last_seen": self._last_seen.isoformat() if self._last_seen else None,
            "actuation_enabled": False,
        }

    def simulate_ack(self, command_id: str) -> dict[str, Any]:
        """Test message correlation only; not an actuator acknowledgment."""
        if not isinstance(command_id, str) or not command_id.strip():
            raise ValueError("command_id is required")
        return {"command_id": command_id, "ack": "simulated_only", "simulated": True, "executed": False}

    def send_command(self, command: dict) -> dict:
        raise HardwareNotCommissioned("Simulation is never an actuator control channel")
