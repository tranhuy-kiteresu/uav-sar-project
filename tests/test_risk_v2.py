"""Causal route packets, v6 provenance, disjoint calibration and honest shadow gates."""
from copy import deepcopy
import json
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from uav_sar.risk.observations import RouteObservation,FEATURES_V2,rule_probabilities,predict_shared
from uav_sar.risk.learning_v2 import extract_rows,build_dataset_v2,event_metrics,train_v2
from uav_sar.experiments.run_scenarios import load_experiment_config
from uav_sar.experiments.run_store import read_run,source_version
from uav_sar.integration.mission_controller import run_experiment
from uav_sar.utils.config import load_yaml


def cfg():
    return load_yaml("risk_learning_v2.yaml")


def env():
    return {"grid":[[0]*6 for _ in range(6)],"base_station":[0,0],"cell_size_m":10}


def row(t):
    return {"time_s":t,"step":int(t),"phase":"search","action":"move_scan","action_success":"True",
      "x":0,"y":0,"environment_risk_at_uav":0,"wind_speed_m_s":0,"temperature_c":28,
      "battery_ratio":.9,"energy_used_wh":t*.1}


def test_route_features_only_see_delivered_maps_and_known_plan():
    c=cfg()["observation"];c=deepcopy(c);c["map_noise_std"]=0
    c["sensor"].update(dropout_probability=0,risk_noise_std=0,wind_noise_std=0,battery_noise_std=0,temperature_noise_std=0)
    a=RouteObservation(c,42,env());b=RouteObservation(c,42,env())
    risk=np.zeros((6,6));route=[(0,0),(1,0),(2,0)]
    for t in (0,1):
        a.capture(row(t),risk);b.capture(row(t),risk)
        assert a.query(route,"search",t)==b.query(route,"search",t)
    risk[0,2]=.9
    a.capture(row(2),risk);b.capture(row(2),np.zeros((6,6)))
    assert a.query(route,"search",2)["features"]==b.query(route,"search",2)["features"]
    a.capture(row(3),risk);b.capture(row(3),np.zeros((6,6)))
    observed=a.query(route,"search",3)
    assert observed["packet_time_s"]==2 and observed["features"]["route_risk_max"]==.9
    assert b.query(route,"search",3)["features"]["route_risk_max"]==0
    assert observed["planned_route"]==route


def test_stale_missing_fallback_does_not_invoke_model():
    class Forbidden:
        def predict_proba(self,*args):raise AssertionError("ML must not run on stale packets")
    frame=pd.DataFrame([{**dict.fromkeys(FEATURES_V2,0.),"observation_missing":1},
                        {**dict.fromkeys(FEATURES_V2,0.),"observation_age_s":11}])
    p=predict_shared(Forbidden(),frame,10)
    np.testing.assert_equal(p,np.tile(np.eye(4)[3],(2,1)))
    np.testing.assert_equal(p,rule_probabilities(frame,[.3,.55,.8],10))


def test_future_labels_do_not_change_recorded_features_and_s04_is_external_low():
    meta={"run_id":"a","seeds":{"environment":42},"scenario_id":"S04","scenario_family":"battery","method":"row_order"}
    saved={"metadata":meta,"environment":env(),"telemetry":[row(i) for i in range(25)]}
    observations=[{"time_s":i,"packet_time_s":i,"telemetry_step":i,"features":dict.fromkeys(FEATURES_V2,0.)} for i in range(25)]
    c=cfg();before=extract_rows(saved,c,observations)
    assert before and all(r["target_class"]==0 for r in before)
    changed=deepcopy(saved)
    for r in changed["telemetry"][5:]:r["environment_risk_at_uav"]=.9
    after=extract_rows(changed,c,observations)
    assert before[0]["target_class"]!=after[0]["target_class"]
    assert [before[0][f] for f in FEATURES_V2]==[after[0][f] for f in FEATURES_V2]
    bad=deepcopy(observations);bad[0]["packet_time_s"]=1
    with pytest.raises(ValueError,match="Future"):
        extract_rows(saved,c,bad)


def test_opt_in_controller_logs_current_plans_and_uses_observed_contract(tmp_path):
    c=cfg();sim=load_experiment_config([c["simulation_config"]])
    sim["map"].update(width=10,height=8,obstacle_density=0)
    sim["risk_observation"]=c["observation"]
    scenario={"scenario_id":"TEST_OBS","scenario_family":"disk_onset","weather":{"wind_speed":0}}
    p=run_experiment(sim,scenario,2000,tmp_path,method="row_rule")
    saved=read_run(p);observed=[json.loads(l) for l in (p/"observations.jsonl").read_text().splitlines()]
    assert observed and saved["summary"]["returned_to_base"]
    assert saved["metadata"]["risk_observation_contract"]==c["observation"]
    for record in observed:
        assert record["packet_time_s"] is None or record["packet_time_s"]<=record["time_s"]
        telemetry=saved["telemetry"][record["telemetry_step"]]
        assert [int(telemetry["x"]),int(telemetry["y"])]==record["planned_route"][0]
    assert any(r["phase"]=="observation" and r["action"]=="planning_hover" for r in saved["telemetry"])


def test_controller_outage_returns_without_unsafe_search(tmp_path):
    c=cfg();sim=load_experiment_config([c["simulation_config"]])
    sim["map"].update(width=10,height=8,obstacle_density=0)
    sim["risk_observation"]=deepcopy(c["observation"])
    sim["risk_observation"]["sensor"]["dropout_probability"]=1
    saved=read_run(run_experiment(sim,{"scenario_id":"OUTAGE","weather":{"wind_speed":0}},2000,tmp_path,method="row_rule"))
    assert saved["summary"]["termination_reason"]=="observation_stale_or_missing_return"
    assert saved["summary"]["distance_m"]==0 and saved["summary"]["returned_to_base"]


def test_v6_builder_accepts_registered_sources_and_blocks_wrong_version_or_missing_log(tmp_path):
    c=cfg();sim=load_experiment_config([c["simulation_config"]]);sim["map"].update(width=10,height=8,obstacle_density=0)
    sim["risk_observation"]=c["observation"]
    c["split_seeds"]={"train":[2000],"validation":[2100],"calibration":[2200],"test":[2300]}
    c["allowed_simulator_hashes"]=[source_version(Path(__file__).resolve().parents[1])["sha256"]]
    for split,seeds in c["split_seeds"].items():
        family=c["split_families"][split][0]
        run_experiment(sim,{"scenario_id":family,"scenario_family":family,"weather":{"wind_speed":0}},seeds[0],tmp_path/"runs",method="row_order")
    frame,manifest=build_dataset_v2([tmp_path/"runs"],c,tmp_path/"dataset")
    assert set(frame.split)==set(c["split_seeds"]) and manifest["mission_count"]==4
    assert frame.groupby("mission_group").split.nunique().max()==1
    first=next((tmp_path/"runs").glob("*/observations.jsonl"));first.unlink()
    with pytest.raises(ValueError,match="Missing causal"):
        build_dataset_v2([tmp_path/"runs"],c,tmp_path/"missing")
    c["allowed_simulator_hashes"]=["wrong"]
    with pytest.raises(ValueError,match="Unregistered simulator"):
        build_dataset_v2([tmp_path/"runs"],c,tmp_path/"wrong")


def test_episode_metrics_count_events_not_repeated_rows():
    frame=pd.DataFrame({"run_id":["a"]*5,"time_s":[0,1,2,3,4],"target_class":[3,3,0,0,0],
      "critical_episode_ids":["[0]","[0]","[]","[]","[]"],
      "critical_episode_onsets_s":["[2]","[2]","[]","[]","[]"]})
    p=np.eye(4)[[3,3,3,3,0]];r=event_metrics(frame,p)
    assert r["critical_episodes"]==1 and r["critical_episodes_missed"]==0
    assert r["lead_time_s_median"]==2 and r["false_alarm_episodes"]==1


def synthetic():
    rows=[]
    for split,base in [("train",0),("validation",10),("calibration",20),("test",30)]:
        for seed in range(base,base+2):
            for cls in range(4):
                for step in range(8):
                    rows.append({**dict.fromkeys(FEATURES_V2,0.),"local_risk":cls/3,"route_risk_max":cls/3,
                      "run_id":str(seed),"mission_group":str(seed),"split":split,
                      "scenario_family":"heldout" if split=="test" else "development",
                      "method":"row_order","time_s":cls*8+step,"target_class":cls,
                      "critical_episode_ids":"[0]" if cls==3 else "[]",
                      "critical_episode_onsets_s":"[24]" if cls==3 else "[]"})
    return pd.DataFrame(rows)


def test_three_models_calibrate_disjoint_groups_select_validation_and_keep_m4_off(tmp_path):
    c=cfg();c["bootstrap_repetitions"]=5;c["latency_packets"]=3
    c["models"]["decision_tree"]["min_samples_leaf"]=1
    c["models"]["random_forest"].update(n_estimators=5,min_samples_leaf=1,n_jobs=1)
    c["models"]["xgboost"].update(n_estimators=5,n_jobs=1)
    report=train_v2(synthetic(),c,tmp_path/"models")
    assert set(report["validation"])=={"decision_tree","random_forest","xgboost"}
    assert report["class_probabilities_calibrated"] and not report["m4_enabled"]
    assert not report["mission_benefit_demonstrated"]
    assert {"observed_route_rule","persistence"}<=set(report["test_models_and_rules"])
    assert report["robustness"]["outage"]["fallback_rows"]==64
    from uav_sar.risk.risk_model import RiskModel
    loaded=RiskModel(tmp_path/"models"/(report["selected_model"]+".joblib"))
    stale=synthetic().iloc[:2].copy();stale["observation_missing"]=1
    np.testing.assert_equal(loaded.predict_proba(stale),np.tile(np.eye(4)[3],(2,1)))
    frame=synthetic();frame.loc[frame.split=="test","scenario_family"]="development"
    with pytest.raises(ValueError,match="family leaks"):
        train_v2(frame,c,tmp_path/"leak")
