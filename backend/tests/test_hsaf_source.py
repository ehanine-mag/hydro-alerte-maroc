from fastapi.testclient import TestClient
from nowcast_api import app

client = TestClient(app)

def test_hsaf_endpoint_reports_missing_credentials(monkeypatch):
    monkeypatch.delenv("HSAF_FTP_USER", raising=False)
    monkeypatch.delenv("HSAF_FTP_PASSWORD", raising=False)
    response = client.post("/api/nowcast/hsaf/morocco")
    assert response.status_code == 503
    assert "Identifiants H-SAF manquants" in response.json()["detail"]
