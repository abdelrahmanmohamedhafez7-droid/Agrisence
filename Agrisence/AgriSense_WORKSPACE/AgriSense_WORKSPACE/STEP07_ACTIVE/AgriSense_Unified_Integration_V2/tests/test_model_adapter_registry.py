import pytest
from models.model_adapters import register_model_adapter, load_model, registered_model_types


def test_model_adapter_registry_supports_new_backend_type():
    class DummyModel:
        pass

    register_model_adapter("test_dummy", lambda path: ("loaded", path))
    assert "test_dummy" in registered_model_types()
    assert load_model("test_dummy", "model.bin") == ("loaded", "model.bin")


def test_model_adapter_registry_rejects_duplicate_without_override():
    register_model_adapter("test_duplicate", lambda path: path)
    with pytest.raises(ValueError, match="already registered"):
        register_model_adapter("test_duplicate", lambda path: path)


def test_model_adapter_registry_rejects_unknown_type():
    with pytest.raises(ValueError, match="Unsupported model type"):
        load_model("not_registered", "model.bin")
