"""API FastAPI pour le moteur pySTEPS et l'ingestion H-SAF H40B."""
from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from nowcasting.hsaf_h40b import HSAFUnavailable, fetch_latest_h40b_frames
from nowcasting.pysteps_engine import run_steps_nowcast
from nowcasting.visualization import render_forecast_png

logger = logging.getLogger(__name__)
REFRESH_INTERVAL_SECONDS = 600  # H40B acquisition cycle: 10 minutes


class NowcastRequest(BaseModel):
    rain_rate_sequence: list[list[list[float]]]
    timestep_minutes: int = Field(default=5)

    @field_validator("timestep_minutes")
    @classmethod
    def validate_timestep(cls, value: int) -> int:
        if value not in (5, 10, 15):
            raise ValueError("timestep_minutes doit être 5, 10 ou 15")
        return value

    lead_minutes: int = Field(default=60, ge=5, le=120)
    ensemble_members: int = Field(default=20, ge=5, le=30)
    km_per_pixel: float = Field(ge=0.1, le=20)
    exceedance_threshold_mm_h: float = Field(default=5.0, ge=0.1, le=300)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)


def compute_hsaf_nowcast(
    lead_minutes: int = 60,
    ensemble_members: int = 20,
    exceedance_threshold_mm_h: float = 5.0,
    seed: int = 42,
) -> dict[str, Any]:
    if lead_minutes < 10 or lead_minutes > 120 or lead_minutes % 10:
        raise ValueError("lead_minutes doit être un multiple de 10, entre 10 et 120.")
    if not 5 <= ensemble_members <= 30:
        raise ValueError("ensemble_members doit être compris entre 5 et 30.")
    frames, source = fetch_latest_h40b_frames(frame_count=3)
    result = run_steps_nowcast(
        [frame.tolist() for frame in frames],
        timestep_minutes=10,
        lead_minutes=lead_minutes,
        ensemble_members=ensemble_members,
        km_per_pixel=source["pixel_size_km_local"],
        exceedance_threshold_mm_h=exceedance_threshold_mm_h,
        seed=seed,
    )
    result["source"] = source
    result["operational_status"] = "experimental_satellite_precipitation_nowcast"
    result["warning"] = (
        "H40B est une estimation satellitaire de pluie, pas une observation radar. "
        "La qualité et la disponibilité doivent être contrôlées avant toute décision opérationnelle."
    )
    result["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    return result


async def _scheduled_hsaf_refresh() -> None:
    """Refresh the cached Morocco nowcast every 10 minutes when credentials exist."""
    while True:
        if os.getenv("HSAF_FTP_USER") and os.getenv("HSAF_FTP_PASSWORD"):
            try:
                result = await asyncio.to_thread(compute_hsaf_nowcast)
                app.state.latest_hsaf_nowcast = result
                app.state.last_hsaf_success_utc = result["generated_at_utc"]
                app.state.last_hsaf_error = None
                logger.info("H-SAF H40B nowcast refreshed successfully.")
            except Exception as exc:
                app.state.last_hsaf_error = str(exc)
                logger.exception("Scheduled H-SAF H40B refresh failed.")
        else:
            app.state.last_hsaf_error = "Identifiants H-SAF non configurés."
        await asyncio.sleep(REFRESH_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(application: FastAPI):
    application.state.latest_hsaf_nowcast = None
    application.state.last_hsaf_success_utc = None
    application.state.last_hsaf_error = "Initialisation du service."
    task = asyncio.create_task(_scheduled_hsaf_refresh())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="MAROC NOWCAST HYDRO — pySTEPS API",
    version="0.2.0",
    description="Nowcasting probabiliste des précipitations pour le Maroc.",
    lifespan=lifespan,
)

app.state.latest_hsaf_nowcast = None
app.state.last_hsaf_success_utc = None
app.state.last_hsaf_error = "Service en attente de démarrage."

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "NOWCAST_ALLOWED_ORIGINS",
        "http://localhost:5500,http://127.0.0.1:5500,https://ehanine-mag.github.io",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/api/nowcast/pysteps/health")
def health() -> dict[str, str]:
    return {"status": "ready", "engine": "pySTEPS STEPS"}


@app.post("/api/nowcast/pysteps")
def create_nowcast(payload: NowcastRequest):
    try:
        return run_steps_nowcast(
            payload.rain_rate_sequence,
            timestep_minutes=payload.timestep_minutes,
            lead_minutes=payload.lead_minutes,
            ensemble_members=payload.ensemble_members,
            km_per_pixel=payload.km_per_pixel,
            exceedance_threshold_mm_h=payload.exceedance_threshold_mm_h,
            seed=payload.seed,
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("pySTEPS calculation failed")
        raise HTTPException(
            status_code=500,
            detail="Échec du calcul pySTEPS. Vérifier les logs du serveur.",
        ) from exc


@app.get("/api/nowcast/hsaf/status")
def hsaf_status() -> dict[str, Any]:
    return {
        "scheduler": "10-minute refresh",
        "credentials_configured": bool(
            os.getenv("HSAF_FTP_USER") and os.getenv("HSAF_FTP_PASSWORD")
        ),
        "last_success_utc": app.state.last_hsaf_success_utc,
        "last_error": app.state.last_hsaf_error,
        "has_cached_forecast": app.state.latest_hsaf_nowcast is not None,
    }


@app.get("/api/nowcast/hsaf/latest")
def latest_hsaf_nowcast() -> dict[str, Any]:
    if app.state.latest_hsaf_nowcast is None:
        raise HTTPException(
            status_code=503,
            detail=app.state.last_hsaf_error or "Aucun nowcast H-SAF disponible.",
        )
    return app.state.latest_hsaf_nowcast


@app.post("/api/nowcast/hsaf/morocco")
def create_hsaf_morocco_nowcast(
    lead_minutes: int = 60,
    ensemble_members: int = 20,
    exceedance_threshold_mm_h: float = 5.0,
    seed: int = 42,
):
    try:
        result = compute_hsaf_nowcast(
            lead_minutes=lead_minutes,
            ensemble_members=ensemble_members,
            exceedance_threshold_mm_h=exceedance_threshold_mm_h,
            seed=seed,
        )
        app.state.latest_hsaf_nowcast = result
        app.state.last_hsaf_success_utc = result["generated_at_utc"]
        app.state.last_hsaf_error = None
        return result
    except HSAFUnavailable as exc:
        app.state.last_hsaf_error = str(exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        app.state.last_hsaf_error = "Échec du calcul H-SAF/pySTEPS."
        logger.exception("H-SAF/pySTEPS nowcast failed")
        raise HTTPException(
            status_code=500,
            detail="Échec du nowcast H-SAF/pySTEPS. Vérifier les logs du serveur.",
        ) from exc


@app.get("/api/nowcast/hsaf/latest.png")
def latest_hsaf_overlay(
    lead_minutes: int = 60,
    field: str = "probability",
):
    """Return a WGS84 georeferenced PNG overlay from the cached H-SAF nowcast."""
    cached = app.state.latest_hsaf_nowcast
    if cached is None:
        raise HTTPException(
            status_code=503,
            detail=app.state.last_hsaf_error or "Aucun nowcast H-SAF disponible.",
        )
    if field not in ("probability", "rain"):
        raise HTTPException(status_code=422, detail="field doit être 'probability' ou 'rain'.")
    step = next(
        (item for item in cached["steps"] if item["lead_minutes"] == lead_minutes),
        None,
    )
    if step is None:
        raise HTTPException(status_code=404, detail="Échéance absente du dernier nowcast.")
    key = "probability_exceedance_pct" if field == "probability" else "ensemble_mean_mm_h"
    try:
        png = render_forecast_png(
            step[key], cached["source"], field_type=field
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(
        content=png,
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )
