"""Shared dynamic budget, flight limits, current-state continuation and rule repairs."""
from copy import deepcopy
import json
import math

import numpy as np
import pytest

from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.experiments.run_scenarios import load_experiment_config
from uav_sar.experiments.run_store import read_run
from uav_sar.experiments.compare import catalog_runs,aggregate_runs,paired_differences
from uav_sar.integration.mission_controller import run_experiment,budget_stop_reason
from uav_sar.integration.trigger import RuleTrigger
from uav_sar.planning.astar import astar,dijkstra_from,reconstruct_path
from uav_sar.planning.coverage import row_endpoints,SearchArea
from uav_sar.planning.ga.chromosome import Chromosome
from uav_sar.planning.ga.fitness import FitnessEvaluator
from uav_sar.planning.ga.ga_planner import GAPlanner
from uav_sar.uav.uav_model import UAV
from uav_sar.uav.mission_budget import WindBudget,budget_reason,preflight_reason
from uav_sar.visualization.replay import replay_frame
from uav_sar.utils.config import load_yaml


def cfg_small():
    cfg=load_experiment_config(["experiments_dynamic.yaml","experiments_smoke.yaml"])
    cfg["map"].update(width=14,height=7,obstacle_density=0)
    cfg["ga"].update(population_size=4,generations=2,elitism_count=1)
    cfg["experiments"]["profile"]="test_dynamic"
    return cfg


def danger_scenario():
    return {"scenario_id":"TEST_RULE","weather":{"wind_speed":0},"dynamic_events":[
        {"type":"danger_zone","start":4,"end":None,"center":[7,0],"radius":2,"risk":0.9}]}


def test_same_budget_predicate_used_by_controller_for_exact_and_worst_wind():
    cfg=cfg_small();env=SAREnvironment.from_config(cfg,42);uav=UAV(env,cfg,42)
    start=uav.state.pos;next_cell=(start[0]+1,start[1]);home=[next_cell,start]
    for direction in (0.,90.,None):
        policy=WindBudget(2.,direction)
        outbound=policy.action_cost(uav.energy,1,0);back=policy.path_cost(uav.energy,home)
        reserve=uav.reserve_ratio*uav.state.battery_capacity_wh
        uav.state.battery_wh=outbound[2]+back[2]+reserve
        assert budget_stop_reason(uav,next_cell,home,2,wind_dir_deg=direction) is None
        uav.state.battery_wh-=0.01
        expected=budget_reason(outbound,back,uav.state.battery_wh,reserve,0)
        assert budget_stop_reason(uav,next_cell,home,2,wind_dir_deg=direction)==expected=='return_reserve_triggered'


def test_robust_rollout_matches_execution_under_per_edge_headwind():
    cfg=cfg_small();cfg['battery']['capacity_wh']=2
    policy=WindBudget(2.,None);cfg['mission_budget']=policy.as_dict()
    env=SAREnvironment.from_config(cfg,42);env.step(0);uav=UAV(env,cfg,42)
    points=[p for p in row_endpoints(env.map) if not uav.scanned[p[1],p[0]]]
    ch=Chromosome(points,env.map,env.map.base_station,env.map.base_station)
    expected=FitnessEvaluator(cfg,env).evaluate_components(ch)
    _,parents=dijkstra_from(env.map,env.map.base_station)
    stop=False
    for goal in points:
        if uav.scanned[goal[1],goal[0]]:continue
        route=astar(env.map,uav.state.pos,goal)
        for next_cell in route[1:]:
            home=reconstruct_path(parents,next_cell)[::-1]
            if budget_stop_reason(uav,next_cell,home,2,wind_dir_deg=None):stop=True;break
            dx,dy=next_cell[0]-uav.state.x,next_cell[1]-uav.state.y
            env.weather.wind_speed=2;env.weather.wind_dir=math.degrees(math.atan2(dy,dx))
            assert uav.move_to(*next_cell)
        if stop:break
    home=reconstruct_path(parents,uav.state.pos)[::-1]
    for next_cell in home[1:]:
        dx,dy=next_cell[0]-uav.state.x,next_cell[1]-uav.state.y
        env.weather.wind_speed=2;env.weather.wind_dir=math.degrees(math.atan2(dy,dx))
        assert uav.move_to(*next_cell)
    assert expected['path']==uav.state.path
    assert expected['energy_wh']==pytest.approx(uav.state.energy_used_wh)
    assert expected['time_s']==pytest.approx(uav.state.time_s)
    assert expected['C_n']==SearchArea(env).weighted_coverage(uav.scanned)
    assert expected['estimate_kind']=='worst_case_wind_rollout'


def test_current_state_rollout_keeps_pin_time_energy_and_old_coverage():
    cfg=cfg_small();env=SAREnvironment.from_config(cfg,42)
    pos=(5,3);yy,xx=np.indices(env.map.grid.shape)
    scanned=(xx-pos[0])**2+(yy-pos[1])**2<=cfg['uav']['scan_radius']**2
    scanned[6,13]=True
    state={'pos':pos,'battery_wh':79.,'energy_used_wh':1.,'time_s':30.,'distance_m':50.}
    evaluator=FitnessEvaluator(cfg,env,mission_state=state,scanned=scanned)
    ch=Chromosome([],env.map,pos,env.map.base_station)
    details=evaluator.evaluate_components(ch)
    no_history=FitnessEvaluator(cfg,env,mission_state=state).evaluate_components(ch)
    assert details['initial_position']==list(pos) and details['initial_battery_wh']==79
    assert details['time_s']>30 and details['energy_wh']>1 and details['distance_m']>50
    assert details['coverage']>no_history['coverage']
    assert evaluator.initial_scanned[6,13] and scanned[6,13]
    wrong=Chromosome([],env.map,env.map.base_station,env.map.base_station)
    with pytest.raises(ValueError,match='current mission position'):evaluator.evaluate_components(wrong)
    result=GAPlanner(cfg,env,seed=42,mission_state=state,scanned=scanned).plan()
    assert result.best_path[0]==pos
    assert (13,6) not in result.best_chromosome.waypoints


def test_hover_advances_events_and_energy_without_rescanning():
    cfg=cfg_small();env=SAREnvironment.from_config(cfg,42,danger_scenario());uav=UAV(env,cfg,42)
    scanned=uav.scanned.copy();found=set(uav.found_ids);before=uav.state.battery_wh
    assert uav.hover(5)
    assert env.t==uav.state.time_s==5 and env.risk_map.max()>0
    assert before-uav.state.battery_wh==pytest.approx(cfg['battery']['hover_power_w']*5/3600)
    np.testing.assert_equal(uav.scanned,scanned);assert uav.found_ids==found
    uav.state.battery_wh=0;state=deepcopy(uav.state)
    assert not uav.hover(1) and uav.state==state


def test_trigger_cooldown_limit_and_critical_override():
    rule=deepcopy(cfg_small()['rule_replan']);rule['max_replans']=2
    trigger=RuleTrigger(rule)
    assert trigger.decision(0,0,.7)=='risk_on_remaining_path'
    trigger.mark_replan(0)
    assert trigger.decision(1,0,.7) is None
    assert trigger.decision(1,.9,.9)=='critical_risk_return'
    trigger.mark_replan(10)
    assert trigger.decision(20,0,.7)=='replan_limit_return'


@pytest.mark.parametrize('scenario_name',['s02_wind_gust.yaml','s03_new_danger_zone.yaml'])
def test_preflight_rejection_records_no_flight_or_fake_fitness(tmp_path,monkeypatch,scenario_name):
    cfg=cfg_small();scenario=load_yaml('scenarios/'+scenario_name)
    def forbidden(*args,**kwargs):raise AssertionError('GA must not run before rejected flight')
    monkeypatch.setattr(GAPlanner,'plan',forbidden)
    path=run_experiment(cfg,scenario,42,tmp_path,method='ga_rule');saved=read_run(path);s=saved['summary']
    assert s['status']=='not_launched' and s['termination_reason']=='preflight_wind_envelope_exceeded'
    assert s['distance_m']==s['time_s']==s['energy_used_wh']==s['coverage']==0
    assert s['battery_wh']==cfg['battery']['capacity_wh'] and s['objective_components'] is None
    assert replay_frame(saved,0)['covered'].sum()==0
    frame,errors=catalog_runs(tmp_path);assert not errors
    totals=aggregate_runs(frame);assert totals.n_not_launched.sum()==1 and totals.n_launched.sum()==0
    assert totals.return_rate.isna().all()


def test_runtime_wind_breach_rejects_action_without_state_changes():
    cfg=cfg_small();cfg['mission_budget']=WindBudget(1,0).as_dict()
    env=SAREnvironment.from_config(cfg,42);uav=UAV(env,cfg,42);env.weather.wind_speed=2
    before=deepcopy(uav.state)
    assert not uav.move_to(2,1) and uav.state==before
    with pytest.raises(ValueError):preflight_reason({**cfg,'flight_limits':{'max_wind_m_s':5}},WindBudget(1,0))


def test_rule_repair_keeps_position_coverage_and_charges_delay(tmp_path):
    cfg=cfg_small();scenario=danger_scenario()
    saved=read_run(run_experiment(cfg,scenario,42,tmp_path,method='row_rule'));s=saved['summary']
    assert s['replan_count']>=1 and s['returned_to_base']
    assert saved['metadata']['features']['dynamic_replanning'] and not saved['metadata']['features']['risk_ai']
    for event in s['replan_events']:
        before,after=event['before'],event['after']
        assert before['position']==after['position']==event['route'][0]
        assert before['scanned_sha256']==after['scanned_sha256']
        assert before['coverage']==after['coverage'] and before['covered_cells']==after['covered_cells']
        assert after['time_s']-before['time_s']==cfg['rule_replan']['planning_delay_s']
        assert before['battery_wh']-after['battery_wh']==pytest.approx(
            cfg['battery']['hover_power_w']*cfg['rule_replan']['planning_delay_s']/3600)
    assert s['battery_wh']>=cfg['battery']['capacity_wh']*cfg['battery']['reserve_ratio']-1e-8
    assert any(row['action']=='planning_hover' for row in saved['telemetry'])
    run_path=next(tmp_path.glob('*/decision_trace.json'))
    trace=json.loads(run_path.read_text(encoding='utf-8'))['events']
    kinds=[event['kind'] for event in trace]
    assert kinds.index('environment_event_observed')<kinds.index('replan_requested')<kinds.index('replan_planned')
    requested=next(event for event in trace if event['kind']=='replan_requested')
    assert requested['remaining_path_risk']>=cfg['rule_replan']['risk_threshold']


def test_rule_repair_returns_if_delay_would_break_time_reserve(tmp_path):
    cfg=cfg_small();cfg['experiments']['time_budget_s']=10
    saved=read_run(run_experiment(cfg,danger_scenario(),42,tmp_path,method='row_rule'))
    assert saved['summary']['returned_to_base']
    assert saved['summary']['termination_reason']=='replan_delay_return_time_budget_triggered'
    assert saved['summary']['time_s']<=10
    assert saved['summary']['replan_count']==0


def test_dynamic_ga_exposes_shared_robust_policy_instead_of_constant_forecast(tmp_path):
    cfg=cfg_small();cfg['battery']['capacity_wh']=2
    scenario={'scenario_id':'WIND_TEST','weather':{'wind_speed_profile':'ramp','wind_speed':0,
              'wind_max':2,'wind_ramp_duration_s':20,'wind_dir_deg':0}}
    saved=read_run(run_experiment(cfg,scenario,42,tmp_path,method='m3'))
    predicted=saved['summary']['planner_info']['predicted_components']
    assert predicted['budget_policy']==saved['metadata']['config']['mission_budget']
    assert predicted['estimate_kind']=='worst_case_wind_rollout'
    assert predicted['budget_policy']['wind_speed']==2
    assert saved['summary']['returned_to_base']


def test_not_launched_is_separate_from_corrupt_or_unfinalized_pairs(tmp_path):
    cfg=cfg_small();scenario=load_yaml('scenarios/s02_wind_gust.yaml')
    for method in ('row_order','row_rule'):
        run_experiment(cfg,scenario,42,tmp_path,method=method)
    frame,errors=catalog_runs(tmp_path);assert not errors
    variants={row.method:row.variant for row in frame.itertuples()}
    pairs,diagnostics=paired_differences(frame,variants['row_order'],variants['row_rule'],'coverage')
    assert pairs.empty and diagnostics['not_launched']==2
    assert diagnostics['legacy_or_unfinalized']==0


def test_initial_risk_connector_and_evaluator_use_same_weight(tmp_path):
    cfg=cfg_small();scenario={'scenario_id':'STATIC_RISK','weather':{'wind_speed':0},
        'dynamic_events':[{'start':0,'end':None,'center':[7,2],'radius':3,'risk':0.7}]}
    saved=read_run(run_experiment(cfg,scenario,42,tmp_path,method='m3'))
    for error in saved['summary']['initial_snapshot_prediction_error'].values():
        assert abs(error)<1e-8


def test_no_risk_control_keeps_identical_return_path_and_telemetry(tmp_path):
    cfg=load_experiment_config(['experiments_dynamic.yaml'])
    scenario=load_yaml('scenarios/s02_bounded_wind.yaml')
    runs=[read_run(run_experiment(cfg,scenario,1200,tmp_path,method=method))
          for method in ('row_order','row_rule')]
    rows=[[{k:v for k,v in row.items() if k!='run_id'} for row in saved['telemetry']]
          for saved in runs]
    assert runs[1]['summary']['replan_count']==0
    assert rows[0]==rows[1]
