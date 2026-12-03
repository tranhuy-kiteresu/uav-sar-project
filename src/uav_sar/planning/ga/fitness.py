"""Budget-executed five-objective fitness, version budget-executed-mean-v3.

The simulated prefix obeys the same static-world budget rules as the controller.
D/T use monotone bounded transforms; priority is counted only in weighted coverage.
"""
from __future__ import annotations

import math
import numpy as np

from ..astar import dijkstra_from, reconstruct_path
from ..coverage import SearchArea
from ...uav.energy_model import EnergyModel
from ...uav.mission_budget import WindBudget, budget_reason
from .chromosome import Chromosome


def score_components(cfg: dict, distance_m: float, time_s: float, energy_wh: float,
                     risk: float, weighted_coverage: float, penalty: float = 0.0) -> dict:
    """Score measured/simulated mission quantities with the same frozen formula."""
    values = (distance_m, time_s, energy_wh, risk, weighted_coverage, penalty)
    if any(not math.isfinite(v) or v < 0 for v in values):
        raise ValueError("Fitness quantities must be finite and nonnegative")
    if risk > 1 or weighted_coverage > 1:
        raise ValueError("Risk and coverage must be in [0, 1]")
    weights = list(cfg["weights"].values())
    if (len(weights) != 5 or any(not math.isfinite(w) or w < 0 for w in weights)
            or not math.isclose(sum(weights), 1.0)):
        raise ValueError("Five nonnegative fitness weights must sum to one")
    norm = cfg["normalization"]
    d_ref, t_ref = norm["D_ref_m"], norm["T_ref_s"]
    usable = cfg["battery"]["capacity_wh"]*(1-cfg["battery"]["reserve_ratio"])
    if any(not math.isfinite(v) or v <= 0 for v in (d_ref, t_ref, usable)):
        raise ValueError("Fitness scales and usable battery must be positive")
    if energy_wh > usable and not math.isclose(energy_wh, usable, rel_tol=1e-12):
        penalty += cfg["penalty"]["battery_exceeded"]
    result = {"distance_m": distance_m, "time_s": time_s, "energy_wh": energy_wh,
              "D_n": distance_m/(distance_m+d_ref), "T_n": time_s/(time_s+t_ref),
              "E_n": energy_wh/usable, "R_n": risk, "C_n": weighted_coverage,
              "penalty": penalty}
    w = cfg["weights"]
    result["fitness"] = (w["w1_distance"]*result["D_n"] + w["w2_time"]*result["T_n"]
                         + w["w3_energy"]*result["E_n"] + w["w4_risk"]*risk
                         + w["w5_coverage"]*(1-weighted_coverage) + penalty)
    result["version"] = cfg["fitness"]["version"]
    return result


class FitnessEvaluator:
    """Evaluate executed feasible prefixes without victim ground-truth features."""

    def __init__(self, cfg: dict, env, mission_state: dict | None = None,
                 scanned: np.ndarray | None = None) -> None:
        self.cfg, self.env = cfg, env
        self.initial_state=dict(mission_state or {})
        self.initial_scanned=None if scanned is None else np.array(scanned,dtype=bool,copy=True)
        capacity=cfg["battery"]["capacity_wh"]
        defaults={"battery_wh":capacity,"time_s":0.,"distance_m":0.,"energy_used_wh":0.,
                  "risk_sum":0.,"risk_count":0}
        for key,value in defaults.items():self.initial_state.setdefault(key,value)
        if any(not math.isfinite(self.initial_state[key]) or self.initial_state[key]<0 for key in defaults):
            raise ValueError("Invalid initial mission state")
        if not math.isclose(self.initial_state["battery_wh"]+self.initial_state["energy_used_wh"],capacity,abs_tol=1e-8):
            raise ValueError("Initial battery and consumed energy disagree")
        self.w1, self.w2, self.w3, self.w4, self.w5 = (
            cfg["weights"][key] for key in
            ("w1_distance", "w2_time", "w3_energy", "w4_risk", "w5_coverage")
        )
        score_components(cfg, 0, 0, 0, 0, 0)
        self.path_risk_weight = float(cfg["path_planning"]["risk_weight"])
        if not math.isfinite(self.path_risk_weight) or self.path_risk_weight < 0:
            raise ValueError("path_planning.risk_weight must be finite and nonnegative")
        self.diagonal = cfg["uav"]["allow_diagonal"]
        self.corner_cutting = cfg["uav"]["allow_corner_cutting"]
        self.cell_size = cfg["uav"]["cell_size"]
        self.scan_radius = cfg["uav"]["scan_radius"]
        self._energy_model = EnergyModel(cfg)
        self._search_area = SearchArea(env)
        self._H, self._W = env.map.height, env.map.width
        self._free_mask = env.map.free_mask.copy()
        self._grid_signature = env.map.grid.tobytes()
        if self.initial_scanned is not None and (self.initial_scanned.shape != self._free_mask.shape
                or np.any(self.initial_scanned & ~self._free_mask)):
            raise ValueError("Initial scanned mask must contain only free map cells")
        r = self.scan_radius
        self._footprint_offsets = np.array(
            [(dx, dy) for dy in range(-r,r+1) for dx in range(-r,r+1)
             if dx*dx+dy*dy <= r*r], dtype=np.int32
        )
        self._footprints = {}
        for x,y in env.map.free_cells():
            mask = 0
            for dx,dy in self._footprint_offsets:
                nx,ny = x+int(dx), y+int(dy)
                if env.map.is_free(nx,ny):
                    mask |= 1 << (ny*self._W+nx)
            self._footprints[(x,y)] = mask
        self._zone_masks = {}
        for zone in (1,2,3):
            mask = 0
            for index in np.flatnonzero(self._search_area.target_mask & (env.zones.priority == zone)):
                mask |= 1 << int(index)
            self._zone_masks[zone] = mask
        self._all_cells = self._zone_masks[1] | self._zone_masks[2] | self._zone_masks[3]
        self._total_weight = sum(env.zones.weights[z]*m.bit_count()
                                 for z,m in self._zone_masks.items())
        self._homes = {}

    def _home_data(self, end, budget):
        key = end, budget.wind_speed, budget.wind_dir_deg
        if key not in self._homes:
            _, parent = dijkstra_from(self.env.map, end, diagonal=self.diagonal,
                                     corner_cutting=self.corner_cutting)
            paths, costs = {}, {}
            for position in parent:
                path = reconstruct_path(parent, position)[::-1]
                paths[position] = path
                costs[position] = budget.path_cost(self._energy_model,path)
            self._homes[key] = paths, costs
        return self._homes[key]

    def evaluate_components(self, ch: Chromosome, risk_map: np.ndarray | None = None,
                            wind_speed: float = 0.0, wind_dir_deg: float = 0.0) -> dict:
        """Return fitness, executed path and every component for audit/replay."""
        if self.env.map.grid.tobytes() != self._grid_signature:
            raise ValueError("Map changed: create a new FitnessEvaluator")
        if risk_map is not None and (risk_map.shape != (self._H,self._W)
                or not np.isfinite(risk_map).all() or (risk_map < 0).any() or (risk_map > 1).any()):
            raise ValueError("Risk map must match the grid and contain values in [0,1]")
        invalid = {"fitness": float(self.cfg["penalty"]["obstacle_hit"]),
                   "path": [], "feasible": False, "reason": "invalid_route"}
        if not all(self.env.map.is_free(*p) for p in [ch.start,*ch.waypoints,ch.end]):
            return invalid
        if "pos" in self.initial_state and tuple(self.initial_state["pos"]) != ch.start:
            raise ValueError("Chromosome must start at the current mission position")
        budget=(WindBudget.from_dict(self.cfg["mission_budget"]) if "mission_budget" in self.cfg
                else WindBudget(wind_speed,wind_dir_deg))
        homes, home_costs = self._home_data(ch.end, budget)
        if ch.start not in homes:
            return invalid
        model = self._energy_model
        scan_s, scan_wh = model.scan_cost()
        actions = {}
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                if dx or dy:
                    actions[dx,dy] = budget.action_cost(model,dx,dy)
        capacity = self.cfg["battery"]["capacity_wh"]
        reserve = capacity*self.cfg["battery"]["reserve_ratio"]
        deadline = self.cfg.get("experiments",{}).get("time_budget_s")
        remaining = self.initial_state["battery_wh"]
        elapsed = self.initial_state["time_s"]
        distance = self.initial_state["distance_m"]
        energy = self.initial_state["energy_used_wh"]
        position = ch.start
        visited = self._footprints[position]
        if self.initial_scanned is not None:
            visited=0
            for index in np.flatnonzero(self.initial_scanned):visited |= 1 << int(index)
        path = [position]
        stop = "plan_exhausted"
        context = ch.routing_context(risk_map,self.path_risk_weight,self.diagonal,self.corner_cutting)
        def advance(next_cell):
            nonlocal position, visited, remaining, elapsed, distance, energy
            dx,dy = next_cell[0]-position[0], next_cell[1]-position[1]
            dist,fly_s,cost = actions[dx,dy]
            remaining -= cost
            energy += cost
            distance += dist
            elapsed += fly_s
            position = next_cell
            visited |= self._footprints[position]
            path.append(position)
        for goal in ch.waypoints:
            if visited & self._all_cells == self._all_cells:
                stop = "coverage_complete"
                break
            if visited & (1 << (goal[1]*self._W+goal[0])):
                continue
            route = ch.segment(position, goal, risk_map, self.path_risk_weight,
                               self.diagonal,self.corner_cutting,context)
            if not route:
                return invalid
            exhausted = False
            for next_cell in route[1:]:
                if next_cell not in home_costs:
                    return invalid
                stop_reason=budget_reason(actions[next_cell[0]-position[0],next_cell[1]-position[1]],
                                          home_costs[next_cell],remaining,reserve,elapsed,deadline)
                if stop_reason:
                    stop,exhausted=stop_reason,True
                    break
                advance(next_cell)
            if exhausted:
                break
        if home_costs[position][2]+reserve > remaining and not math.isclose(
            home_costs[position][2]+reserve,remaining,rel_tol=1e-12
        ):
            return invalid
        for next_cell in homes[position][1:]:
            advance(next_cell)
        weighted = sum(self.env.zones.weights[z]*(visited & m).bit_count()
                       for z,m in self._zone_masks.items())/self._total_weight
        risk_path=path[1:] if self.initial_state["risk_count"] else path
        risk_sum=self.initial_state["risk_sum"]+(
            sum(float(risk_map[y,x]) for x,y in risk_path) if risk_map is not None else 0.)
        count=self.initial_state["risk_count"]+len(risk_path)
        mean_risk=risk_sum/count if count else 0.
        result = score_components(self.cfg,distance,elapsed,energy,mean_risk,weighted)
        result.update(path=path, feasible=True, search_stop_reason=stop,
                      coverage=(visited & self._all_cells).bit_count()/self._all_cells.bit_count(),
                      weighted_coverage=weighted, battery_wh=remaining,
                      estimate_kind=budget.as_dict()["estimate_kind"],
                      budget_policy=budget.as_dict(),initial_battery_wh=self.initial_state["battery_wh"],
                      initial_time_s=self.initial_state["time_s"],initial_position=list(ch.start))
        return result

    def evaluate(self, ch: Chromosome, risk_map: np.ndarray | None = None,
                 wind_speed: float = 0.0, wind_dir_deg: float = 0.0) -> float:
        """Return the minimization score of the feasible executed mission."""
        return self.evaluate_components(ch,risk_map,wind_speed,wind_dir_deg)["fitness"]

    def evaluate_population(self, population: list[Chromosome], risk_map: np.ndarray | None = None,
                            wind_speed: float = 0.0, wind_dir_deg: float = 0.0) -> list[float]:
        """Score chromosomes using the same initial world and battery budget."""
        return [self.evaluate(ch,risk_map,wind_speed,wind_dir_deg) for ch in population]

    def _compute_coverage_vectorized(
        self,
        full_path: list[tuple[int, int]],
    ) -> float:
        """Tính weighted coverage bằng numpy (FIX v2: vectorized).

        Từ full_path, mở rộng từng ô theo footprint circular (scan_radius),
        clip về biên bản đồ, lọc ô trống, đánh dấu scanned.
        """
        if not full_path:
            return 0.0

        path_arr = np.array(full_path, dtype=np.int32)  # (N, 2) — (x, y)

        # Tính tất cả ô trong footprint của tất cả bước path
        # path_arr[:, None, :] = (N, 1, 2); offsets[None] = (1, K, 2)
        all_cells = path_arr[:, None, :] + self._footprint_offsets[None, :, :]
        # shape: (N, K, 2) → reshape → (N×K, 2)
        all_cells = all_cells.reshape(-1, 2)

        xs = all_cells[:, 0]
        ys = all_cells[:, 1]

        # Clip về biên
        valid = (xs >= 0) & (xs < self._W) & (ys >= 0) & (ys < self._H)
        xs, ys = xs[valid], ys[valid]

        # Lọc chỉ ô trống
        free = self._free_mask[ys, xs]
        xs, ys = xs[free], ys[free]

        if len(xs) == 0:
            return 0.0

        # Tạo scanned mask
        scanned = np.zeros((self._H, self._W), dtype=bool)
        scanned[ys, xs] = True

        return self._search_area.weighted_coverage(scanned)

