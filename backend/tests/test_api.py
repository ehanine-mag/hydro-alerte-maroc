from fastapi.testclient import TestClient
from nowcast_api import app

client = TestClient(app)

def test_health_endpoint():
    response = client.get("/api/nowcast/pysteps/health")
    assert response.status_code == 200
    assert response.json()["engine"] == "pySTEPS STEPS"

def test_rejects_too_few_frames():
    response = client.post(
        "/api/nowcast/pysteps",
        json={
            "rain_rate_sequence": [[[0.0] * 16 for _ in range(16)] for _ in range(2)],
            "km_per_pixel": 1.0,
        },
    )
    assert response.status_code == 422
