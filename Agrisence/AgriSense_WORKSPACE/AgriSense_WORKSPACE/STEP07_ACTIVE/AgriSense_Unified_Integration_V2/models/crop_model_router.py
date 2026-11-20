"""Config-driven, lazy crop-to-model pipeline registry."""
from __future__ import annotations

import importlib
import json
import os
import tempfile
from pathlib import Path
from threading import RLock

from config.settings import BASE_DIR


class CropModelRouter:
    def __init__(self, registry_path: str | Path | None = None):
        self.registry_path = Path(registry_path) if registry_path else BASE_DIR / "config" / "crop_models.json"
        self._lock = RLock()
        self._pipelines = {}
        self._registry = self._read_registry()

    def _read_registry(self):
        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Unable to read crop model registry: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("crops"), dict):
            raise ValueError("Crop model registry must define a crops object.")
        for crop_id, spec in data["crops"].items():
            if not isinstance(crop_id, str) or not crop_id.strip() or not isinstance(spec, dict):
                raise ValueError("Each crop model entry must have a non-empty id and object specification.")
            if spec.get("enabled", True):
                pipeline = spec.get("pipeline")
                if not isinstance(pipeline, str) or ":" not in pipeline:
                    raise ValueError(f"Enabled crop {crop_id!r} must declare pipeline as module:Class.")
                if int(spec.get("forecast_horizon_minutes", 0)) <= 0:
                    raise ValueError(f"Enabled crop {crop_id!r} must declare a positive forecast horizon.")
        default_crop = data.get("default_crop")
        if default_crop not in data["crops"] or not data["crops"][default_crop].get("enabled", True):
            raise ValueError("default_crop must reference an enabled crop.")
        return data

    def reload(self):
        with self._lock:
            candidate = self._read_registry()
            self._registry = candidate
            # Clear every cached pipeline so changed classes/artifact paths take effect.
            self._pipelines.clear()
            return self.list_crops()

    def _commit_registry(self, candidate):
        original = self._registry
        self._registry = candidate
        try:
            # Re-run the exact registry contract before replacing the live file.
            previous = self.registry_path.read_text(encoding="utf-8")
            temp_path = None
            try:
                with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.registry_path.parent,
                                                 prefix=f".{self.registry_path.name}.", suffix=".tmp", delete=False) as stream:
                    json.dump(candidate, stream, ensure_ascii=False, indent=2)
                    stream.write("\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                    temp_path = Path(stream.name)
                # Validate via a separate router before atomic replacement.
                probe = CropModelRouter(temp_path)
                del probe
                os.replace(temp_path, self.registry_path)
            finally:
                if temp_path and temp_path.exists():
                    temp_path.unlink()
            self._registry = self._read_registry()
            self._pipelines.clear()
            return self.list_crops()
        except Exception:
            self._registry = original
            raise

    def upsert_crop_model(self, crop_id: str, spec: dict):
        if not isinstance(crop_id, str) or not crop_id.strip() or not isinstance(spec, dict):
            raise ValueError("crop_id must be non-empty and spec must be an object")
        candidate = json.loads(json.dumps(self._registry))
        candidate.setdefault("crops", {})[crop_id] = spec
        if candidate.get("default_crop") not in candidate["crops"] or not candidate["crops"][candidate["default_crop"]].get("enabled", True):
            candidate["default_crop"] = crop_id
        return self._commit_registry(candidate)

    def delete_crop_model(self, crop_id: str):
        if crop_id not in self._registry.get("crops", {}):
            raise KeyError(crop_id)
        candidate = json.loads(json.dumps(self._registry))
        if len(candidate["crops"]) <= 1:
            raise ValueError("Cannot delete the last registered crop model")
        del candidate["crops"][crop_id]
        if candidate.get("default_crop") == crop_id:
            enabled = [key for key, value in candidate["crops"].items() if value.get("enabled", True)]
            if not enabled:
                raise ValueError("At least one enabled crop model must remain")
            candidate["default_crop"] = enabled[0]
        return self._commit_registry(candidate)

    def list_crops(self):
        return [
            {"id": crop_id, "enabled": bool(spec.get("enabled", True)),
             "pipeline": spec.get("pipeline"), "artifact_family": spec.get("artifact_family"),
             "forecast_horizon_minutes": spec.get("forecast_horizon_minutes")}
            for crop_id, spec in self._registry["crops"].items()
        ]

    def get_pipeline(self, crop_id: str):
        with self._lock:
            spec = self._registry["crops"].get(crop_id)
            if not spec or not spec.get("enabled", True):
                raise KeyError(f"No enabled prediction model is registered for crop {crop_id!r}.")
            if crop_id not in self._pipelines:
                module_name, class_name = spec["pipeline"].split(":", 1)
                module = importlib.import_module(module_name)
                pipeline_class = getattr(module, class_name)
                self._pipelines[crop_id] = pipeline_class()
            return self._pipelines[crop_id]

    def predict(self, crop_id: str, readings):
        pipeline = self.get_pipeline(crop_id)
        pipeline.load_components()
        return pipeline.predict(readings)

    def loaded_crops(self):
        return sorted(self._pipelines)
