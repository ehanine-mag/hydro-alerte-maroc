from fastapi.testclient import TestClient
from nowcast_api import app

client = TestClient(app)

def test_hsaf_endpoint_reports_missing_credentials(monkeypatch):
    monkeypatch.delenv("HSAF_FTP_USER", raising=False)
    monkeypatch.delenv("HSAF_FTP_PASSWORD", raising=False)
    response = client.post("/api/nowcast/hsaf/morocco")
    assert response.status_code == 503
    assert "Identifiants H-SAF manquants" in response.json()["detail"]


def test_hsaf_status_endpoint_is_available():
    response = client.get("/api/nowcast/hsaf/status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["scheduler"] == "10-minute refresh"
    assert "has_cached_forecast" in payload


def test_latest_overlay_requires_cached_forecast():
    from nowcast_api import app

    app.state.latest_hsaf_nowcast = None
    response = client.get("/api/nowcast/hsaf/latest.png")
    assert response.status_code == 503
