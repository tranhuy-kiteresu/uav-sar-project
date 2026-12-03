"""Common execution, geometry, seeds and per-step budget invariants."""
import json
import pytest

from uav_sar.experiments.run_scenarios import load_experiment_config, run_batch
from uav_sar.experiments.run_store import read_run
from uav_sar.integration.mission_controller import budget_stop_reason, run_experiment
from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.uav.uav_model import UAV
from uav_sar.utils.config import load_yaml


def small_cfg():
    cfg = load_experiment_config(["experiments_smoke.yaml"])
    cfg["map"].update(width=6, height=6, obstacle_density=0)
    cfg["ga"].update(population_size=4, generations=2, elitism_count=1)
    return cfg


def test_next_step_cost_is_not_omitted_from_return_reserve():
    cfg = small_cfg()
    env = SAREnvironment.from_config(cfg, seed=42)
    uav = UAV(env, cfg, seed=42)
    pos = uav.state.pos
    nxt = env.map.neighbors(*pos)[0]
    home = [nxt, pos]
    out = uav.energy.path_cost([pos, nxt], worst_case=True)[2]
    back = uav.energy.path_cost(home, worst_case=True)[2]
    reserve = uav.reserve_ratio*uav.state.battery_capacity_wh
    uav.state.battery_wh = reserve + back + out/2
    assert budget_stop_reason(uav, nxt, home, 0) == "return_reserve_triggered"
    uav.state.battery_wh = reserve + back + out
    assert budget_stop_reason(uav, nxt, home, 0) is None
    assert budget_stop_reason(uav, nxt, home, 0, 0.1) == "return_time_budget_triggered"


def test_all_methods_share_environment_and_return_with_reserve(tmp_path):
    cfg = small_cfg()
    cfg["battery"]["capacity_wh"] = 2.0
    scenario = load_yaml("scenarios/s01_static_clear.yaml")
    paths, errors = run_batch(cfg, [scenario], [42], ["m1", "m2", "m3"], tmp_path)
    assert errors == []
    runs = [read_run(path) for path in paths]
    assert len(runs) == 3
    assert len({r["metadata"]["pair_key"] for r in runs}) == 1
    assert len({json.dumps(r["environment"]["victims"], sort_keys=True) for r in runs}) == 1
    assert {r["metadata"]["method"] for r in runs} == {"m1", "m2", "m3"}
    for run in runs:
        summary = run["summary"]
        assert summary["returned_to_base"]
        assert summary["battery_wh"] >= cfg["battery"]["reserve_ratio"]*cfg["battery"]["capacity_wh"]-1e-9
        assert summary["planning_latency_s"] >= 0
        for row in run["telemetry"]:
            assert float(row["battery_wh"]) >= 0
            assert float(row["time_s"]) == float(row["environment_time_s"])


def test_four_direction_m3_path_matches_execution_geometry(tmp_path):
    cfg = small_cfg()
    cfg["uav"]["allow_diagonal"] = False
    scenario = load_yaml("scenarios/s01_static_clear.yaml")
    run = read_run(run_experiment(cfg, scenario, 42, tmp_path, method="m3"))
    planned = run["summary"]["planner_info"]["planned_path"]
    assert all(abs(nx-x)+abs(ny-y) == 1 for (x,y),(nx,ny) in zip(planned, planned[1:]))


def test_unsupported_fault_scenarios_fail_before_opening_run(tmp_path):
    scenario = load_yaml("scenarios/s04_battery_drop.yaml")
    scenario["faults"]["unknown"] = {}
    with pytest.raises(ValueError, match="Unsupported internal fault") :
        run_experiment(small_cfg(), scenario, 42, tmp_path, method="m1")
    assert list(tmp_path.iterdir()) == []


def test_random_planner_seed_does_not_change_environment_pair(tmp_path):
    cfg = small_cfg()
    scenario = load_yaml("scenarios/s01_static_clear.yaml")
    a = read_run(run_experiment(cfg, scenario, 42, tmp_path, method="m1", planner_seed=1))
    b = read_run(run_experiment(cfg, scenario, 42, tmp_path, method="m1", planner_seed=2))
    assert a["metadata"]["pair_key"] == b["metadata"]["pair_key"]
    assert a["environment"]["grid"] == b["environment"]["grid"]
    assert a["metadata"]["seeds"]["planner"] != b["metadata"]["seeds"]["planner"]


def test_constant_direction_uses_exact_outbound_and_return_cost():
    cfg = small_cfg()
    env = SAREnvironment.from_config(cfg, seed=42)
    env.weather.wind_speed = 2.0
    env.weather.wind_dir = 0.0
    uav = UAV(env, cfg, seed=42)
    pos = uav.state.pos
    nxt = (pos[0]+1, pos[1])
    home = [nxt, pos]
    outbound = uav.energy.path_cost([pos, nxt], 2.0, 0.0)[2]
    back = uav.energy.path_cost(home, 2.0, 0.0)[2]
    reserve = uav.reserve_ratio*uav.state.battery_capacity_wh
    uav.state.battery_wh = reserve + outbound + back
    assert budget_stop_reason(uav, nxt, home, 2, wind_dir_deg=0) is None
    assert budget_stop_reason(uav, nxt, home, 2) == "return_reserve_triggered"
    assert uav.move_to(*nxt)
    assert uav.move_to(*pos)
    assert uav.state.battery_wh == pytest.approx(reserve)


def test_ramping_wind_returns_with_reserve_under_declared_bound(tmp_path):
    cfg = small_cfg()
    cfg["battery"]["capacity_wh"] = 2.0
    scenario = load_yaml("scenarios/s01_static_clear.yaml")
    scenario["weather"].update(wind_speed_profile="ramp", wind_speed=0,
                               wind_max=2, wind_ramp_duration_s=2)
    run = read_run(run_experiment(cfg, scenario, 42, tmp_path, method="m2"))
    assert run["metadata"]["return_cost_policy"] == "wind_envelope_headwind_bound"
    assert run["summary"]["returned_to_base"]
    assert run["summary"]["battery_wh"] >= 0.4-1e-9
    assert max(float(row["wind_speed_m_s"]) for row in run["telemetry"]) <= 2
