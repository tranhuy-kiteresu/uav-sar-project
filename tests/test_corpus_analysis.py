"""Replay and budget parity for the map-corpus strategies."""
from copy import deepcopy

import numpy as np
import pytest

from uav_sar.environment.grid_map import GridMap
from uav_sar.experiments.corpus_analysis import STRATEGIES, route_trace, trial
from uav_sar.utils.config import load_config


@pytest.fixture
def case():
    blocked = np.zeros((9, 9), dtype=bool)
    blocked[2:7, 4] = True
    priority = np.full_like(blocked, 2, dtype=int)
    priority[:3, 6:] = 1
    priority[7:] = 3
    layers = {
        "blocked": blocked, "priority": priority,
        "traversal_risk": np.repeat(np.linspace(0., .8, 9)[:, None], 9, axis=1),
        "wind_x_m_s": np.full(blocked.shape, 1.5),
        "wind_y_m_s": np.zeros(blocked.shape),
    }
    return {"base_xy": [1, 1]}, layers, load_config("uav_params.yaml", "assignment.yaml")


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_trial_returns_and_replay_matches_scene(case, strategy):
    scenario, layers, cfg = case
    run = trial(scenario, layers, cfg, strategy)
    trace, first_scan = route_trace(scenario, run, layers, cfg)
    path = run["points_xy"]
    base = tuple(scenario["base_xy"])
    grid = GridMap(layers["blocked"], base)
    assert path[0] == path[-1] == base
    assert all(target in grid.neighbors(*point) for point, target in zip(path, path[1:]))
    assert np.allclose(trace[-1], [run["distance"], run["elapsed"], run["energy"]])
    assert (np.diff(trace, axis=0) > 0).all()
    assert 0 < run["search_end_index"] < len(path)-1
    assert np.array_equal(run["scanned"], first_scan >= 0)
    assert first_scan.max() <= run["search_end_index"]
    assert not run["scanned"][layers["blocked"]].any()
    assert run["elapsed"] <= cfg["experiments"]["time_budget_s"]
    assert run["energy"] <= 64.


@pytest.mark.parametrize(
    ("cfg_field", "value", "reason"),
    [("time_budget_s", .1, "return_time_budget_triggered"),
     ("reserve_ratio", .99999, "return_reserve_triggered")],
)
def test_trial_reserves_return_and_handles_no_takeoff(case, cfg_field, value, reason):
    scenario, layers, original = case
    cfg = deepcopy(original)
    cfg["experiments" if cfg_field == "time_budget_s" else "battery"][cfg_field] = value
    run = trial(scenario, layers, cfg, "priority")
    trace, first_scan = route_trace(scenario, run, layers, cfg)
    assert run["points_xy"] == [tuple(scenario["base_xy"])]
    assert run["stop_reason"] == reason
    assert not run["scanned"].any() and run["coverage"] == 0.
    assert trace.tolist() == [[0., 0., 0.]] and (first_scan < 0).all()

