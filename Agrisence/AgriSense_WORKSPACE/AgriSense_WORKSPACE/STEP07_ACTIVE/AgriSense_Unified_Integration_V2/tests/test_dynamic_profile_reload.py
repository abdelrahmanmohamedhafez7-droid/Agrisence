import json
from pathlib import Path

from services.profile_service import ProfileService


def test_crop_profiles_can_be_extended_and_reloaded_from_schema_valid_file(tmp_path):
    source = Path(__file__).resolve().parents[1] / "config" / "profiles_dynamic_draft.json"
    data = json.loads(source.read_text(encoding="utf-8"))
    data["crops"]["pepper"] = json.loads(json.dumps(data["crops"]["tomato"]))
    data["crops"]["pepper"]["metadata"].update({"id": "pepper", "display_name": "Pepper"})
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps(data), encoding="utf-8")

    service = ProfileService(path)
    assert "pepper" in {item["id"] for item in service.list_crops()}

    del data["crops"]["pepper"]
    path.write_text(json.dumps(data), encoding="utf-8")
    service.reload()
    assert "pepper" not in {item["id"] for item in service.list_crops()}


def test_profile_service_upsert_and_delete_are_atomic_and_validated(tmp_path):
    source = Path(__file__).resolve().parents[1] / "config" / "profiles_dynamic_draft.json"
    path = tmp_path / "profiles.json"
    path.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    service = ProfileService(path)
    tomato = service.get_crop("tomato")
    pepper = json.loads(json.dumps(tomato))
    pepper["metadata"].update({"id": "pepper", "display_name": "Pepper"})
    service.upsert_crop("pepper", pepper)
    assert "pepper" in {item["id"] for item in service.list_crops()}
    pepper["metadata"]["display_name"] = "Sweet Pepper"
    service.upsert_crop("pepper", pepper)
    assert service.get_crop("pepper")["metadata"]["display_name"] == "Sweet Pepper"
    service.delete_crop("pepper")
    assert "pepper" not in {item["id"] for item in service.list_crops()}


def test_profile_service_rejects_invalid_update_without_corrupting_live_state(tmp_path):
    source = Path(__file__).resolve().parents[1] / "config" / "profiles_dynamic_draft.json"
    path = tmp_path / "profiles.json"
    original = source.read_text(encoding="utf-8")
    path.write_text(original, encoding="utf-8")
    service = ProfileService(path)
    invalid = service.get_crop("tomato")
    invalid["metadata"]["id"] = "wrong-id"
    original_pepper = service.get_crop("pepper")
    try:
        service.upsert_crop("pepper", invalid)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid crop update should fail")
    assert path.read_text(encoding="utf-8") == original
    # Pepper is now a known crop; the rejected update must not have overwritten it.
    live_pepper = service.get_crop("pepper")
    assert live_pepper == original_pepper
