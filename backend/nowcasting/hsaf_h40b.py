"""H-SAF H40B (MTG FCI) near-real-time rain-rate ingestion.

Requires an H-SAF portal account. Credentials are read only from environment
variables; never commit them. The product is 10-minute, gridded NetCDF.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from ftplib import FTP, error_perm
from io import BytesIO
import gzip
import os
import re
from typing import Any

import numpy as np
from netCDF4 import Dataset
from pyproj import CRS, Geod, Transformer

FTP_HOST = "ftphsaf.meteoam.it"
FTP_DIR = "/products/h40B/h40_cur_mon_data"
FILE_RE = re.compile(r"^h40_(\d{8})_(\d{4})_fdk\.nc\.gz$")
# Broad Morocco bounding box; clipped to the satellite's valid disk by the data mask.
MOROCCO_BBOX = (-13.8, 20.0, -0.5, 36.5)


class HSAFUnavailable(RuntimeError):
    pass


def _timestamp_from_filename(name: str) -> datetime | None:
    match = FILE_RE.match(name)
    if not match:
        return None
    return datetime.strptime("".join(match.groups()), "%Y%m%d%H%M").replace(tzinfo=timezone.utc)


def _read_h40b(nc_bytes: bytes, bbox: tuple[float, float, float, float]) -> tuple[np.ndarray, dict[str, Any]]:
    with Dataset("h40b-memory", mode="r", memory=nc_bytes) as ds:
        for name in ("rr", "qind", "nx", "ny"):
            if name not in ds.variables:
                raise HSAFUnavailable(f"Variable NetCDF absente: {name}")
        proj4 = getattr(ds, "gdal_projection", None)
        if not proj4:
            raise HSAFUnavailable("Projection geostationnaire absente du produit H40B.")

        x = np.asarray(ds.variables["nx"][:], dtype=np.float64)
        y = np.asarray(ds.variables["ny"][:], dtype=np.float64)
        rr_var = ds.variables["rr"]
        q_var = ds.variables["qind"]
        rr = np.ma.asarray(rr_var[:])
        qind = np.ma.asarray(q_var[:])

        geos = CRS.from_proj4(proj4)
        to_geos = Transformer.from_crs("EPSG:4326", geos, always_xy=True)
        west, south, east, north = bbox
        corners = [to_geos.transform(lon, lat) for lon in (west, east) for lat in (south, north)]
        min_x = min(p[0] for p in corners)
        max_x = max(p[0] for p in corners)
        min_y = min(p[1] for p in corners)
        max_y = max(p[1] for p in corners)
        ix = np.where((x >= min_x) & (x <= max_x))[0]
        iy = np.where((y >= min_y) & (y <= max_y))[0]
        if len(ix) < 16 or len(iy) < 16:
            raise HSAFUnavailable("L'emprise du Maroc est hors du disque valide ou trop petite.")

        selection = np.ix_(iy, ix)
        rain_crop = np.ma.asarray(rr[selection])
        quality_crop = np.ma.asarray(qind[selection])
        raw = np.asarray(rain_crop.filled(np.nan), dtype=np.float32)
        valid = np.isfinite(raw) & (raw >= 0.0) & (raw <= 200.0)
        coverage = float(valid.mean())
        if coverage < 0.90:
            raise HSAFUnavailable(
                f"Couverture H40B insuffisante sur l'emprise demandée ({coverage:.1%})."
            )

        # rr is CF-scaled by netCDF4: scale_factor=0.1 and units=mm/h.
        rain_mm_h = np.where(valid, raw, 0.0).astype(np.float32)
        q = np.asarray(quality_crop.filled(np.nan), dtype=np.float32)
        q_valid = np.isfinite(q) & (q >= 0) & (q <= 100)
        quality_mean = float(q[q_valid].mean()) if q_valid.any() else None

        # Estimate local ground pixel size at the centre of the ROI.
        dx = float(np.median(np.abs(np.diff(x[ix]))))
        dy = float(np.median(np.abs(np.diff(y[iy]))))
        cx = float((x[ix].min() + x[ix].max()) / 2)
        cy = float((y[iy].min() + y[iy].max()) / 2)
        to_geo = Transformer.from_crs(geos, "EPSG:4326", always_xy=True)
        lon0, lat0 = to_geo.transform(cx, cy)
        lonx, latx = to_geo.transform(cx + dx, cy)
        lony, laty = to_geo.transform(cx, cy + dy)
        geod = Geod(ellps="WGS84")
        _, _, dist_x = geod.inv(lon0, lat0, lonx, latx)
        _, _, dist_y = geod.inv(lon0, lat0, lony, laty)
        km_per_pixel = float((dist_x + dist_y) / 2000.0)

        metadata = {
            "grid_shape": [int(len(iy)), int(len(ix))],
            "x_min_m": float(x[ix].min()),
            "x_max_m": float(x[ix].max()),
            "y_min_m": float(y[iy].min()),
            "y_max_m": float(y[iy].max()),
            "x_first_m": float(x[ix[0]]),
            "x_last_m": float(x[ix[-1]]),
            "y_first_m": float(y[iy[0]]),
            "y_last_m": float(y[iy[-1]]),
            "pixel_size_km_local": round(km_per_pixel, 3),
            "valid_pixel_fraction": round(coverage, 4),
            "mean_quality_index": round(quality_mean, 1) if quality_mean is not None else None,
            "projection": proj4,
            "bbox_wgs84": list(bbox),
            "units": "mm/h",
        }
        return rain_mm_h, metadata


def fetch_latest_h40b_frames(
    *,
    frame_count: int = 3,
    bbox: tuple[float, float, float, float] = MOROCCO_BBOX,
) -> tuple[list[np.ndarray], dict[str, Any]]:
    """Download the latest consecutive 10-minute H40B rain-rate fields."""
    if frame_count != 3:
        raise ValueError("Le moteur STEPS est configuré ici avec exactement 3 champs d'entrée.")
    username = os.getenv("HSAF_FTP_USER")
    password = os.getenv("HSAF_FTP_PASSWORD")
    if not username or not password:
        raise HSAFUnavailable(
            "Identifiants H-SAF manquants. Définir HSAF_FTP_USER et HSAF_FTP_PASSWORD "
            "après inscription gratuite au portail H-SAF."
        )

    ftp = FTP(FTP_HOST, timeout=45)
    try:
        ftp.login(username, password)
        ftp.cwd(FTP_DIR)
        names = ftp.nlst()
        available = sorted(
            (ts, name) for name in names
            if (ts := _timestamp_from_filename(name)) is not None
        )
        if len(available) < frame_count:
            raise HSAFUnavailable("Pas assez de fichiers H40B récents sur le serveur FTP.")
        # Search backwards for the latest strictly consecutive 10-minute triplet.
        selected = None
        for end in range(len(available) - 1, frame_count - 2, -1):
            group = available[end - frame_count + 1:end + 1]
            if all(group[i][0] - group[i - 1][0] == timedelta(minutes=10)
                   for i in range(1, len(group))):
                selected = group
                break
        if selected is None:
            raise HSAFUnavailable("Aucune séquence H40B de 3 champs espacés de 10 minutes.")
        now = datetime.now(timezone.utc)
        age = now - selected[-1][0]
        if age > timedelta(minutes=45):
            raise HSAFUnavailable(
                f"Dernier champ H40B trop ancien ({int(age.total_seconds() / 60)} min)."
            )

        frames: list[np.ndarray] = []
        frame_metadata = []
        common_metadata = None
        for timestamp, name in selected:
            compressed = BytesIO()
            ftp.retrbinary(f"RETR {name}", compressed.write)
            with gzip.GzipFile(fileobj=BytesIO(compressed.getvalue())) as stream:
                nc_bytes = stream.read()
            frame, metadata = _read_h40b(nc_bytes, bbox)
            if common_metadata is not None and metadata["grid_shape"] != common_metadata["grid_shape"]:
                raise HSAFUnavailable("La géométrie des champs H40B a changé entre deux acquisitions.")
            common_metadata = metadata
            frames.append(frame)
            frame_metadata.append({
                "filename": name,
                "timestamp_utc": timestamp.isoformat(),
                "valid_pixel_fraction": metadata["valid_pixel_fraction"],
                "mean_quality_index": metadata["mean_quality_index"],
            })
        return frames, {
            "provider": "EUMETSAT H-SAF H40B / P-IN-FCI",
            "product": "MTG FCI blended instantaneous precipitation rate",
            "cadence_minutes": 10,
            "frames": frame_metadata,
            "latest_age_minutes": round(age.total_seconds() / 60, 1),
            "copyright": "Copyright EUMETSAT",
            **(common_metadata or {}),
        }
    except error_perm as exc:
        raise HSAFUnavailable(
            "Accès FTP H-SAF refusé. Vérifier l'inscription, le compte et les droits H40B."
        ) from exc
    except OSError as exc:
        raise HSAFUnavailable(f"Connexion ou téléchargement H-SAF impossible: {exc}") from exc
    finally:
        try:
            ftp.quit()
        except Exception:
            pass
