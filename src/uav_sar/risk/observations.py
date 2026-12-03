"""Shared causal virtual observations for rule and ML; never read future schedules."""
from __future__ import annotations
import hashlib
import math
import numpy as np
from uav_sar.uav.sensors import ObservationDevice
from uav_sar.risk.features import FEATURES, risk_class

FEATURES_V2 = (*FEATURES, "route_risk_max", "route_risk_mean", "known_route_m",
               "route_missing", "risk_trend_per_s")


def rule_probabilities(frame, thresholds, max_age_s):
    """Same packet rule baseline, with conservative missing/stale fallback."""
    score=np.maximum(frame.local_risk.to_numpy(),frame.route_risk_max.to_numpy())
    classes=risk_class(score,thresholds)
    stale=(frame.observation_missing.to_numpy()>0)|(frame.observation_age_s.to_numpy()>max_age_s)
    classes[stale]=3
    return np.eye(4)[classes]


def predict_shared(estimator,frame,max_age_s):
    """Do not invoke ML on missing/stale rows; use the shared conservative fallback."""
    from uav_sar.risk.features import feature_matrix
    fresh=(frame.observation_missing.to_numpy()==0)&(frame.observation_age_s.to_numpy()<=max_age_s)
    p=np.tile(np.eye(4)[3],(len(frame),1))
    if fresh.any():
        raw=estimator.predict_proba(feature_matrix(frame.loc[fresh],FEATURES_V2))
        expanded=np.zeros((fresh.sum(),4));expanded[:,np.asarray(estimator.classes_,dtype=int)]=raw
        p[fresh]=expanded
    return p


class RouteObservation:
    """Delayed packet plus a declared virtual broadcast risk map; not a physical sensor."""

    def __init__(self,cfg: dict,seed: int,environment: dict):
        self.cfg=cfg;self.environment=environment
        self.device=ObservationDevice(cfg["sensor"],seed)
        self.rng=np.random.default_rng(np.random.SeedSequence([cfg["map_noise_seed"],seed]))
        for key in ("map_noise_std","max_age_s","warmup_s"):
            if not math.isfinite(cfg[key]) or cfg[key]<0:raise ValueError("Invalid observation setting: "+key)
        if not isinstance(cfg["lookahead_cells"],int) or cfg["lookahead_cells"]<1:
            raise ValueError("lookahead_cells must be positive")
        self.maps={};self.last_capture=-1.;self.packet=None;self.last_observed=None;self.trend=0.

    def capture(self,row: dict,risk_map: np.ndarray) -> None:
        """Capture at the current physical boundary, never from scheduled future risk."""
        now=float(row["time_s"])
        if now==self.last_capture:return
        if now<self.last_capture:raise ValueError("Observation clock moved backwards")
        self.last_capture=now
        noisy=np.clip(np.asarray(risk_map,dtype=float)+self.rng.normal(
            0,self.cfg["map_noise_std"],np.shape(risk_map)),0,1)
        self.maps[now]=noisy
        self.packet=self.device.observe(row,self.environment)
        if not self.packet["observation_missing"]:
            packet_time=now-self.packet["observation_age_s"]
            # Use the device timestamp itself, avoiding subtraction round-off as a dict key.
            packet_time=self.device.last["sample_time"]
            if self.last_observed is not None and packet_time>self.last_observed[0]:
                self.trend=(self.packet["local_risk"]-self.last_observed[1])/(packet_time-self.last_observed[0])
            self.last_observed=(packet_time,self.packet["local_risk"])
            # Retain the current delivered map and pending maps only.
            self.maps={t:m for t,m in self.maps.items() if t>=packet_time}

    def current_map(self) -> np.ndarray:
        """Return only the map associated with the latest available measured packet."""
        if self.packet is None or self.packet["observation_missing"]:
            return np.zeros((len(self.environment["grid"]),len(self.environment["grid"][0])))
        return self.maps[self.device.last["sample_time"]]

    def query(self,route: list,phase: str,telemetry_step: int) -> dict:
        """Describe a plan already known now; query never samples another packet."""
        if self.packet is None:raise ValueError("Capture a physical packet first")
        route=[tuple(c) for c in route[:self.cfg["lookahead_cells"]+1]]
        risk=self.current_map();values=[float(risk[y,x]) for x,y in route[1:]]
        length=sum(math.hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(route,route[1:]))*self.environment["cell_size_m"]
        features={**self.packet,"route_risk_max":max(values,default=0.),
                  "route_risk_mean":float(np.mean(values)) if values else 0.,
                  "known_route_m":length,"route_missing":float(len(route)<2),
                  "risk_trend_per_s":self.trend}
        fresh=not features["observation_missing"] and features["observation_age_s"]<=self.cfg["max_age_s"]
        return {"time_s":self.last_capture,"packet_time_s":None if self.device.last is None else self.device.last["sample_time"],
                "phase":phase,"telemetry_step":telemetry_step,"planned_route":route,
                "observed_map_sha256":hashlib.sha256(risk.tobytes()).hexdigest(),
                "fresh":bool(fresh),"features":features}
