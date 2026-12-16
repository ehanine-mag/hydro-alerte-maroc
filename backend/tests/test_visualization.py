from io import BytesIO

import numpy as np
from PIL import Image
from pyproj import CRS, Transformer

from nowcasting.visualization import render_forecast_png


def test_forecast_png_is_georeferenced_wgs84_image():
    projection = "+proj=geos +a=6378169 +b=6356584 +lon_0=0 +h=35785831 +sweep=y"
    west, south, east, north = -13.8, 20.0, -0.5, 36.5
    transformer = Transformer.from_crs("EPSG:4326", CRS.from_proj4(projection), always_xy=True)
    corners = [transformer.transform(lon, lat) for lon in (west, east) for lat in (south, north)]
    source = {
        "grid_shape": [64, 64],
        "bbox_wgs84": [west, south, east, north],
        "projection": projection,
        "x_first_m": min(p[0] for p in corners),
        "x_last_m": max(p[0] for p in corners),
        "y_first_m": min(p[1] for p in corners),
        "y_last_m": max(p[1] for p in corners),
    }
    field = np.full((64, 64), 12.0, dtype=float).tolist()
    content = render_forecast_png(field, source, field_type="rain")
    assert content.startswith(b"\x89PNG\r\n\x1a\n")
    image = Image.open(BytesIO(content))
    assert image.format == "PNG"
    assert image.width > 64
    assert image.height == 800


def test_cached_forecast_overlay_api_returns_png():
    from fastapi.testclient import TestClient
    from nowcast_api import app

    projection = "+proj=geos +a=6378169 +b=6356584 +lon_0=0 +h=35785831 +sweep=y"
    west, south, east, north = -13.8, 20.0, -0.5, 36.5
    transformer = Transformer.from_crs("EPSG:4326", CRS.from_proj4(projection), always_xy=True)
    corners = [transformer.transform(lon, lat) for lon in (west, east) for lat in (south, north)]
    source = {
        "grid_shape": [64, 64],
        "bbox_wgs84": [west, south, east, north],
        "projection": projection,
        "x_first_m": min(p[0] for p in corners),
        "x_last_m": max(p[0] for p in corners),
        "y_first_m": min(p[1] for p in corners),
        "y_last_m": max(p[1] for p in corners),
    }
    grid = np.full((64, 64), 12.0, dtype=float).tolist()
    app.state.latest_hsaf_nowcast = {
        "source": source,
        "steps": [{
            "lead_minutes": 10,
            "ensemble_mean_mm_h": grid,
            "probability_exceedance_pct": grid,
        }],
    }
    response = TestClient(app).get(
        "/api/nowcast/hsaf/latest.png?lead_minutes=10&field=rain"
    )
    app.state.latest_hsaf_nowcast = None
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/png")
    assert response.content.startswith(b"\x89PNG\r\n\x1a\n")
