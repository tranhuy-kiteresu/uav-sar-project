"""Explicit causal feature contract; identifiers and labels never enter fitting."""
from __future__ import annotations
import numpy as np

FEATURES = ("local_risk", "wind_m_s", "temperature_c", "battery_ratio",
            "drain_wh_s", "distance_base_m", "observation_age_s", "observation_missing")
LEVELS = ("Low", "Medium", "High", "Critical")


def risk_class(scores, thresholds) -> np.ndarray:
    """Map finite [0,1] risk to half-open configured classes."""
    bounds=np.asarray(thresholds,dtype=float)
    values=np.asarray(scores,dtype=float)
    if (bounds.shape!=(3,) or not np.isfinite(bounds).all() or
            not (0 < bounds[0] < bounds[1] < bounds[2] < 1) or
            not np.isfinite(values).all() or ((values<0)|(values>1)).any()):
        raise ValueError("Invalid risk scores or thresholds")
    return np.searchsorted(bounds,values,side="right")


def feature_matrix(frame, features=FEATURES) -> np.ndarray:
    """Select only the registered feature allowlist, rejecting nonfinite input."""
    values=frame.loc[:,list(features)].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Nonfinite observation feature")
    return values
