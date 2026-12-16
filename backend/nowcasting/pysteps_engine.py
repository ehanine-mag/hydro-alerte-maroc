"""Moteur STEPS pySTEPS pour extrapolation probabiliste des pluies radar."""
from __future__ import annotations
from typing import Any
import numpy as np
from pysteps import motion, nowcasts
from pysteps.utils import transformation

def run_steps_nowcast(
    rain_rate_sequence: list[list[list[float]]],
    *,
    timestep_minutes: int = 5,
    lead_minutes: int = 60,
    ensemble_members: int = 20,
    km_per_pixel: float,
    exceedance_threshold_mm_h: float = 5.0,
    seed: int = 42,
) -> dict[str, Any]:
    """Entrée: au moins 3 grilles successives de pluie en mm/h."""
    if timestep_minutes not in (5, 10, 15):
        raise ValueError("Le pas temporel doit être de 5, 10 ou 15 minutes.")
    if lead_minutes < timestep_minutes or lead_minutes > 120 or lead_minutes % timestep_minutes:
        raise ValueError("L'échéance doit être un multiple du pas, entre 5 et 120 minutes.")
    if not 5 <= ensemble_members <= 30:
        raise ValueError("Le nombre de membres doit être compris entre 5 et 30.")
    if not 0.1 <= km_per_pixel <= 20:
        raise ValueError("km_per_pixel doit être compris entre 0.1 et 20.")

    rain = np.asarray(rain_rate_sequence, dtype=np.float32)
    if rain.ndim != 3 or rain.shape[0] < 3:
        raise ValueError("Fournir au moins 3 champs 2D successifs.")
    if rain.shape[0] > 12:
        raise ValueError("Maximum de 12 champs radar par calcul.")
    if rain.shape[1] < 16 or rain.shape[2] < 16:
        raise ValueError("Chaque champ doit mesurer au moins 16 x 16 pixels.")
    if rain.shape[1] > 1000 or rain.shape[2] > 1000:
        raise ValueError("Grille trop grande (maximum 1000 x 1000 pixels).")
    if not np.isfinite(rain).any() or np.nanmin(rain) < 0:
        raise ValueError("Valeurs radar invalides ou taux de pluie négatifs.")

    rain = np.nan_to_num(rain, nan=0.0, posinf=0.0, neginf=0.0)
    rain_db, _ = transformation.dB_transform(rain, threshold=0.1, zerovalue=-15.0)
    rain_db = np.asarray(rain_db, dtype=np.float32)
    rain_db[~np.isfinite(rain_db)] = -15.0

    # Flux optique Lucas–Kanade puis ensemble stochastique STEPS.
    velocity = motion.get_method("LK")(rain_db[-3:, :, :])
    n_leadtimes = lead_minutes // timestep_minutes
    forecast_db = nowcasts.get_method("steps")(
        rain_db[-3:, :, :], velocity, n_leadtimes, ensemble_members,
        n_cascade_levels=6, precip_thr=-10.0,
        kmperpixel=float(km_per_pixel), timestep=int(timestep_minutes),
        decomp_method="fft", bandpass_filter_method="gaussian",
        noise_method="nonparametric", vel_pert_method="bps",
        mask_method="incremental", seed=int(seed),
    )
    forecast = transformation.dB_transform(
        forecast_db, threshold=-10.0, inverse=True
    )[0]
    forecast = np.maximum(np.nan_to_num(forecast, nan=0.0, posinf=0.0, neginf=0.0), 0.0)

    steps = []
    for i in range(n_leadtimes):
        members = forecast[:, i, :, :]
        steps.append({
            "lead_minutes": (i + 1) * timestep_minutes,
            "ensemble_mean_mm_h": members.mean(axis=0).round(3).tolist(),
            "probability_exceedance_pct": (
                (members >= exceedance_threshold_mm_h).mean(axis=0) * 100.0
            ).round(1).tolist(),
        })
    return {
        "engine": "pySTEPS / STEPS",
        "method": "Lucas–Kanade optical flow + stochastic STEPS ensemble",
        "units": "mm/h",
        "input_frames": int(rain.shape[0]),
        "grid_shape": [int(rain.shape[1]), int(rain.shape[2])],
        "timestep_minutes": timestep_minutes,
        "ensemble_members": ensemble_members,
        "exceedance_threshold_mm_h": exceedance_threshold_mm_h,
        "steps": steps,
        "quality_note": (
            "Extrapolation des précipitations observées uniquement. La qualité "
            "dépend de la calibration, de la fréquence et de la couverture radar."
        ),
    }
