"""Georeference pySTEPS forecast grids as transparent WGS84 PNG overlays."""
from __future__ import annotations

from io import BytesIO
from typing import Any

import numpy as np
from PIL import Image
from pyproj import CRS, Transformer


def render_forecast_png(
    field: list[list[float]],
    source: dict[str, Any],
    *,
    field_type: str = "probability",
    height: int = 800,
) -> bytes:
    """Reproject a cropped regular geostationary grid to a regular WGS84 PNG."""
    if field_type not in ("probability", "rain"):
        raise ValueError("field_type doit être 'probability' ou 'rain'.")
    data = np.asarray(field, dtype=np.float32)
    if data.ndim != 2 or min(data.shape) < 2:
        raise ValueError("La prévision doit être une grille 2D.")
    if list(data.shape) != source.get("grid_shape"):
        raise ValueError("La taille de la grille ne correspond pas aux métadonnées source.")

    west, south, east, north = source["bbox_wgs84"]
    if not west < east or not south < north:
        raise ValueError("Emprise géographique invalide.")
    width = max(64, int(round(height * (east - west) / (north - south))))

    lon_axis = np.linspace(west, east, width, dtype=np.float64)
    lat_axis = np.linspace(north, south, height, dtype=np.float64)
    lon_grid, lat_grid = np.meshgrid(lon_axis, lat_axis)

    geos = CRS.from_proj4(source["projection"])
    transformer = Transformer.from_crs("EPSG:4326", geos, always_xy=True)
    x_grid, y_grid = transformer.transform(lon_grid, lat_grid)

    rows, cols = data.shape
    x_first, x_last = float(source["x_first_m"]), float(source["x_last_m"])
    y_first, y_last = float(source["y_first_m"]), float(source["y_last_m"])
    if x_first == x_last or y_first == y_last:
        raise ValueError("Coordonnées projetées insuffisantes pour géoréférencer la grille.")

    col_index = np.rint((x_grid - x_first) / (x_last - x_first) * (cols - 1)).astype(np.int32)
    row_index = np.rint((y_grid - y_first) / (y_last - y_first) * (rows - 1)).astype(np.int32)
    valid = (
        np.isfinite(x_grid) & np.isfinite(y_grid)
        & (col_index >= 0) & (col_index < cols)
        & (row_index >= 0) & (row_index < rows)
    )
    sampled = np.zeros((height, width), dtype=np.float32)
    sampled[valid] = data[row_index[valid], col_index[valid]]
    sampled = np.nan_to_num(sampled, nan=0.0, posinf=0.0, neginf=0.0)

    if field_type == "probability":
        value = np.clip(sampled / 100.0, 0.0, 1.0)
        red = np.interp(value, [0.0, 0.25, 0.5, 0.75, 1.0], [20, 30, 220, 255, 180])
        green = np.interp(value, [0.0, 0.25, 0.5, 0.75, 1.0], [45, 160, 210, 100, 20])
        blue = np.interp(value, [0.0, 0.25, 0.5, 0.75, 1.0], [150, 240, 40, 20, 20])
        alpha = np.where(valid & (sampled >= 1.0), 190, 0)
    else:
        value = np.clip(sampled / 30.0, 0.0, 1.0)
        red = np.interp(value, [0.0, 0.15, 0.35, 0.6, 0.8, 1.0], [30, 20, 0, 40, 230, 255])
        green = np.interp(value, [0.0, 0.15, 0.35, 0.6, 0.8, 1.0], [80, 150, 210, 220, 80, 20])
        blue = np.interp(value, [0.0, 0.15, 0.35, 0.6, 0.8, 1.0], [170, 240, 240, 30, 10, 10])
        alpha = np.where(valid & (sampled >= 0.2), 190, 0)

    rgba = np.dstack((red, green, blue, alpha)).astype(np.uint8)
    image = Image.fromarray(rgba, mode="RGBA")
    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()
