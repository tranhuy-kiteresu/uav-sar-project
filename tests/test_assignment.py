"""Assignment region guarantees, target masks and shared planner contracts."""
import numpy as np
import pytest
from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.experiments.run_scenarios import load_experiment_config
from uav_sar.experiments.run_store import read_run
from uav_sar.integration.mission_controller import run_experiment, _make_plan
from uav_sar.planning.coverage import SearchArea, row_endpoints
from uav_sar.planning.astar import astar
from uav_sar.planning.ga.fitness import FitnessEvaluator
from uav_sar.uav.uav_model import UAV
from uav_sar.utils.config import load_yaml


def config():
    return load_experiment_config(["experiments_assignment.yaml"])


def test_assignment_guarantees_and_targets_across_registered_worlds():
    cfg = config()
    for seed in [96010, 96011, *range(6100, 6130)]:
        env = SAREnvironment.from_config(cfg, seed=seed)
        ids = env.zones.region_ids(env.map)
        assert len(env.victims) == cfg["victims"]["count"]
        assert {int(i) for i in ids.ravel() if i} <= {int(ids[v.y, v.x]) for v in env.victims}
        assert all(v.zone in (1, 2) for v in env.victims)
        area = SearchArea(env)
        assert not (area.target_mask & (env.zones.priority == 3)).any()
        assert (env.map.free_mask & (env.zones.priority == 3)).any()
        scanned = area.target_mask.copy()
        assert area.coverage(scanned) == 1 and not area.remaining_cells(scanned)
        p3 = next(c for c in env.map.free_cells() if env.zones.zone_of(*c) == 3)
        assert astar(env.map, env.map.base_station, p3)
        evaluator = FitnessEvaluator(cfg, env)
        assert evaluator._all_cells.bit_count() == int(area.target_mask.sum())


def test_invalid_p3_and_impossible_guarantee_raise():
    cfg = config()
    cfg["victims"]["prior_by_zone"]["P3"] = .2
    with pytest.raises(ValueError, match="P3"):
        SAREnvironment.from_config(cfg, seed=96010)
    cfg = config()
    cfg["victims"]["count"] = 0
    with pytest.raises(ValueError, match="P1"):
        SAREnvironment.from_config(cfg, seed=96010)


def test_baseline_candidates_use_targets_and_preserve_free_transit():
    cfg = config()
    env = SAREnvironment.from_config(cfg, seed=96010)
    uav = UAV(env, cfg, seed=96010)
    area = SearchArea(env)
    for method in ("m1", "m2", "row_order"):
        order, _ = _make_plan(env, uav, area, cfg, method, 196010)
        assert order and all(area.target_mask[y, x] for x, y in order)
    assert row_endpoints(env.map, area.target_mask)


def test_recorded_corrected_run_and_ga_prediction(tmp_path):
    cfg = config()
    cfg = load_experiment_config(["assignment.yaml"])
    cfg["map"].update(width=12, height=12, obstacle_density=0)
    cfg["zones"].update(p1_count=1, p1_radius=[2, 2], p2_margin=1)
    cfg["victims"].update(count=2, min_separation=1)
    cfg["ga"].update(population_size=6, generations=2)
    cfg["experiments"]["time_budget_s"] = 900
    path = run_experiment(cfg, load_yaml("scenarios/s01_static_clear.yaml"), 96010,
                          tmp_path, method="m3", planner_seed=196010)
    saved = read_run(path)
    assert saved["metadata"]["protocol"] == "assignment-p1p2-v1"
    import json
    packets = [json.loads(line) for line in (path / "operational_observations.jsonl").read_text().splitlines()]
    assert packets[0]["drain_wh_s"] is None
    assert any(packet["drain_wh_s"] is not None for packet in packets[1:])
    assert saved["environment"]["search_target_mask"]
    assert saved["summary"]["coverage"] <= 1
    assert max(abs(x) for x in saved["summary"]["initial_snapshot_prediction_error"].values()) < 1e-8
