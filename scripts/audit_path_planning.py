"""Read-only A* and SAR coverage diagnostics; never changes algorithms or archives."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from collections.abc import Callable
import heapq
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import numpy as np
from uav_sar.environment.grid_map import GridMap
from uav_sar.experiments.run_store import read_run
from uav_sar.planning.astar import astar
from uav_sar.planning.coverage import row_endpoints
from uav_sar.uav.energy_model import EnergyModel
from uav_sar.utils.config import load_config


def independent_cost(a: tuple, b: tuple, model: EnergyModel, risk: np.ndarray,
                     weight: float, energy: bool, wind: float, direction: float) -> float:
    """Recompute the declared edge formula without project routing-cost helpers."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    distance = math.hypot(dx, dy)
    value = distance
    if energy:
        scan = model.hover_w * model.dwell_s / 3600
        base = model.cruise_w * model.cell / model.speed / 3600 + scan
        headwind = wind * math.cos(math.atan2(dy, dx) - math.radians(direction))
        speed = max(model.min_speed, model.speed - headwind)
        power = model.cruise_w * (1 + model.wind_coefficient * max(0, headwind))
        value = (power * distance * model.cell / speed / 3600 + scan) / base
    return value + weight * (float(risk[a[1], a[0]]) + float(risk[b[1], b[0]])) / 2


def independent_shortest(grid: GridMap, start: tuple, goal: tuple,
                         edge_cost: Callable[[tuple, tuple], float]) -> float:
    """Use a separate Dijkstra implementation over the declared valid neighbors."""
    distances = {start: 0.0}
    queue = [(0.0, start)]
    while queue:
        cost, current = heapq.heappop(queue)
        if cost != distances[current]:
            continue
        if current == goal:
            return cost
        for neighbor in grid.neighbors(*current):
            value = cost + edge_cost(current, neighbor)
            if value < distances.get(neighbor, math.inf):
                distances[neighbor] = value
                heapq.heappush(queue, (value, neighbor))
    return math.inf


def check_shortest_paths(cfg: dict) -> dict:
    """Check eighty fixed random instances, both geometric-risk and energy-risk."""
    model = EnergyModel(cfg)
    rng = np.random.default_rng(20261103)
    maximum_error = 0.0
    reachable = 0
    for _ in range(40):
        cells = (rng.random((9, 11)) < .14).astype(np.int8)
        cells[0, 0] = cells[-1, -1] = 0
        grid = GridMap(cells, (0, 0))
        risk = rng.uniform(0, 1, cells.shape)
        for energy in (False, True):
            def edge(a, b):
                return independent_cost(a, b, model, risk, .7, energy, 4.0, 90.0)
            optimal = independent_shortest(grid, (0, 0), (10, 8), edge)
            path = astar(grid, (0, 0), (10, 8), risk_map=risk, risk_weight=.7,
                         energy_model=model if energy else None,
                         wind_speed=4.0, wind_dir_deg=90.0)
            if not path:
                assert not math.isfinite(optimal), "A* lost a reachable route"
                continue
            actual = math.fsum(edge(a, b) for a, b in zip(path, path[1:]))
            error = abs(actual - optimal)
            assert error < 1e-8, "A* differs from independent shortest cost"
            maximum_error = max(maximum_error, error)
            reachable += 1
    return {"cases": 80, "reachable_cases": reachable, "max_cost_error": maximum_error,
            "scope": "frozen graph; shared declared neighbor geometry; independent edge formula"}


def wind_example(cfg: dict) -> dict:
    """Expose distance/energy conflict and unmodelled turn dynamics on three cells."""
    grid = GridMap(np.zeros((3, 3), dtype=np.int8), (0, 1))
    model = EnergyModel(cfg)
    result = {}
    for name, energy in (("distance", None), ("energy", model)):
        path = astar(grid, (0, 1), (2, 1), energy_model=energy,
                     wind_speed=4.0, wind_dir_deg=0.0)
        meters, seconds, wh = model.path_cost(path, 4.0, 0.0)
        result[name] = {"path": path, "distance_m": meters, "time_s": seconds,
                        "energy_wh": wh}
    assert result["energy"]["distance_m"] > result["distance"]["distance_m"]
    assert result["energy"]["energy_wh"] < result["distance"]["energy_wh"]
    result["scope"] = "assumed wind FROM +x at 4m/s; no acceleration or turn costs"
    return result


def coverage_example() -> dict:
    """A connected map where endpoint skipping leaves a free cell unsearched."""
    cells = np.array([
        [0,1,0,0,0,0,0,0,0,1,1], [0,0,0,1,0,0,1,0,0,0,0],
        [0,0,0,0,1,0,0,0,0,1,0], [0,0,0,0,1,0,1,0,0,0,0],
        [0,0,1,1,0,0,0,0,0,1,0], [0,1,1,0,0,0,0,0,1,0,0],
        [0,1,0,0,0,0,0,0,0,0,0], [0,0,0,0,0,1,0,0,1,0,0],
        [1,0,0,0,1,0,0,0,0,0,1]], dtype=np.int8)
    grid = GridMap(cells, (0, 0))
    reachable, queue = {(0, 0)}, deque([(0, 0)])
    while queue:
        for point in grid.neighbors(*queue.popleft()):
            if point not in reachable:
                reachable.add(point)
                queue.append(point)
    assert reachable == set(grid.free_cells()), "Counterexample must be connected"
    covered = set()
    position = (0, 0)
    path = [position]
    def scan(point):
        for dx, dy in ((0,0), (1,0), (-1,0), (0,1), (0,-1)):
            cell = (point[0] + dx, point[1] + dy)
            if grid.is_free(*cell):
                covered.add(cell)
    scan(position)
    for goal in row_endpoints(grid):
        if goal in covered:
            continue
        route = astar(grid, position, goal)
        assert route
        for point in route[1:]:
            scan(point)
            position = point
            path.append(point)
    for point in astar(grid, position, (0, 0))[1:]:
        scan(point)
        path.append(point)
    missing = sorted(reachable - covered)
    assert missing == [(7, 4)], "Review this evidence if routing tie-breaks change"
    return {"free_cells": len(reachable), "covered_cells": len(covered),
            "uncovered": missing, "grid": cells.tolist(), "flown_path": path,
            "scope": "radius1; unlimited energy; includes return; static obstacles"}


def cohort_statistics(root: Path) -> list[dict]:
    """Describe saved outcomes; a zero-gain move may still serve safety or transit."""
    if not root.is_dir():
        raise ValueError("Cohort directory does not exist")
    groups = defaultdict(list)
    for marker in sorted(root.rglob("metadata.json")):
        run = read_run(marker.parent)
        meta, summary = run["metadata"], run["summary"] or {}
        if summary.get("partial", True):
            raise ValueError("Partial archive: do not silently exclude from review")
        rows = run["telemetry"]
        count = no_gain = 0
        for previous, row in zip(rows, rows[1:]):
            if (row["phase"] == "search" and row["action"] == "move_scan" and
                    str(row["action_success"]).lower() in {"true", "1"}):
                count += 1
                no_gain += abs(float(row["coverage"]) - float(previous["coverage"])) < 1e-12
        total = len(run["environment"]["victims"])
        groups[(meta["scenario_id"], meta["method"])].append({
            "distance_m": summary["distance_m"], "coverage": summary["coverage"],
            "weighted_coverage": summary["weighted_coverage"], "energy_wh": summary["energy_used_wh"],
            "victims_found": summary["victims_found"], "victims_total": total,
            "victim_found_ratio": summary["victims_found"] / total if total else None,
            "zero_coverage_gain_fraction": no_gain / count if count else None,
            "status": summary["status"]})
    result = []
    for key, records in sorted(groups.items()):
        metrics = {}
        for metric in records[0]:
            if metric == "status":
                continue
            values = [r[metric] for r in records if r[metric] is not None]
            metrics[metric] = {"mean": float(np.mean(values)) if values else None,
                               "sample_std": float(np.std(values, ddof=1)) if len(values) > 1 else None,
                               "n": len(values)}
        result.append({"scenario": key[0], "method": key[1], "runs": len(records),
                       "metrics": metrics, "statuses": dict(Counter(r["status"] for r in records))})
    return result


def main() -> int:
    """Print review evidence to stdout; do not create or overwrite any artifacts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort", type=Path, help="Optional saved cohort to summarize")
    args = parser.parse_args()
    cfg = load_config("default.yaml", "uav_params.yaml", "fitness_weights.yaml")
    result = {"shortest_path_oracle": check_shortest_paths(cfg),
              "wind_objective_example": wind_example(cfg),
              "row_endpoint_coverage_example": coverage_example()}
    if args.cohort is not None:
        result["saved_cohort"] = cohort_statistics(args.cohort)
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
