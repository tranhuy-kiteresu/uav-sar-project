"""Lightweight A* segment repair from current state; no GA restart or future events."""
from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from ..environment.grid_map import GridMap

from .astar import astar


def repair_segment(grid_map: "GridMap", position: tuple[int,int], waypoints: list[tuple[int,int]], scanned: np.ndarray,
                   risk_map: np.ndarray, cfg: dict) -> tuple[list, tuple | None]:
    """Keep waypoint order, skipping covered or currently High-risk goals."""
    rule=cfg["rule_replan"]
    if not np.isfinite(rule["risk_weight"]) or rule["risk_weight"]<0:
        raise ValueError("Rule risk_weight must be finite and nonnegative")
    for goal in waypoints:
        x,y=goal
        if scanned[y,x] or risk_map[y,x]>=rule["risk_threshold"]:
            continue
        route=astar(grid_map,position,goal,risk_map=risk_map,risk_weight=rule["risk_weight"],
                    diagonal=cfg["uav"]["allow_diagonal"],
                    corner_cutting=cfg["uav"]["allow_corner_cutting"])
        if route:
            return route,goal
    return [],None
