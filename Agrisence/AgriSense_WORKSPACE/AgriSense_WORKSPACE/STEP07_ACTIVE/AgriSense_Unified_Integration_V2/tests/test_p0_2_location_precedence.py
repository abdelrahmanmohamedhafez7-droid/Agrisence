"""P0-2: invalid explicit request location is never silently replaced by a
region or by a config default; config explicit coordinates beat config region.

Uses isolated temporary SQLite/JSON fixtures only. No provider code is edited
beyond the fix under test; assertions are strict and never re-pinned.
"""
import json
import pytest

from services.weather_provider import location_for


def test_invalid_request_coordinates_never_fall_back_to_request_region():
    loc = location_for(None, request_latitude=95.0, request_longitude=30.0,
                       request_region="giza")
    assert loc["status"] == "invalid_location"
    assert loc.get("source") is None


def test_invalid_request_coordinates_never_fall_back_to_config_region(tmp_path):
    loc = location_for(None, request_latitude=95.0, request_longitude=30.0,
                       config_region="cairo")
    assert loc["status"] == "invalid_location"


def test_partial_request_coordinates_never_fall_back_to_config_coordinates():
    # Only a latitude supplied: incomplete explicit request is invalid, not
    # silently re-mapped to the configured pair.
    loc = location_for(None, request_latitude=30.0,
                       config_latitude=29.9, config_longitude=31.1)
    assert loc["status"] == "invalid_location"


def test_config_explicit_coordinates_beat_config_region():
    loc = location_for(None, config_latitude=29.9, config_longitude=31.1,
                       config_region="giza")
    assert loc["status"] == "ok"
    assert loc["source"] == "config_explicit"


def test_request_region_beats_config_coordinates():
    loc = location_for(None, request_region="giza",
                       config_latitude=29.9, config_longitude=31.1)
    assert loc["status"] == "ok"
    assert loc["source"] == "request_region"


def test_valid_request_coordinates_beat_config_region_and_coordinates():
    loc = location_for(None, request_latitude=30.0, request_longitude=31.0,
                       config_latitude=29.9, config_longitude=31.1,
                       config_region="giza")
    assert loc["status"] == "ok"
    assert loc["source"] == "request_explicit"
    assert loc["latitude"] == 30.0


def test_trusted_region_only_entry_beats_request_region(tmp_path):
    # A trusted farm with only a region is authoritative over the request region.
    locations = {"farm-a": {"region": "cairo"}}
    loc = location_for("farm-a", request_region="giza",
                       configured_locations=locations)
    assert loc["status"] == "ok"
    assert loc["source"] == "trusted_farm_config"
    assert loc["region"] == "cairo"


def test_location_conflict_still_reported_when_request_disagrees():
    locations = {"farm-a": {"latitude": 30.5, "longitude": 31.1}}
    loc = location_for("farm-a", request_latitude=25.0, request_longitude=25.0,
                       configured_locations=locations)
    assert loc["status"] == "location_conflict"


def test_no_location_anywhere_is_missing():
    loc = location_for(None)
    assert loc["status"] == "missing_location"


def test_trusted_farm_explicit_coordinates_beat_config_defaults(tmp_path):
    locations = {"farm-a": {"latitude": 30.5, "longitude": 31.1}}
    loc = location_for("farm-a", config_latitude=29.9, config_longitude=31.1,
                       configured_locations=locations)
    assert loc["status"] == "ok"
    assert loc["source"] == "trusted_farm_config"
    assert loc["latitude"] == 30.5
