"""Independent formula, routing-cache and predicted-vs-executed checks."""
from copy import deepcopy

import numpy as np
import pytest

from uav_sar.environment.grid_map import GridMap
from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.experiments.run_scenarios import load_experiment_config
from uav_sar.experiments.run_store import read_run
from uav_sar.integration.mission_controller import run_experiment
from uav_sar.planning.coverage import row_endpoints, SearchArea
from uav_sar.planning.ga.chromosome import Chromosome
from uav_sar.planning.ga.fitness import FitnessEvaluator, score_components
from uav_sar.planning.ga.ga_planner import GAPlanner
from uav_sar.utils.config import load_yaml


def config():
    cfg = load_experiment_config(["experiments_research.yaml"])
    cfg["map"].update(width=6,height=6,obstacle_density=0)
    cfg["zones"].update(p1_count=1,p1_radius=[1,1],p2_margin=1)
    cfg["victims"].update(count=2,min_separation=1)
    cfg["ga"].update(population_size=6,generations=3,elitism_count=1)
    return cfg


def test_frozen_formula_and_unsaturated_distance():
    cfg = config()
    usable = cfg["battery"]["capacity_wh"]*(1-cfg["battery"]["reserve_ratio"])
    score = score_components(cfg,5000,1200,usable/2,0.25,0.6)
    assert score["fitness"] == pytest.approx(0.4175)
    assert score["D_n"] == score["T_n"] == score["E_n"] == 0.5
    further = score_components(cfg,10000,1200,usable/2,0.25,0.6)
    assert further["D_n"] == pytest.approx(2/3)
    assert further["fitness"] > score["fitness"]
    cfg["weights"]["w1_distance"] += 1
    with pytest.raises(ValueError,match="weights"):
        score_components(cfg,0,0,0,0,0)


def test_row_endpoints_respect_obstacles_and_singletons():
    grid = np.array([[0,0,1,0,0],[1,0,1,0,1]],dtype=np.int8)
    points = row_endpoints(GridMap(grid,(0,0)))
    assert points == [(0,0),(1,0),(3,0),(4,0),(3,1),(1,1)]
    assert len(points) == len(set(points))
    assert all(grid[y,x] == 0 for x,y in points)


def test_segment_cache_reuses_and_invalidates_mutated_inputs(monkeypatch):
    import uav_sar.planning.ga.chromosome as module
    calls = []
    real_astar = module.astar
    def track(*args,**kwargs):
        calls.append(1)
        return real_astar(*args,**kwargs)
    monkeypatch.setattr(module,"astar",track)
    gm = GridMap(np.zeros((5,7),dtype=np.int8),(0,2))
    ch = Chromosome([],gm,(0,2),(6,2),segment_cache={})
    risk = np.zeros((5,7))
    first = ch.decode(risk_map=risk,risk_weight=10)
    assert ch.copy().segment_cache is ch.segment_cache
    assert ch.decode(risk_map=risk,risk_weight=10) == first
    assert len(calls) == 1
    risk[2,1:6] = 1
    assert ch.decode(risk_map=risk,risk_weight=10) != first
    assert len(calls) == 2
    gm.grid[:,3] = 1
    assert ch.decode(risk_map=risk,risk_weight=10) == []
    assert len(calls) == 3


def test_fixed_pool_permutation_and_monotone_history():
    cfg = config()
    env = SAREnvironment.from_config(cfg,seed=42)
    result = GAPlanner(cfg,env,seed=42).plan()
    expected = set(row_endpoints(env.map))-{env.map.base_station}
    assert set(result.best_chromosome.waypoints) == expected
    assert len(result.best_chromosome.waypoints) == len(expected)
    assert result.routing_cache_entries > 0
    assert all(b <= a+1e-12 for a,b in zip(result.fitness_history,result.fitness_history[1:]))


def test_scoring_uses_budget_prefix_not_unaffordable_full_tour():
    cfg = config()
    cfg["battery"]["capacity_wh"] = 0.1
    env = SAREnvironment.from_config(cfg,seed=42)
    ch = Chromosome(row_endpoints(env.map),env.map,env.map.base_station,env.map.base_station,
                    segment_cache={})
    evaluator = FitnessEvaluator(cfg,env)
    details = evaluator.evaluate_components(ch)
    assert details["feasible"]
    assert details["path"] == [env.map.base_station]
    full_coverage = evaluator._compute_coverage_vectorized(ch.decode())
    assert details["C_n"] < full_coverage
    assert details["energy_wh"] == 0


def test_score_does_not_use_hidden_victim_locations():
    cfg = config()
    env = SAREnvironment.from_config(cfg,seed=42)
    ch = Chromosome(row_endpoints(env.map),env.map,env.map.base_station,env.map.base_station)
    before = FitnessEvaluator(cfg,env).evaluate(ch)
    for victim in env.victims:
        victim.x,victim.y,victim.found = 0,0,True
    assert FitnessEvaluator(cfg,env).evaluate(ch) == before


@pytest.mark.parametrize("capacity",[2.0,80.0])
def test_predicted_components_match_real_shared_execution(tmp_path,capacity):
    cfg = config()
    cfg["battery"]["capacity_wh"] = capacity
    scenario = load_yaml("scenarios/s01_static_clear.yaml")
    saved = read_run(run_experiment(cfg,scenario,42,tmp_path,method="m3"))
    predicted = saved["summary"]["planner_info"]["predicted_components"]
    actual = saved["summary"]["objective_components"]
    for name in ("fitness","distance_m","time_s","energy_wh","C_n","R_n"):
        assert predicted[name] == pytest.approx(actual[name])
    assert saved["summary"]["returned_to_base"]
