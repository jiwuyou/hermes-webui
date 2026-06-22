import json
import socket
import urllib.error

import pytest


class _FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, *args):
        return json.dumps(self.payload).encode("utf-8")


def _allow_public_dns(monkeypatch, providers, address="93.184.216.34"):
    def fake_getaddrinfo(host, port, type=0, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]

    monkeypatch.setattr(providers.socket, "getaddrinfo", fake_getaddrinfo)


def test_probe_custom_provider_models_fetches_openai_compatible_catalog(monkeypatch):
    import api.providers as providers

    _allow_public_dns(monkeypatch, providers)
    seen = {}

    def fake_open(req, *, timeout):
        seen["url"] = req.full_url
        seen["authorization"] = req.headers.get("Authorization")
        seen["timeout"] = timeout
        return _FakeResponse(
            {
                "data": [
                    {"id": "glm-5.1-air", "name": "GLM 5.1 Air"},
                    {"id": "deepseek-chat"},
                ]
            }
        )

    monkeypatch.setattr(providers, "_open_custom_provider_request", fake_open)

    result = providers.probe_custom_provider_models(
        base_url="https://api.example.test/v1",
        api_key="sk-test-123",
        provider_type="openai-compatible",
    )

    assert result["ok"] is True
    assert seen["url"] == "https://api.example.test/v1/models"
    assert seen["authorization"] == "Bearer sk-test-123"
    assert result["suggested_name"] == "Example"
    assert [m["id"] for m in result["models"]] == ["glm-5.1-air", "deepseek-chat"]


def test_probe_custom_provider_prefers_api_name_from_response(monkeypatch):
    import api.providers as providers

    _allow_public_dns(monkeypatch, providers)

    def fake_open(req, *, timeout):
        return _FakeResponse(
            {
                "provider_name": "OpenHouse Gateway",
                "data": [{"id": "gateway-model"}],
            }
        )

    monkeypatch.setattr(providers, "_open_custom_provider_request", fake_open)

    result = providers.probe_custom_provider_models(
        base_url="https://gateway.example.test",
        api_key="sk-test-123",
    )

    assert result["ok"] is True
    assert result["suggested_name"] == "OpenHouse Gateway"
    assert result["models"] == [{"id": "gateway-model", "label": "gateway-model"}]


def test_probe_custom_provider_models_classifies_auth_and_incompatible(monkeypatch):
    import api.providers as providers

    invalid = providers.probe_custom_provider_models(base_url="notaurl://bad")
    assert invalid["ok"] is False
    assert invalid["error"]["kind"] == "network"

    _allow_public_dns(monkeypatch, providers)

    def fake_auth_error(req, *, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr(providers, "_open_custom_provider_request", fake_auth_error)
    auth = providers.probe_custom_provider_models(base_url="https://api.example.test", api_key="bad")
    assert auth["ok"] is False
    assert auth["error"]["kind"] == "auth"

    def fake_missing_models(req, *, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)

    monkeypatch.setattr(providers, "_open_custom_provider_request", fake_missing_models)
    missing = providers.probe_custom_provider_models(base_url="https://api.example.test")
    assert missing["ok"] is False
    assert missing["error"]["kind"] == "incompatible"

    def fake_bad_shape(req, *, timeout):
        return _FakeResponse({"object": "list"})

    monkeypatch.setattr(providers, "_open_custom_provider_request", fake_bad_shape)
    incompatible = providers.probe_custom_provider_models(base_url="https://api.example.test")
    assert incompatible["ok"] is False
    assert incompatible["error"]["kind"] == "incompatible"


def test_probe_custom_provider_blocks_private_targets_and_redirects(monkeypatch):
    import api.providers as providers

    monkeypatch.delenv("HERMES_WEBUI_ALLOW_PRIVATE_PROVIDER_PROBE", raising=False)
    local = providers.probe_custom_provider_models(base_url="http://127.0.0.1:11434")
    assert local["ok"] is False
    assert local["error"]["kind"] == "security"

    def fake_private_dns(host, port, type=0, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.25", port))]

    monkeypatch.setattr(providers.socket, "getaddrinfo", fake_private_dns)
    private_dns = providers.probe_custom_provider_models(base_url="https://api.example.test")
    assert private_dns["ok"] is False
    assert private_dns["error"]["kind"] == "security"

    handler = providers._CustomProviderNoRedirectHandler()
    req = urllib.request.Request("https://api.example.test/v1/models")
    with pytest.raises(urllib.error.HTTPError) as raised:
        handler.redirect_request(req, None, 302, "Found", {}, "https://other.example.test/")
    assert raised.value.code == 302


def test_save_custom_provider_writes_hermes_config(monkeypatch, tmp_path):
    import yaml
    import api.providers as providers

    _allow_public_dns(monkeypatch, providers)
    config_path = tmp_path / "config.yaml"
    monkeypatch.setattr(providers, "_get_config_path", lambda: config_path)
    monkeypatch.setattr(providers, "reload_config", lambda: None)
    monkeypatch.setattr(providers, "invalidate_models_cache", lambda: None)

    result = providers.save_custom_provider(
        {
            "name": "DeepSeek Compatible",
            "base_url": "https://api.deepseek.example/v1/",
            "api_key": "sk-deepseek-test",
            "provider_type": "openai-compatible",
            "default_model": "deepseek-chat",
            "models": [{"id": "deepseek-chat"}, {"id": "deepseek-reasoner"}],
        }
    )

    assert result["ok"] is True
    assert result["provider"] == "custom:deepseek-compatible"
    saved = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert saved["model"]["provider"] == "custom:deepseek-compatible"
    assert saved["model"]["default"] == "deepseek-chat"
    assert saved["model"]["base_url"] == "https://api.deepseek.example/v1"
    assert saved["model"]["api_key"] == "sk-deepseek-test"
    assert saved["custom_providers"][0]["name"] == "DeepSeek Compatible"
    assert saved["custom_providers"][0]["models"] == ["deepseek-chat", "deepseek-reasoner"]


def test_custom_provider_list_exposes_metadata_without_secret(monkeypatch):
    import api.providers as providers

    monkeypatch.setattr(
        providers,
        "get_config",
        lambda: {
            "model": {"provider": "custom:agent37"},
            "custom_providers": [
                {
                    "name": "Agent37",
                    "provider_type": "openai-compatible",
                    "base_url": "https://agent37.example/v1",
                    "api_key": "sk-secret",
                    "model": "agent37-default",
                    "models": [{"id": "agent37-default", "label": "Agent 37 Default"}],
                }
            ],
        },
    )
    monkeypatch.setattr(providers, "plugin_model_provider_ids", lambda: set())

    result = providers.get_providers()
    provider = next(p for p in result["providers"] if p["id"] == "custom:agent37")

    assert provider["display_name"] == "Agent37"
    assert provider["base_url"] == "https://agent37.example/v1"
    assert provider["provider_type"] == "openai-compatible"
    assert provider["default_model"] == "agent37-default"
    assert provider["api_key_set"] is True
    assert "api_key" not in provider
    assert provider["models"] == [{"id": "agent37-default", "label": "Agent 37 Default"}]


def test_workspace_tree_defaults_to_configured_root_and_lazy_loads(monkeypatch, tmp_path):
    import api.workspace as workspace

    root = tmp_path / "root"
    (root / "project-a" / "nested").mkdir(parents=True)
    (root / "project-b").mkdir()
    (tmp_path / "outside").mkdir()
    try:
        (root / "outside-link").symlink_to(tmp_path / "outside", target_is_directory=True)
    except OSError:
        pass
    monkeypatch.setenv("HERMES_WEBUI_WORKSPACE_BROWSE_ROOT", str(root))

    top = workspace.list_workspace_tree()
    assert top["root"] == str(root.resolve())
    assert top["path"] == str(root.resolve())
    assert [entry["name"] for entry in top["entries"]] == ["project-a", "project-b"]
    assert "outside-link" not in [entry["name"] for entry in top["entries"]]

    child = workspace.list_workspace_tree(root / "project-a")
    assert child["parent"] == str(root.resolve())
    assert [entry["name"] for entry in child["entries"]] == ["nested"]

    with pytest.raises(ValueError, match="outside the workspace browser root"):
        workspace.list_workspace_tree(tmp_path / "outside")
