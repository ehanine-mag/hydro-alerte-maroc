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


def test_valid_small_synthetic_nowcast_runs():
    import numpy as np

    y, x = np.mgrid[0:64, 0:64]
    frames = []
    for shift in (0, 1, 2):
        rain = 0.2 + 18.0 * np.exp(-(((x - (25 + shift)) ** 2) + ((y - 30) ** 2)) / 90.0)
        frames.append(rain.astype(float).tolist())

    response = client.post(
        "/api/nowcast/pysteps",
        json={
            "rain_rate_sequence": frames,
            "timestep_minutes": 5,
            "lead_minutes": 5,
            "ensemble_members": 5,
            "km_per_pixel": 1.0,
            "exceedance_threshold_mm_h": 5.0,
            "seed": 7,
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["engine"] == "pySTEPS / STEPS"
    assert len(payload["steps"]) == 1
    assert len(payload["steps"][0]["ensemble_mean_mm_h"]) == 64
    assert len(payload["steps"][0]["probability_exceedance_pct"]) == 64
