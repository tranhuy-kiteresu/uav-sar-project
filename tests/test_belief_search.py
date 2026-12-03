"""Causal belief search, paired opportunities, priced actions and censored outcomes."""
from copy import deepcopy
import json
import numpy as np
import pytest
from uav_sar.experiments.run_scenarios import load_experiment_config
from uav_sar.experiments.run_store import read_run
from uav_sar.experiments.search_metrics import list_scan_events, discovery_metrics, analyze_search_records
from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.environment.victims import Victim
from uav_sar.integration.mission_controller import run_experiment
from uav_sar.planning.astar import dijkstra_from
from uav_sar.planning.belief_search import BeliefSearch
from uav_sar.uav.uav_model import UAV
from uav_sar.uav.mission_budget import WindBudget
from uav_sar.utils.config import load_yaml


def config():
    cfg = load_experiment_config(["experiments_search.yaml"])
    cfg["map"].update(width=8, height=6, obstacle_density=0)
    cfg["victims"].update(count=2, min_separation=1)
    cfg["battery"]["capacity_wh"] = 3.0
    cfg["experiments"]["time_budget_s"] = 80.0
    return cfg


def test_negative_evidence_and_observed_detection_without_truth():
    cfg = config()
    env = SAREnvironment.from_config(cfg, seed=42)
    policy = BeliefSearch(env.map, env.zones.priority, cfg)
    x, y = (3, 3)
    policy.probability[y, x] = .2
    packet = {"scan_index": 0, "detection_probability": .85, "footprint": [[x, y]], "detections": []}
    policy.observe(packet)
    assert policy.probability[y, x] == pytest.approx(.2*.15/(1-.2*.85))
    before = policy.probability.copy()
    policy.observe(packet)
    np.testing.assert_array_equal(before, policy.probability)
    policy.observe(dict(packet, scan_index=1, detections=[{"x": x, "y": y, "id": 7}]))
    assert policy.probability[y, x] == 0
    # The policy API uses only map, public priorities/config and sensor messages.
    env.victims = None
    BeliefSearch(env.map, env.zones.priority, cfg)


def test_current_position_rescan_is_priced_and_reserve_blocks_it():
    cfg = config()
    env = SAREnvironment.from_config(cfg, seed=42)
    uav = UAV(env, cfg, seed=42, initial_scan=False)
    policy = BeliefSearch(env.map, env.zones.priority, cfg)
    policy.probability[:] = 0
    x, y = uav.state.pos
    policy.probability[y, x] = .5
    _, parent = dijkstra_from(env.map, uav.state.pos)
    route, _ = policy.choose(uav.state.pos, uav.energy, WindBudget(), 3., 0., parent)
    assert route == [uav.state.pos]
    route, _ = policy.choose(uav.state.pos, uav.energy, WindBudget(), .6, 0., parent)
    assert not route


def test_keyed_draws_ignore_rng_calls_and_other_position_visits():
    cfg = config()
    a_env = SAREnvironment.from_config(cfg, seed=42)
    b_env = SAREnvironment.from_config(cfg, seed=42)
    a_env.victims = [Victim(0, 3, 3, 1)]
    b_env.victims = [Victim(0, 3, 3, 1)]
    a = UAV(a_env, cfg, seed=42, initial_scan=False)
    b = UAV(b_env, cfg, seed=42, initial_scan=False)
    b.rng.random(100)
    b.state.x, b.state.y = 0, 0
    b._detect_victims([(0, 0)])
    for model in (a, b):
        model.state.x, model.state.y = 3, 3
        model._detect_victims([(3, 3)])
    assert a.found_ids == b.found_ids
    assert a.last_scan["position_visit"] == b.last_scan["position_visit"] == 0
    assert a.sensor_seed != 42


def test_guard_rejects_dynamic_search_before_opening_archive(tmp_path):
    cfg = config()
    scenario = load_yaml("scenarios/s03_bounded_danger.yaml")
    with pytest.raises(ValueError, match="S01"):
        run_experiment(cfg, scenario, 42, tmp_path, method="belief_search")
    assert not list(tmp_path.iterdir())


def test_paired_worlds_actual_costs_deadline_and_offline_metrics(tmp_path):
    cfg = config()
    scenario = load_yaml("scenarios/s01_static_clear.yaml")
    runs = [read_run(run_experiment(cfg, scenario, 42, tmp_path, method=method))
            for method in ("m2", "belief_search")]
    assert runs[0]["metadata"]["pair_key"] == runs[1]["metadata"]["pair_key"]
    assert {k:v for k,v in runs[0]["environment"].items() if k != "run_id"} == {k:v for k,v in runs[1]["environment"].items() if k != "run_id"}
    for run in runs:
        summary = run["summary"]
        assert summary["returned_with_reserve"]
        assert summary["time_s"] <= 80 + 1e-9
        events = list_scan_events(tmp_path/run["metadata"]["run_id"])
        assert len({e["scan_index"] for e in events}) == len(events)
        assert summary["search_metrics"]["unique_victims_found"] == summary["victims_found"]
        for event in events[1:]:
            for key in ("distance_m", "time_s", "energy_used_wh"):
                assert event["actual_increment"][key] == pytest.approx(event["action_prediction"][key], abs=1e-10)
    assert runs[1]["metadata"]["protocol"] == "victim-belief-search-s01-v1"


def test_no_detection_is_censored_not_zero_time():
    cfg = config()
    env = {"victims": [{"id": 0}, {"id": 1}]}
    result = discovery_metrics(env, [{"time_s": 5., "detections": []}], cfg)
    assert result["first_detection_time_s"] is None and result["first_detection_censored"]
    assert result["victim_found_ratio"] == 0
    assert all(v is None for v in result["discovery_thresholds"].values())


def test_partial_error_keeps_initial_scan_and_denominator(tmp_path, monkeypatch):
    cfg = config()
    scenario = load_yaml("scenarios/s01_static_clear.yaml")
    good = run_experiment(cfg, scenario, 42, tmp_path, method="m2")
    def broken(*args):
        raise RuntimeError("injected flight error")
    monkeypatch.setattr(UAV, "move_to", broken)
    with pytest.raises(RuntimeError):
        run_experiment(cfg, scenario, 42, tmp_path, method="belief_search")
    bad = next(p.parent for p in tmp_path.glob("*/metadata.json") if p.parent != good)
    assert list_scan_events(bad)
    assert read_run(bad)["summary"]["partial"]
    records = [{"seed": 42, "method": "m2", "status": "returned_early", "path": str(good)},
               {"seed": 42, "method": "belief_search", "status": "error", "path": str(bad)}]
    report = analyze_search_records(records, cfg)
    assert report["groups"]["belief_search"]["attempted"] == 1
    assert report["groups"]["belief_search"]["missing_outcomes"] == 1
    assert report["excluded_missing_pairs"] == 1


def test_all_centers_close_the_connected_endpoint_coverage_hole():
    from uav_sar.environment.grid_map import GridMap
    from uav_sar.uav.energy_model import EnergyModel
    cells = np.array([
        [0,1,0,0,0,0,0,0,0,1,1], [0,0,0,1,0,0,1,0,0,0,0],
        [0,0,0,0,1,0,0,0,0,1,0], [0,0,0,0,1,0,1,0,0,0,0],
        [0,0,1,1,0,0,0,0,0,1,0], [0,1,1,0,0,0,0,0,1,0,0],
        [0,1,0,0,0,0,0,0,0,0,0], [0,0,0,0,0,1,0,0,1,0,0],
        [1,0,0,0,1,0,0,0,0,0,1]], dtype=np.int8)
    grid = GridMap(cells, (0, 0))
    cfg = config()
    cfg["uav"]["detection_prob"] = 1.0
    cfg["battery"]["capacity_wh"] = 1000.
    cfg["experiments"]["time_budget_s"] = 100000.
    policy = BeliefSearch(grid, np.full_like(cells, 3), cfg)
    model = EnergyModel(cfg)
    _, home = dijkstra_from(grid, (0, 0))
    position, covered, index = (0, 0), set(), 0
    def scan(point):
        nonlocal index
        footprint = [[point[0]+dx, point[1]+dy] for dx,dy in policy.offsets if grid.is_free(point[0]+dx, point[1]+dy)]
        covered.update(tuple(p) for p in footprint)
        policy.observe({"scan_index": index, "detection_probability": 1., "footprint": footprint, "detections": []})
        index += 1
    scan(position)
    for _ in range(cfg["search_study"]["max_decisions"]):
        route, _ = policy.choose(position, model, WindBudget(), 1000., 0., home)
        if not route:
            break
        for point in route[1:] or route:
            scan(point)
            position = point
    assert (7,4) in covered
    assert covered == set(grid.free_cells())


def test_research_cli_rejects_wrong_pilot_before_creating_cohort(tmp_path):
    import subprocess
    import sys
    from pathlib import Path
    import yaml
    cfg = config()
    cfg["research"]["pilot_methods"] = ["m3"]
    config_path = tmp_path / "bad.yaml"
    config_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    output = tmp_path / "bad_cohort"
    script = Path(__file__).resolve().parents[1] / "scripts/run_research.py"
    result = subprocess.run([sys.executable, "-B", str(script), "--config", str(config_path),
                             "--mode", "pilot", "--output", str(output)], capture_output=True, text=True)
    assert result.returncode != 0 and "both m2 and belief_search" in result.stderr
    assert not output.exists()
    cfg["research"]["pilot_methods"] = ["m2", "belief_search"]
    cfg["research"]["pilot_seeds"] = [95010]
    config_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    result = subprocess.run([sys.executable, "-B", str(script), "--config", str(config_path),
                             "--mode", "pilot", "--output", str(output)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["expected_runs"] == 2
    assert manifest["primary_metric"] == "victim_found_ratio"
    report = json.loads((output / "search_report.json").read_text(encoding="utf-8"))
    assert report["paired_count"] == 1 and len(report["runs"]) == 2
