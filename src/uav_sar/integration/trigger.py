"""Rule triggers use only currently observed risk; never future event schedules."""
from __future__ import annotations

import math


class RuleTrigger:
    """High path risk requests repair; Critical at the UAV requests return immediately."""
    def __init__(self, cfg: dict) -> None:
        self.threshold=cfg["risk_threshold"]
        self.critical=cfg["critical_threshold"]
        self.cooldown=cfg["cooldown_s"]
        self.maximum=cfg["max_replans"]
        values=(self.threshold,self.critical,self.cooldown)
        if (not all(math.isfinite(v) for v in values) or not 0<=self.threshold<self.critical<=1
                or self.cooldown<0 or not isinstance(self.maximum,int) or self.maximum<1):
            raise ValueError("Invalid rule-trigger thresholds/cooldown/limit")
        self.last=-math.inf
        self.count=0

    def decision(self, now: float, current_risk: float, path_risk: float) -> str | None:
        """Evaluate the current snapshot, with Critical bypassing cooldown."""
        if current_risk>=self.critical:
            return "critical_risk_return"
        if path_risk>=self.threshold and now-self.last>=self.cooldown:
            return "replan_limit_return" if self.count>=self.maximum else "risk_on_remaining_path"
        return None

    def mark_replan(self, now: float) -> None:
        """Start the cooldown after a repair, including its simulated wait."""
        self.last=now
        self.count+=1
