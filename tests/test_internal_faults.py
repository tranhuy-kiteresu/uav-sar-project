"""Causal faults, current-state return, and honest unavailable-navigation outcomes."""
from copy import deepcopy
import json

import numpy as np
import pytest

from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.experiments.run_scenarios import load_experiment_config
from uav_sar.experiments.run_store import read_run
from uav_sar.experiments.metrics import audit_saved_run
from uav_sar.integration.mission_controller import run_experiment, budget_stop_reason
from uav_sar.uav.sensors import InternalFaults
from uav_sar.uav.uav_model import UAV
from uav_sar.visualization.replay import replay_frame


def config():
    cfg=load_experiment_config(["experiments_dynamic.yaml","experiments_smoke.yaml"])
    cfg["map"].update(width=14,height=7,obstacle_density=0)
    cfg["battery"]["capacity_wh"]=4.
    return cfg


def scenario(faults):
    return {"scenario_id":"FAULT_TEST","weather":{"wind_speed":0},"faults":faults}


def battery(start=6.,factor=2.5):
    return {"battery":{"trigger_time_s":start,"drain_factor":factor}}


def saved_run(tmp_path, faults, cfg=None, method="row_rule"):
    return read_run(run_experiment(cfg or config(),scenario(faults),42,tmp_path,method=method))


def test_battery_is_causal_idempotent_and_action_boundary_priced():
    cfg=config();uav=UAV(SAREnvironment.from_config(cfg,42),cfg,42,faults=battery(1))
    assert uav.state.battery_drain_factor==1 and not uav.faults.events
    nxt=uav.env.map.neighbors(*uav.state.pos)[0]
    cost=uav.energy.path_cost([uav.state.pos,nxt])[2]
    assert uav.move_to(*nxt)
    assert uav.state.energy_used_wh==pytest.approx(cost)  # action was atomic at factor 1
    event=uav.faults.events[0]
    assert event["scheduled_at_s"]==1 and event["observed_at_s"]==uav.state.time_s
    assert event["observed_at_s"]>=1
    assert uav.energy.drain_factor==2.5
    before=deepcopy(uav.state);uav.sync_faults();uav.sync_faults()
    assert uav.state==before and len(uav.faults.events)==1
    scan=uav.energy.hover_w*uav.energy.dwell_s*2.5/3600
    assert uav.energy.scan_cost()[1]==pytest.approx(scan)
    now=uav.state.energy_used_wh
    assert uav.hover(2)
    assert uav.state.energy_used_wh-now==pytest.approx(uav.energy.hover_w*2*2.5/3600)
    nxt=uav.env.map.neighbors(*uav.state.pos)[0]
    expected=uav.energy.path_cost([uav.state.pos,nxt])[2]
    now=uav.state.energy_used_wh
    assert uav.move_to(*nxt)
    assert uav.state.energy_used_wh-now==pytest.approx(expected)


def test_return_budget_uses_degraded_factor_and_remaining_not_capacity():
    cfg=config();uav=UAV(SAREnvironment.from_config(cfg,42),cfg,42,faults=battery(0,3))
    start=uav.state.pos;nxt=uav.env.map.neighbors(*start)[0];home=[nxt,start]
    cost=uav.energy.path_cost([start,nxt])[2]+uav.energy.path_cost(home)[2]
    reserve=cfg["battery"]["capacity_wh"]*cfg["battery"]["reserve_ratio"]
    uav.state.battery_wh=reserve+cost-.01
    assert budget_stop_reason(uav,nxt,home,0)=="return_reserve_triggered"
    assert uav.state.battery_capacity_wh>uav.state.battery_wh


def test_battery_replan_from_current_pose_preserves_all_coverage_and_audits(tmp_path):
    saved=saved_run(tmp_path,battery());s=saved["summary"]
    events=[e for e in s["replan_events"] if e["trigger"]=="battery_fault_return"]
    assert len(events)==1 and s["returned_to_base"] and s["status"]=="returned_early"
    e=events[0];before,after=e["before"],e["after"]
    assert before["position"]!=saved["environment"]["base_station"]
    assert e["route"][0]==before["position"]==after["position"]
    assert e["route"][-1]==saved["environment"]["base_station"]
    assert before["battery_wh"]<before["battery_capacity_wh"]
    assert before["scanned_sha256"]==after["scanned_sha256"]
    assert after["drain_factor"]==2.5 and e["reserve_feasible"]
    assert before["battery_wh"]-after["battery_wh"]==pytest.approx(130*2.5/3600)
    first=next(i for i,row in enumerate(saved["telemetry"]) if row["action"]=="fault_battery_observed")
    covered=replay_frame(saved,first)["covered"]
    assert np.all(replay_frame(saved,len(saved["telemetry"])-1)["covered"][covered])
    assert audit_saved_run(saved)["consistent"]


def test_trace_reconstructs_fault_decision_route_and_outcome_offline(tmp_path):
    path=run_experiment(config(),scenario(battery()),42,tmp_path,method="row_rule")
    saved=read_run(path);trace=json.loads((path/"decision_trace.json").read_text())
    kinds=[e["kind"] for e in trace["events"]]
    assert kinds.index("fault_observed")<kinds.index("return_requested")<kinds.index("return_planned")<kinds.index("mission_outcome")
    assert trace["run_id"]==saved["metadata"]["run_id"]
    e=next(e for e in trace["events"] if e["kind"]=="return_planned")
    assert e["cpu_latency_s"]>=0 and e["route"][0]==e["after"]["position"]
    assert e["simulated_delay_s"]==1 and e["estimated_return_wh"]>0
    assert trace["events"][-1]["status"]==saved["summary"]["status"]


def test_extreme_drain_cannot_fabricate_return_or_negative_battery(tmp_path):
    saved=saved_run(tmp_path,battery(6,10000));s=saved["summary"]
    assert s["status"]=="failed" and not s["returned_to_base"]
    assert s["termination_reason"]=="return_energy_unreachable_after_fault"
    assert s["replan_attempts"][-1]["route"]==[]
    assert s["replan_attempts"][-1]["outcome"]=="unreachable"
    assert all(float(r["battery_wh"])>=0 for r in saved["telemetry"])
    assert audit_saved_run(saved)["consistent"]


@pytest.mark.parametrize("faults,reason",[
    ({"motor":{"trigger_time_s":6.,"motor_ok":False}},"motor_fault_navigation_unavailable"),
    ({"gps":{"trigger_time_s":6.,"gps_quality_start":.8,"gps_quality_end":.1,
             "degradation_duration_s":0}},"gps_navigation_unavailable")])
def test_navigation_unavailable_stops_all_motion_without_claiming_landing(tmp_path,faults,reason):
    saved=saved_run(tmp_path,faults);s=saved["summary"]
    assert s["status"]=="failed" and s["termination_reason"]==reason
    assert not s["returned_to_base"]
    rows=saved["telemetry"];i=next(i for i,r in enumerate(rows) if r["phase"]=="fault")
    assert all((r["x"],r["y"])==(rows[i]["x"],rows[i]["y"]) for r in rows[i:])
    assert audit_saved_run(saved)["consistent"]


def test_fault_during_planning_hover_preempts_new_search(tmp_path):
    cfg=config();cfg["rule_replan"]["planning_delay_s"]=5
    sc=scenario({"motor":{"trigger_time_s":8.,"motor_ok":False}})
    sc["dynamic_events"]=[{"type":"danger_zone","start":4,"end":None,"center":[7,0],"radius":2,"risk":.9}]
    saved=read_run(run_experiment(cfg,sc,42,tmp_path,method="row_rule"))
    rows=saved["telemetry"]
    assert any(r["action"]=="planning_hover" for r in rows)
    fault=next(i for i,r in enumerate(rows) if r["action"]=="fault_motor_observed")
    assert rows[fault-1]["action"]=="planning_hover"
    assert not any(r["action"]=="move_scan" for r in rows[fault:])
    assert saved["summary"]["termination_reason"]=="motor_fault_navigation_unavailable"


def test_gps_degrades_with_elapsed_mission_time():
    cfg=config();faults={"gps":{"trigger_time_s":2.,"gps_quality_start":.8,
                             "gps_quality_end":.1,"degradation_duration_s":10.}}
    uav=UAV(SAREnvironment.from_config(cfg,42),cfg,42,faults=faults)
    assert uav.hover(2) and uav.state.gps_quality==pytest.approx(.8)
    assert uav.hover(5) and uav.state.gps_quality==pytest.approx(.45)
    assert uav.hover(5) and uav.state.gps_quality==pytest.approx(.1)
    before=deepcopy(uav.state)
    assert not uav.hover(1) and not uav.move_to(2,1) and uav.state==before


@pytest.mark.parametrize("faults",[
    {"battery":{"trigger_time_s":-1,"drain_factor":2}},
    {"battery":{"trigger_time_s":0,"drain_factor":float("nan")}},
    {"battery":{"trigger_time_s":0,"drain_factor":.5}},
    {"motor":{"trigger_time_s":0,"motor_ok":True}},
    {"gps":{"trigger_time_s":0,"gps_quality_start":.1,"gps_quality_end":.9,"degradation_duration_s":2}},
    {"unknown":{}},
])
def test_invalid_schedule_rejected_before_run(tmp_path,faults):
    with pytest.raises(ValueError): saved_run(tmp_path,faults)
    assert not list(tmp_path.iterdir())


def test_late_fault_not_applied_and_repeated_mission_has_no_state_leak(tmp_path):
    clean=saved_run(tmp_path,{})
    late=saved_run(tmp_path,battery(100000))
    a=[{k:v for k,v in row.items() if k!="run_id"} for row in clean["telemetry"]]
    b=[{k:v for k,v in row.items() if k!="run_id"} for row in late["telemetry"]]
    assert a==b and late["summary"]["fault_events"]==[]
    assert late["summary"]["final_internal_state"]["battery_drain_factor"]==1


def test_battery_fault_on_return_reprices_route_from_new_current_pose(tmp_path):
    cfg=config();cfg["battery"]["capacity_wh"]=1.5
    clean=saved_run(tmp_path,{},cfg)
    return_rows=[r for r in clean["telemetry"] if r["phase"]=="return" and r["action"]=="move_scan"]
    assert len(return_rows)>2
    start=float(return_rows[0]["time_s"])-.01
    saved=saved_run(tmp_path,battery(start,1.1),cfg);summary=saved["summary"]
    events=[e for e in summary["replan_events"] if e["trigger"]=="battery_fault_during_return"]
    assert len(events)==1
    e=events[0]
    assert e["route"][0]==e["before"]["position"]!=saved["environment"]["base_station"]
    assert e["before"]["drain_factor"]==1.1 and summary["returned_to_base"]
    assert audit_saved_run(saved)["consistent"]


def test_battery_spends_reserve_only_when_explicitly_reported(tmp_path):
    cfg=config();cfg["battery"]["capacity_wh"]=1.5
    clean=saved_run(tmp_path,{},cfg)
    returns=[r for r in clean["telemetry"] if r["phase"]=="return" and r["action"]=="move_scan"]
    # Raise cost on the return segment; full reserve no longer affordable, flight still is.
    start=float(returns[0]["time_s"])-.01
    saved=saved_run(tmp_path,battery(start,2),cfg);summary=saved["summary"]
    attempt=summary["replan_attempts"][-1]
    assert attempt["energy_feasible"] and not attempt["reserve_feasible"]
    assert attempt["simulated_delay_s"]==0 and attempt["delay_rejection_reason"]
    assert summary["returned_to_base"] and summary["battery_wh"]<.3
    assert summary["status"]=="returned_early"
    assert not summary["returned_with_reserve"] and summary["return_reserve_shortfall_wh"]>0
    assert audit_saved_run(saved)["consistent"]


def test_motor_failure_on_return_stops_at_current_cell(tmp_path):
    cfg=config();cfg["battery"]["capacity_wh"]=1.5
    clean=saved_run(tmp_path,{},cfg)
    returns=[r for r in clean["telemetry"] if r["phase"]=="return" and r["action"]=="move_scan"]
    saved=saved_run(tmp_path,{"motor":{"trigger_time_s":float(returns[0]["time_s"])-.01,"motor_ok":False}},cfg)
    assert saved["summary"]["status"]=="failed"
    assert saved["summary"]["termination_reason"]=="motor_fault_navigation_unavailable"
    assert not saved["summary"]["returned_to_base"]


def test_python_error_after_fault_keeps_trace_and_true_recording_outcome(tmp_path,monkeypatch):
    def fail_plot(*args,**kwargs):
        raise RuntimeError("diagnostic plot failure")
    monkeypatch.setattr("uav_sar.integration.mission_controller.plt.subplots",fail_plot)
    with pytest.raises(RuntimeError,match="diagnostic plot failure"):
        saved_run(tmp_path,battery())
    path=next(tmp_path.iterdir());saved=read_run(path)
    assert saved["summary"]["status"]=="error" and saved["summary"]["partial"]
    events=json.loads((path/"decision_trace.json").read_text())["events"]
    assert any(e["kind"]=="fault_observed" for e in events)
    assert events[-1]["kind"]=="recording_outcome" and events[-1]["status"]=="error"
    assert not any(e["kind"]=="mission_outcome" for e in events)
