"""Causality, mission grouping, sensor simulation and non-controlling AI evaluation."""
from copy import deepcopy
import numpy as np
import pandas as pd
import pytest
from uav_sar.risk.dataset_generator import mission_rows,assign_splits
from uav_sar.risk.features import FEATURES,risk_class,feature_matrix
from uav_sar.risk.evaluate import evaluate_predictions,group_bootstrap
from uav_sar.risk.train import train_and_evaluate
from uav_sar.uav.sensors import ObservationDevice
from uav_sar.utils.config import load_yaml


def settings():
    cfg=load_yaml("risk_learning.yaml")
    cfg["horizon_s"]=3
    cfg["observation"].update(latency_s=0,dropout_probability=0,risk_noise_std=0,
                            wind_noise_std=0,temperature_noise_std=0,battery_noise_std=0)
    return cfg


def saved_mission():
    return {"metadata":{"run_id":"a","seeds":{"environment":42},"scenario_id":"test","method":"row_order"},
            "environment":{"base_station":[0,0],"cell_size_m":10},
            "telemetry":[{"time_s":i,"step":i,"action":"move_scan","action_success":"True",
                          "x":i,"y":0,"environment_risk_at_uav":0 if i<5 else .9,
                          "wind_speed_m_s":1,"temperature_c":28,"battery_ratio":1-i*.01,
                          "energy_used_wh":i*.1} for i in range(10)]}


def test_label_window_boundaries_and_censored_tail():
    rows=mission_rows(saved_mission(),settings())
    assert len(rows)==7
    assert rows[1]["target_class"]==0
    assert rows[2]["target_class"]==3
    assert rows[-1]["label_window_end_s"]==9
    assert np.array_equal(risk_class([0,.3,.55,.8,1],[.3,.55,.8]),[0,1,2,3,3])
    with pytest.raises(ValueError):risk_class([float("nan")],[.3,.55,.8])


def test_future_truth_cannot_change_past_features_but_changes_target():
    original=saved_mission();changed=deepcopy(original)
    for row in changed["telemetry"][3:]:row["environment_risk_at_uav"]=.7
    a=mission_rows(original,settings());b=mission_rows(changed,settings())
    for i in range(3):
        assert [a[i][k] for k in FEATURES]==[b[i][k] for k in FEATURES]
    assert a[1]["target_class"]!=b[1]["target_class"]
    assert original==saved_mission()


def test_delay_dropout_staleness_and_reproducibility():
    saved=saved_mission();cfg=settings()["observation"];cfg["latency_s"]=2
    a=ObservationDevice(cfg,42);b=ObservationDevice(cfg,42)
    for i,row in enumerate(saved["telemetry"]):
        observed=a.observe(row,saved["environment"])
        assert observed==b.observe(row,saved["environment"])
        if i<2:assert observed["observation_missing"]==1
        else:
            assert observed["observation_age_s"]==2
            assert observed["distance_base_m"]==(i-2)*10
    with pytest.raises(ValueError):a.observe(saved["telemetry"][-1],saved["environment"])
    cfg["dropout_probability"]=1
    device=ObservationDevice(cfg,42)
    assert all(device.observe(row,saved["environment"])["observation_missing"] for row in saved["telemetry"])
    cfg["latency_s"]=-1
    with pytest.raises(ValueError):ObservationDevice(cfg,42)


def synthetic_frame():
    data=[]
    for group in range(10):
        for method in ("m3","ga_rule"):
            for cls in range(4):
                for repeat in range(8):
                    data.append({**dict.fromkeys(FEATURES,0.),"local_risk":cls*.28,"target_class":cls,
                        "target_risk":cls*.28,"mission_group":str(group),"run_id":f"{group}_{method}",
                        "method":method,"scenario_id":"synthetic","step":cls*8+repeat,"time_s":cls*8+repeat})
    return pd.DataFrame(data)


def test_group_split_is_disjoint_across_methods_and_deterministic():
    cfg=settings();frame,groups=assign_splits(synthetic_frame(),cfg)
    assert frame.groupby("mission_group").split.nunique().max()==1
    assert [len(groups[s]) for s in ("train","validation","test")]==[6,2,2]
    again,other=assign_splits(synthetic_frame(),cfg)
    pd.testing.assert_frame_equal(frame,again)
    assert groups==other
    with pytest.raises(ValueError):assign_splits(frame[frame.mission_group=="1"],cfg)


def test_allowlist_excludes_labels_identifiers_and_schedule():
    frame=synthetic_frame();matrix=feature_matrix(frame)
    frame["target_class"]=3;frame["time_s"]=-100;frame["future_events"]="oracle"
    np.testing.assert_array_equal(matrix,feature_matrix(frame))
    frame.loc[0,"local_risk"]=np.nan
    with pytest.raises(ValueError):feature_matrix(frame)


def test_missing_critical_support_is_null_not_perfect_recall():
    y=np.zeros(4,dtype=int);p=np.eye(4)[y]
    report=evaluate_predictions(y,p)
    assert report["critical_recall"] is None
    assert report["classes"]["Critical"]["support"]==0
    assert report["macro_f1"]==.25
    result=group_bootstrap(y,p,["a","a","b","b"],10,42)
    assert result["critical_recall_percentile_95"] is None


def test_train_selection_shadow_and_group_leakage_guard(tmp_path):
    cfg=settings();cfg["bootstrap_repetitions"]=10
    cfg["models"]["decision_tree"]["min_samples_leaf"]=1
    cfg["models"]["random_forest"].update(n_estimators=5,n_jobs=1,min_samples_leaf=1)
    frame,groups=assign_splits(synthetic_frame(),cfg);before=frame.copy(deep=True)
    report,predictions=train_and_evaluate(frame,cfg,tmp_path/"study")
    assert report["m4_enabled"] is False and report["promotion_blockers"]
    assert report["test"]["critical_recall"]==1
    assert set(predictions.mission_group)==set(groups["test"])
    pd.testing.assert_frame_equal(frame,before)
    duplicate=frame[frame.split=="train"].iloc[[0]].copy();duplicate["split"]="test"
    with pytest.raises(ValueError,match="leak"):
        train_and_evaluate(pd.concat([frame,duplicate]),cfg,tmp_path/"leak")


def test_persisted_dataset_provenance_and_no_overwrite(tmp_path):
    from uav_sar.experiments.run_store import RunStore,TELEMETRY_FIELDS
    from uav_sar.risk.dataset_generator import build_dataset,artifact_hash
    paths=[]
    for seed in range(5):
        saved=saved_mission();meta=saved["metadata"]
        meta["seeds"]["environment"]=seed;meta["protocol"]="shared-wind-budget-rule-replan-v5"
        with RunStore(tmp_path/"archives",meta,saved["environment"]) as store:
            for original in saved["telemetry"]:
                row=dict.fromkeys(set(TELEMETRY_FIELDS)-{"step","run_id"},None)
                row.update({k:v for k,v in original.items() if k!="step"})
                store.append(row)
            store.finish({"status":"returned_early","termination_reason":"test","partial":False})
            paths.append(store.path)
    hashes=[artifact_hash(path) for path in paths]
    frame,manifest=build_dataset([tmp_path/"archives"],settings(),tmp_path/"dataset")
    assert len(frame)==35 and manifest["mission_count"]==5
    assert hashes==[artifact_hash(path) for path in paths]
    assert len(manifest["source_archives"])==5
    with pytest.raises(FileExistsError):build_dataset([tmp_path/"archives"],settings(),tmp_path/"dataset")
