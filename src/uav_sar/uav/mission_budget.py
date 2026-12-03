"""Shared declared-wind costs and reserve checks; independent of environment/planners."""
from __future__ import annotations

import math
from dataclasses import dataclass
from .energy_model import EnergyModel


@dataclass(frozen=True)
class WindBudget:
    """Constant directional wind, or headwind envelope on every future edge."""
    wind_speed: float = 0.0
    wind_dir_deg: float | None = 0.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.wind_speed) or self.wind_speed < 0:
            raise ValueError("Wind budget must be finite and nonnegative")
        if self.wind_dir_deg is not None and not math.isfinite(self.wind_dir_deg):
            raise ValueError("Wind direction must be finite")

    @classmethod
    def from_weather(cls, weather: dict) -> "WindBudget":
        """Use the declared envelope, without reading future danger-zone events."""
        profile=weather.get("wind_speed_profile","constant")
        if profile not in {"constant","ramp","sine"}:
            raise ValueError("Unsupported wind profile")
        wind=float(weather.get("wind_speed",0))
        if profile=="constant":
            return cls(wind,float(weather.get("wind_dir_deg",0)))
        return cls(max(wind,float(weather.get("wind_max",20))),None)

    @classmethod
    def from_dict(cls, data: dict) -> "WindBudget":
        """Restore the effective policy stored in experiment config."""
        return cls(data["wind_speed"],data["wind_dir_deg"])

    def as_dict(self) -> dict:
        """Serialize the same policy for controller, fitness and provenance."""
        return {"wind_speed":self.wind_speed,"wind_dir_deg":self.wind_dir_deg,
                "estimate_kind":"worst_case_wind_rollout" if self.wind_dir_deg is None else "constant_wind_snapshot"}

    def action_cost(self, model: EnergyModel, dx: int, dy: int) -> tuple[float,float,float]:
        """Return meters, seconds and Wh including the scan after one flown edge."""
        direction=math.degrees(math.atan2(dy,dx)) if self.wind_dir_deg is None else self.wind_dir_deg
        distance,seconds,energy=model.move_cost(dx,dy,self.wind_speed,direction)
        scan_s,scan_wh=model.scan_cost()
        return distance,seconds+scan_s,energy+scan_wh

    def path_cost(self, model: EnergyModel, path: list) -> tuple[float,float,float]:
        """Price a concrete route with exactly the same wind policy as actions."""
        return model.path_cost(path,self.wind_speed,self.wind_dir_deg or 0,
                               worst_case=self.wind_dir_deg is None)


def budget_reason(next_cost: tuple, home_cost: tuple, remaining_wh: float,
                  reserve_wh: float, time_s: float, deadline_s: float | None = None) -> str | None:
    """One shared acceptance predicate for simulated and executed mission steps."""
    if next_cost[2]+home_cost[2]+reserve_wh > remaining_wh:
        return "return_reserve_triggered"
    if deadline_s is not None and time_s+next_cost[1]+home_cost[1] > deadline_s:
        return "return_time_budget_triggered"
    return None


def preflight_reason(cfg: dict, budget: WindBudget) -> str | None:
    """Reject a declared envelope outside the explicitly assumed flight limits."""
    limits=cfg.get("flight_limits")
    if limits is None:
        return None
    maximum=limits["max_wind_m_s"]
    if (not math.isfinite(maximum) or maximum < 0 or maximum >= cfg["uav"]["speed"]):
        raise ValueError("Reference max_wind must be nonnegative and below cruise speed")
    return "preflight_wind_envelope_exceeded" if budget.wind_speed > maximum else None


def runtime_wind_reason(cfg: dict, budget: WindBudget, wind_speed: float) -> str | None:
    """Do not fly an action outside either the declared or operational envelope."""
    if cfg.get("flight_limits") is None:
        return None
    if wind_speed > cfg["flight_limits"]["max_wind_m_s"] or wind_speed > budget.wind_speed+1e-9:
        return "flight_wind_envelope_breached"
    return None
