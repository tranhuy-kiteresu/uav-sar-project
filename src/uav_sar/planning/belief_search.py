"""Opt-in S01 residual-victim belief; receives no hidden victim coordinates."""
from __future__ import annotations
import math
import numpy as np
from .astar import dijkstra_from, reconstruct_path
from ..uav.mission_budget import budget_reason


class BeliefSearch:
    """Independent-cell approximation; zone priors are public, detections are observed."""

    def __init__(self, grid, priority: np.ndarray, cfg: dict) -> None:
        self.grid, self.cfg = grid, cfg
        self.probability = np.zeros(priority.shape, dtype=float)
        possible = grid.free_mask.copy()
        possible[grid.base_station[1], grid.base_station[0]] = False
        prior = cfg["victims"]["prior_by_zone"]
        available = {z: possible & (priority == z) for z in (1, 2, 3)}
        normal = sum(prior[f"P{z}"] for z, mask in available.items() if mask.any())
        if normal <= 0:
            raise ValueError("No positive victim prior on available cells")
        for z, mask in available.items():
            if mask.any():
                self.probability[mask] = min(1.0, cfg["victims"]["count"] * prior[f"P{z}"] / normal / mask.sum())
        self.last_scan = -1
        self.home_costs: dict = {}
        r = cfg["uav"]["scan_radius"]
        self.offsets = [(dx, dy) for dy in range(-r, r + 1) for dx in range(-r, r + 1) if dx*dx+dy*dy <= r*r]

    def observe(self, packet: dict) -> None:
        """Apply negative evidence and remove only actually detected target cells."""
        if packet["scan_index"] <= self.last_scan:
            return
        p = float(packet["detection_probability"])
        if not math.isfinite(p) or not 0 <= p <= 1:
            raise ValueError("Invalid observation detection probability")
        detected = {(d["x"], d["y"]) for d in packet["detections"]}
        for x, y in packet["footprint"]:
            b = self.probability[y, x]
            denominator = 1 - b*p
            self.probability[y, x] = 0.0 if (x, y) in detected or denominator <= 0 else b*(1-p)/denominator
        self.last_scan = packet["scan_index"]

    def choose(self, position: tuple, model, budget, remaining_wh: float,
               time_s: float, home_parent: dict) -> tuple[list, dict]:
        """Rank budget-feasible sensing centers; all pricing includes scan and return."""
        u = self.cfg["uav"]
        distances, parents = dijkstra_from(self.grid, position, diagonal=u["allow_diagonal"],
                                           corner_cutting=u["allow_corner_cutting"])
        scan_s, scan_wh = model.scan_cost()
        costs = {position: (0., scan_s, scan_wh)}
        best = None
        pd = u["detection_prob"]
        minimum = self.cfg["search_study"]["minimum_expected_gain"]
        reserve = self.cfg["battery"]["reserve_ratio"] * self.cfg["battery"]["capacity_wh"]
        deadline = self.cfg["experiments"]["time_budget_s"]
        for cell in sorted(distances, key=lambda c: (distances[c], c)):
            if cell != position:
                parent = parents[cell]
                previous = (0., 0., 0.) if parent == position else costs[parent]
                edge = budget.action_cost(model, cell[0]-parent[0], cell[1]-parent[1])
                costs[cell] = tuple(a+b for a, b in zip(previous, edge))
            x, y = cell
            gain = pd * sum(self.probability[y+dy, x+dx] for dx, dy in self.offsets
                            if self.grid.is_free(x+dx, y+dy))
            if gain < minimum:
                continue
            home_key = (cell, model.drain_factor, budget.wind_speed, budget.wind_dir_deg)
            if home_key not in self.home_costs:
                home = reconstruct_path(home_parent, cell)[::-1]
                if not home:
                    continue
                self.home_costs[home_key] = budget.path_cost(model, home)
            if budget_reason(costs[cell], self.home_costs[home_key], remaining_wh,
                                         reserve, time_s, deadline):
                continue
            score = gain / costs[cell][2] if costs[cell][2] > 0 else math.inf
            candidate = (score, gain, -distances[cell])
            if best is None or candidate > best[0]:
                best = candidate, cell
        if best is None:
            return [], {"reason": "belief_no_affordable_gain"}
        cell = best[1]
        return reconstruct_path(parents, cell), {"goal": list(cell), "expected_endpoint_gain": best[0][1],
                                                  "route_and_scan_cost": list(costs[cell]), "utility": best[0][0]}
