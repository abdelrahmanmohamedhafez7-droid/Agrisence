"""Runtime crop profile registry with validated, atomic configuration updates."""
from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path

from rules.profile_validator import validate_profiles


class ProfileService:
    def __init__(self, path=None):
        self.path = Path(path) if path else Path(__file__).resolve().parents[1] / "config" / "profiles_dynamic_draft.json"
        self.data = self._load()

    def _read(self):
        try:
            with self.path.open(encoding="utf-8") as stream:
                data = json.load(stream)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Unable to load crop profiles {self.path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("Crop profiles root must be an object")
        return data

    @staticmethod
    def _validate(data):
        report = validate_profiles(data)
        if not report.get("valid"):
            raise ValueError(f"Invalid crop profiles: {report.get('errors', [])}")
        return report

    def _load(self):
        data = self._read()
        self._validate(data)
        return data

    def _commit(self, candidate):
        self._validate(candidate)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent,
                                             prefix=f".{self.path.name}.", suffix=".tmp", delete=False) as stream:
                json.dump(candidate, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
                temp_path = Path(stream.name)
            os.replace(temp_path, self.path)
        finally:
            if temp_path and temp_path.exists():
                temp_path.unlink()
        self.data = candidate
        return self.list_crops()

    def list_crops(self):
        return [
            {"id": key,
             "display_name": value.get("metadata", {}).get("display_name", key),
             "enabled": value.get("metadata", {}).get("enabled", True)}
            for key, value in self.data.get("crops", {}).items()
        ]

    def get_crop(self, crop_id):
        crop = self.data.get("crops", {}).get(crop_id)
        if crop is None:
            raise KeyError(crop_id)
        return copy.deepcopy(crop)

    def upsert_crop(self, crop_id: str, profile: dict):
        """Add or replace a crop only when the complete profiles document validates."""
        if not isinstance(crop_id, str) or not crop_id.strip() or not isinstance(profile, dict):
            raise ValueError("crop_id must be non-empty and profile must be an object")
        metadata = profile.get("metadata")
        if not isinstance(metadata, dict) or metadata.get("id") != crop_id:
            raise ValueError("profile.metadata.id must match crop_id")
        candidate = copy.deepcopy(self.data)
        candidate.setdefault("crops", {})[crop_id] = copy.deepcopy(profile)
        return self._commit(candidate)

    def delete_crop(self, crop_id: str):
        if crop_id not in self.data.get("crops", {}):
            raise KeyError(crop_id)
        candidate = copy.deepcopy(self.data)
        if len(candidate.get("crops", {})) <= 1:
            raise ValueError("Cannot delete the last configured crop")
        del candidate["crops"][crop_id]
        return self._commit(candidate)

    def reload(self):
        # Load and validate into a temporary value before replacing live state.
        candidate = self._load()
        self.data = candidate
        return self.list_crops()
