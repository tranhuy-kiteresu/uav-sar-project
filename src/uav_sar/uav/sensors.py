"""Causal action-boundary internal faults and software observation packets."""
from __future__ import annotations

import math
from copy import deepcopy


class InternalFaults:
    """Apply declared faults at observed boundaries without exposing future events."""

    def __init__(self, schedule: dict | None = None) -> None:
        self.schedule = {} if schedule is None else deepcopy(schedule)
        self.events: list[dict] = []
        self.applied: set[str] = set()
        allowed = {"battery": {"trigger_time_s", "drain_factor"},
                   "motor": {"trigger_time_s", "motor_ok"},
                   "gps": {"trigger_time_s", "gps_quality_start", "gps_quality_end",
                           "degradation_duration_s"}}
        if not isinstance(self.schedule, dict) or set(self.schedule) - set(allowed):
            raise ValueError("Unsupported internal fault schedule")
        for kind, spec in self.schedule.items():
            if not isinstance(spec, dict) or set(spec) != allowed[kind]:
                raise ValueError("Invalid internal fault fields: " + kind)
            numbers = [v for k, v in spec.items() if k != "motor_ok"]
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
                   not math.isfinite(v) or v < 0 for v in numbers):
                raise ValueError("Fault settings must be finite nonnegative numbers")
            if kind == "battery" and spec["drain_factor"] < 1:
                raise ValueError("Battery drain_factor must be >= 1")
            if kind == "motor" and spec["motor_ok"] is not False:
                raise ValueError("Motor fault must set motor_ok to false")
            if kind == "gps" and not 0 <= spec["gps_quality_end"] <= spec["gps_quality_start"] <= 1:
                raise ValueError("GPS quality must decrease within [0, 1]")

    def update(self, state) -> None:
        """Update observed state; repeated calls at the same time are idempotent."""
        for kind, spec in self.schedule.items():
            start = spec["trigger_time_s"]
            if state.time_s < start:
                continue
            if kind == "battery":
                state.battery_drain_factor = spec["drain_factor"]
            elif kind == "motor":
                state.motor_ok = False
            else:
                duration = spec["degradation_duration_s"]
                fraction = min(1., (state.time_s - start) / duration) if duration else 1.
                state.gps_quality = spec["gps_quality_start"] + fraction * (
                    spec["gps_quality_end"] - spec["gps_quality_start"])
            if kind not in self.applied:
                self.applied.add(kind)
                self.events.append({"fault": kind, "scheduled_at_s": start,
                                    "observed_at_s": state.time_s,
                                    "observation_delay_s": state.time_s-start})


class ObservationDevice:
    """Causal software packet simulator, not an autopilot or flight-dynamics simulator."""

    def __init__(self, cfg: dict, mission_seed: int):
        import numpy as np
        self.cfg=cfg
        for key,value in cfg.items():
            if key=="seed":continue
            if not np.isfinite(value) or value<0:raise ValueError("Invalid device setting: "+key)
        if cfg["dropout_probability"]>1:raise ValueError("dropout_probability outside [0,1]")
        self.rng=np.random.default_rng(np.random.SeedSequence([cfg["seed"],mission_seed]))
        self.history=[];self.delivered=-1;self.last=None;self.previous=None;self.last_time=-1.

    def observe(self,row: dict, environment: dict) -> dict:
        """Release only measured packets whose timestamp plus delay is at most now."""
        import math
        import numpy as np
        now=float(row["time_s"])
        if not math.isfinite(now) or now<=self.last_time:raise ValueError("Packet times must strictly increase")
        self.last_time=now
        c=self.cfg;bx,by=environment["base_station"]
        packet={"local_risk":float(np.clip(float(row["environment_risk_at_uav"])+self.rng.normal(0,c["risk_noise_std"]),0,1)),
                "wind_m_s":max(0.,float(row["wind_speed_m_s"])+self.rng.normal(0,c["wind_noise_std"])),
                "temperature_c":float(row["temperature_c"])+self.rng.normal(0,c["temperature_noise_std"]),
                "battery_ratio":float(np.clip(float(row["battery_ratio"])+self.rng.normal(0,c["battery_noise_std"]),0,1)),
                "distance_base_m":math.hypot(float(row["x"])-bx,float(row["y"])-by)*float(environment["cell_size_m"]),
                "sample_time":now,"energy":float(row["energy_used_wh"])}
        self.history.append(packet)
        available=len(self.history)-1
        while available>=0 and self.history[available]["sample_time"]+c["latency_s"]>now:available-=1
        for index in range(self.delivered+1,available+1):
            self.delivered=index
            if self.rng.random()<c["dropout_probability"]:continue
            self.previous=self.last;self.last=self.history[index]
        if self.last is None:
            return {"local_risk":0.,"wind_m_s":0.,"temperature_c":0.,"battery_ratio":0.,
                    "distance_base_m":0.,"drain_wh_s":0.,"observation_age_s":now,"observation_missing":1.}
        value={k:self.last[k] for k in ("local_risk","wind_m_s","temperature_c","battery_ratio","distance_base_m")}
        drain=0. if self.previous is None else (self.last["energy"]-self.previous["energy"])/(self.last["sample_time"]-self.previous["sample_time"])
        return {**value,"drain_wh_s":drain,"observation_age_s":now-self.last["sample_time"],"observation_missing":0.}
