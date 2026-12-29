def test_workspace_and_assets_are_served_without_authentication(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Your documents," in response.text
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store"
    for path, content_type in [
        ("/assets/app.js", ("text/javascript", "application/javascript")),
        ("/assets/styles.css", ("text/css",)),
        ("/assets/favicon.svg", ("image/svg+xml",)),
    ]:
        asset = client.get(path)
        assert asset.status_code == 200
        assert asset.headers["content-type"].startswith(content_type)


def test_ui_config_reports_setup_without_exposing_secrets(client, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "private-test-provider-key")
    response = client.get("/ui/config")
    assert response.status_code == 200
    assert response.json()["local_auth"] is True
    assert response.json()["agent_configured"] is True
    assert "private-test-provider-key" not in response.text
    assert set(response.json()) == {"local_auth", "agent_configured", "model", "max_upload_bytes"}
    assert response.headers["cache-control"] == "no-store"


def test_ui_config_does_not_enable_local_accounts_in_jwt_mode(client, monkeypatch):
    from doc_platform.config import settings

    monkeypatch.setattr(settings(), "auth_mode", "jwt")
    assert client.get("/ui/config").json()["local_auth"] is False
    assert client.post("/v1/search", json={"query": "contract"}).status_code == 401


def test_ui_config_reports_missing_model_credentials(client, monkeypatch):
    for name in ("GOOGLE_API_KEY", "GEMINI_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI"):
        monkeypatch.delenv(name, raising=False)
    assert client.get("/ui/config").json()["agent_configured"] is False
