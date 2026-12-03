"""Versioned map acceptance, bounded rejection and same-world fault pairing."""
from copy import deepcopy
import hashlib
import numpy as np
import pytest
from uav_sar.experiments.run_scenarios import load_experiment_config
from uav_sar.environment.grid_map import GridMap
from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.integration.mission_controller import run_experiment
from uav_sar.experiments.run_store import read_run


def config():
    return load_experiment_config(["configs/experiments_faults_quality.yaml"])


@pytest.mark.parametrize("seed,sha,free",[
    (42,"cae035f7a0bb609e9aa25625d87245c739d16befdf1f64ccad128741312064d5",1395),
    (1328,"58c5b8b206fc05654b6451a543fd91c8842b7b1d53a695a80bebe8c345b7f106",9)])
def test_legacy_map_bytes_and_degenerate_case_unchanged(seed,sha,free):
    cfg=load_experiment_config(["configs/experiments_faults.yaml"])
    env=SAREnvironment.from_config(cfg,seed)
    assert hashlib.sha256(env.map.grid.tobytes()).hexdigest()==sha
    assert len(env.map.free_cells())==free
    assert env.map.generation_info["version"]=="legacy-connected-v1"


def test_quality_rejects_isolated_base_without_replacing_seed_and_is_reproducible():
    cfg=config();original=deepcopy(cfg)
    a=SAREnvironment.from_config(cfg,1328);b=SAREnvironment.from_config(cfg,1328)
    info=a.map.generation_info
    assert info["version"]=="connected-quality-v2"
    assert info["accepted_attempt"]>1 and info["attempts"][0]["reachable_cells"]==9
    assert not info["attempts"][0]["accepted"]
    assert len(a.map.free_cells())>=800 and len(a.map.reachable_from(a.map.base_station))==len(a.map.free_cells())
    np.testing.assert_equal(a.map.grid,b.map.grid)
    np.testing.assert_equal(a.zones.priority,b.zones.priority)
    assert [(v.x,v.y) for v in a.victims]==[(v.x,v.y) for v in b.victims]
    assert a.map.generation_info==b.map.generation_info and cfg==original


def test_quality_attempt_exhaustion_is_explicit():
    cfg=config();cfg["map"]["quality_gate"]["max_attempts"]=1
    with pytest.raises(ValueError,match="quality gate exhausted"):
        SAREnvironment.from_config(cfg,1328)


def test_obstacle_placement_limit_prevents_infinite_loop():
    cfg=config();cfg["map"]["quality_gate"]["max_placement_draws"]=1
    with pytest.raises(ValueError,match="placement exhausted"):
        SAREnvironment.from_config(cfg,42)


@pytest.mark.parametrize("key,value",[("min_reachable_fraction",0),("min_reachable_fraction",float("nan")),
    ("min_reachable_fraction",True),("max_attempts",0),("max_attempts",2.5),("max_placement_draws",False)])
def test_invalid_gate_rejected(key,value):
    cfg=config();cfg["map"]["quality_gate"][key]=value
    with pytest.raises(ValueError):GridMap.generate(cfg,np.random.default_rng(42))


def test_unknown_generator_rejected():
    cfg=config();cfg["map"]["generator_version"]="future"
    with pytest.raises(ValueError,match="Unsupported map generator"):
        GridMap.generate(cfg,np.random.default_rng(42))


def test_saved_pair_shares_quality_snapshot_and_separate_requested_seed(tmp_path):
    cfg=config();cfg["map"].update(width=10,height=10,obstacle_density=0)
    cfg["experiments"]["time_budget_s"]=20
    scenario={"scenario_id":"MAP_PAIR","weather":{"wind_speed":0}}
    runs=[read_run(run_experiment(cfg,scenario,42,tmp_path,method=method,planner_seed=100042))
          for method in ("row_order","row_rule")]
    worlds=[{k:v for k,v in saved["environment"].items() if k!="run_id"} for saved in runs]
    assert worlds[0]==worlds[1]
    assert runs[0]["metadata"]["pair_key"]==runs[1]["metadata"]["pair_key"]
    for saved in runs:
        assert saved["metadata"]["map_generator_version"]=="connected-quality-v2"
        assert saved["metadata"]["seeds"]["planner_requested"]==100042
        assert saved["metadata"]["seeds"]["planner"] is None
