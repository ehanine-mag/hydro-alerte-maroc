"""API FastAPI minimale exposant le moteur pySTEPS."""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import os
from pydantic import BaseModel, Field, field_validator
from nowcasting.pysteps_engine import run_steps_nowcast

app = FastAPI(
    title="MAROC NOWCAST HYDRO — pySTEPS API",
    version="0.1.0",
    description="Nowcasting probabiliste des précipitations radar sur le Maroc.",
)

allowed_origins = [origin.strip() for origin in os.getenv("NOWCAST_ALLOWED_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500").split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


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
    seed: int = Field(default=42, ge=0, le=2147483647)

@app.get("/api/nowcast/pysteps/health")
def health():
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
        raise HTTPException(
            status_code=500,
            detail="Échec du calcul pySTEPS. Vérifier les logs du serveur.",
        ) from exc
