"""One-factor control, independent seed namespaces and paired reporting."""
from copy import deepcopy
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import subprocess
import sys
import numpy as np
import pytest
import yaml
from uav_sar.experiments.run_scenarios import load_experiment_config,run_case
from uav_sar.experiments.run_store import read_run
from uav_sar.experiments.compare import catalog_runs
from uav_sar.experiments.controlled import analyze_controlled,paired_summary,validate_design
from uav_sar.utils.config import load_yaml
ROOT=Path(__file__).resolve().parents[1]


def settings():
    cfg=load_experiment_config(["experiments_before_after.yaml"])
    cfg["map"].update(width=6,height=6,obstacle_density=0)
    cfg["zones"].update(p1_count=1,p1_radius=[1,1],p2_margin=1)
    cfg["victims"].update(count=1,min_separation=1)
    cfg["battery"]["capacity_wh"]=2.
    cfg["controlled_change"]["bootstrap_repetitions"]=25
    return cfg


def saved_pairs(root):
    cfg=settings();scenario=load_yaml("scenarios/s01_static_clear.yaml");records=[]
    for seed in (42,43):
        for method in ("greedy","m2"):
            records.append(run_case(cfg,scenario,seed,method,root/f"{seed}_{method}",seed+100000))
    frame,errors=catalog_runs(root);assert not errors
    return cfg,records,frame


def test_paired_summary_preserves_missing_n_and_bootstraps_pairs():
    missing=paired_summary([],25,7)
    assert missing["n_pairs"]==0 and missing["mean_delta"] is None
    result=paired_summary([-2,-1,0,1,2],200,7)
    assert result["mean_delta"]==0 and result["n_pairs"]==5
    assert result["sample_std_delta"]==pytest.approx(np.sqrt(2.5))
    assert result==paired_summary([-2,-1,0,1,2],200,7)
    assert result["percentile_95"][0]<=0<=result["percentile_95"][1]
    with pytest.raises(ValueError):paired_summary([float("nan")],25,7)


def test_design_rejects_additional_policies_or_other_factor():
    control=settings()["controlled_change"]
    validate_design(control,["greedy","m2"])
    with pytest.raises(ValueError):validate_design(control,["greedy","m2","m3"])
    control["factor"]="multiple_factors"
    with pytest.raises(ValueError):validate_design(control,["greedy","m2"])


@pytest.mark.parametrize("method,used",[("m1",True),("m2",False)])
def test_algorithm_seed_separate_from_world_seed_without_faking_rng_usage(tmp_path,method,used):
    cfg=settings();scenario=load_yaml("scenarios/s01_static_clear.yaml")
    result=run_case(cfg,scenario,42,method,tmp_path/"case",9876)
    assert result["status"]!="error"
    metadata=read_run(result["path"])["metadata"]
    assert metadata["seeds"]["environment"]==42
    assert metadata["seeds"]["planner_requested"]==9876
    assert metadata["planner_rng_used"] is used
    assert metadata["seeds"]["planner"]==(9876 if used else None)


def test_controlled_audit_preserves_worlds_seed_mapping_and_attempts(tmp_path):
    cfg,records,frame=saved_pairs(tmp_path)
    report=analyze_controlled(records,cfg,frame)
    assert report["design_valid"] and report["complete_world_pairs"]==2
    assert report["attempts"]=={"greedy":2,"m2":2}
    assert all(item["rate"]==1 for item in report["safe_return"].values())
    assert report["metrics"]["S01"]["paired_deltas"]["distance_m"]["n_pairs"]==2
    assert {pair["planner_seed_requested"] for pair in report["pairs"]}=={100042,100043}


@pytest.mark.parametrize("change",["world","fitness"])
def test_world_or_second_factor_change_invalidates_controlled_conclusion(tmp_path,change):
    cfg,records,frame=saved_pairs(tmp_path)
    path=Path(records[1]["path"])/("environment.json" if change=="world" else "metadata.json")
    content=json.loads(path.read_text(encoding="utf-8"))
    if change=="world":content["victims"][0]["x"]+=1
    else:content["config"]["weights"]["w1_distance"]+=.01
    path.write_text(json.dumps(content),encoding="utf-8")
    report=analyze_controlled(records,cfg,frame)
    assert not report["design_valid"] and report["violations"] and not report["metrics"]


def test_failure_is_retained_in_attempts_not_silently_replaced(tmp_path):
    cfg,records,frame=saved_pairs(tmp_path)
    records[1]={"seed":42,"method":"m2","scenario":"S01","status":"error","error":"test failure"}
    report=analyze_controlled(records,cfg,frame)
    assert report["python_errors"]==1 and report["attempts"]["m2"]==2
    assert report["safe_return"]["m2"]["rate"]==.5
    assert not report["design_valid"] and report["complete_world_pairs"]==1


def test_windows_spawn_worker_accepts_explicit_algorithm_seed(tmp_path):
    cfg=settings();scenario=load_yaml("scenarios/s01_static_clear.yaml")
    with ProcessPoolExecutor(max_workers=1) as pool:
        result=pool.submit(run_case,cfg,scenario,42,"m1",tmp_path/"spawn",100042).result(timeout=60)
    metadata=read_run(result["path"])["metadata"]
    assert metadata["seeds"]["planner"]==100042 and metadata["seeds"]["environment"]==42


def test_pilot_saves_before_after_versions_and_exactly_one_factor(tmp_path):
    cfg=settings();config=tmp_path/"controlled.yaml";config.write_text(yaml.safe_dump(cfg),encoding="utf-8")
    output=tmp_path/"cohort"
    result=subprocess.run([sys.executable,"-B",str(ROOT/"scripts/run_research.py"),"--config",str(config),"--mode","pilot","--output",str(output)],capture_output=True,text=True,encoding="utf-8")
    assert result.returncode==0,result.stderr
    before=json.loads((output/"before_version.json").read_text(encoding="utf-8"))
    after=json.loads((output/"after_version.json").read_text(encoding="utf-8"))
    assert before["source_version"]==after["source_version"]
    assert before["method"]=="greedy" and after["method"]=="m2"
    a,b=deepcopy(before["config"]),deepcopy(after["config"])
    a["experiments"].pop("method");b["experiments"].pop("method");assert a==b
    report=json.loads((output/"controlled_report.json").read_text(encoding="utf-8"))
    assert report["design_valid"] and report["complete_world_pairs"]==2
    assert report["attempts"]=={"greedy":2,"m2":2}
