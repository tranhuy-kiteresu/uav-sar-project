"""Offline audit and paired uncertainty for a registered one-policy change."""
from __future__ import annotations
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from uav_sar.experiments.run_store import read_run
from uav_sar.experiments.metrics import audit_saved_run
from uav_sar.experiments.compare import paired_differences


def validate_design(control: dict, methods: list[str]) -> None:
    """Reject experiments that change more than the declared search-policy selector."""
    before,after=control["before_method"],control["after_method"]
    if control["factor"]!="search_policy" or before==after or len(methods)!=2 or set(methods)!={before,after}:
        raise ValueError("Controlled experiment must contain exactly before/after search policies")
    if not 0<=control["diagnostic_min_free_fraction"]<=1:
        raise ValueError("Invalid diagnostic map fraction")
    if not isinstance(control["bootstrap_repetitions"],int) or control["bootstrap_repetitions"]<1:
        raise ValueError("Positive bootstrap_repetitions required")


def paired_summary(values, repetitions: int, seed: int) -> dict:
    """Bootstrap independent environment-pair deltas, never telemetry samples."""
    values=np.asarray(values,dtype=float)
    if values.ndim!=1 or not np.isfinite(values).all():raise ValueError("Finite paired deltas required")
    if not len(values):return {"n_pairs":0,"mean_delta":None,"sample_std_delta":None,"percentile_95":None}
    rng=np.random.default_rng(seed)
    boot=rng.choice(values,size=(repetitions,len(values)),replace=True).mean(axis=1)
    return {"n_pairs":len(values),"mean_delta":float(values.mean()),
            "sample_std_delta":None if len(values)<2 else float(values.std(ddof=1)),
            "percentile_95":np.quantile(boot,[.025,.975]).tolist()}


def analyze_controlled(records: list[dict], cfg: dict, frame) -> dict:
    """Verify paired worlds/configs and summarize outcomes without running a UAV."""
    control=cfg["controlled_change"];before,after=control["before_method"],control["after_method"]
    validate_design(control,[before,after])
    groups={};violations=[];safe={before:0,after:0};attempts={method:sum(r["method"]==method for r in records) for method in (before,after)}
    for record in records:
        if record["status"]=="error" or not record.get("path"):continue
        saved=read_run(Path(record["path"]));meta=saved["metadata"];summary=saved["summary"] or {}
        key=(meta["scenario_id"],meta["seeds"]["environment"]);method=meta["method"]
        if method in groups.setdefault(key,{}):violations.append("Duplicate policy in pair "+str(key))
        groups[key][method]=saved
        if not audit_saved_run(saved)["consistent"]:violations.append("Archive accounting failed: "+meta["run_id"])
        reserve=meta["config"]["battery"]["capacity_wh"]*meta["config"]["battery"]["reserve_ratio"]
        returned=(summary.get("returned_to_base") is True and not summary.get("partial",True)
                  and summary.get("final_position")==saved["environment"]["base_station"]
                  and summary.get("battery_wh",-1)>=reserve-1e-7)
        safe[method]+=int(returned)
    pairs=[]
    expected={(record.get("scenario"),record["seed"]) for record in records}
    for key in sorted(expected):
        members=groups.get(key,{})
        if set(members)!={before,after}:
            violations.append("Missing saved policy/world in pair "+str(key))
            continue
        a,b=members[before],members[after];ma,mb=a["metadata"],b["metadata"]
        ea={k:v for k,v in a["environment"].items() if k!="run_id"};eb={k:v for k,v in b["environment"].items() if k!="run_id"}
        if ea!=eb:violations.append("Different world snapshots: "+str(key))
        ca,cb=deepcopy(ma["config"]),deepcopy(mb["config"])
        ca["experiments"].pop("method",None);cb["experiments"].pop("method",None)
        if ca!=cb:violations.append("More than one config factor differs: "+str(key))
        if (ma["code_version"]!=mb["code_version"] or ma["pair_key"]!=mb["pair_key"]
                or ma["study_group"]!=mb["study_group"]):violations.append("Source/pairing differs: "+str(key))
        for saved in (a,b):
            meta=saved["metadata"]
            expected=meta["seeds"]["environment"]+cfg["research"].get("planner_seed_offset",0)
            if meta["seeds"].get("planner_requested")!=expected:violations.append("Planner seed mapping differs: "+str(key))
        initial=[{k:v for k,v in saved["telemetry"][0].items() if k!="run_id"} for saved in (a,b)]
        if initial[0]!=initial[1]:violations.append("Initial UAV/detection state differs: "+str(key))
        grid=np.asarray(ea["grid"]);free=int((grid==0).sum());fraction=free/grid.size
        pairs.append({"scenario_id":key[0],"seed":key[1],"planner_seed_requested":ma["seeds"]["planner_requested"],
                      "before_run":ma["run_id"],"after_run":mb["run_id"],"free_cells":free,"free_fraction":fraction,
                      "diagnostic_small_map":fraction<control["diagnostic_min_free_fraction"],
                      "environment_sha256":hashlib.sha256(json.dumps(ea,sort_keys=True,allow_nan=False).encode()).hexdigest()})
    result={"change_id":control["id"],"factor":control["factor"],"before_method":before,"after_method":after,
            "design_valid":not violations,"violations":violations,"attempts":attempts,"complete_world_pairs":len(pairs),
            "python_errors":sum(r["status"]=="error" for r in records),"pairs":pairs,
            "safe_return_definition":"at base, returned flag true, finalized, battery >= reserve; denominator all registered attempts",
            "safe_return":{method:{"count":safe[method],"attempts":attempts[method],
                                   "rate":safe[method]/attempts[method] if attempts[method] else None} for method in (before,after)},
            "diagnostic_small_map_seeds":[p["seed"] for p in pairs if p["diagnostic_small_map"]],"metrics":{}}
    if violations or frame.empty:return result
    for (study,scenario_id),group in frame.groupby(["study_group","scenario_id"]):
        av=group[group.method==before].variant.unique();bv=group[group.method==after].variant.unique()
        if len(av)!=1 or len(bv)!=1:
            result["design_valid"]=False;result["violations"].append("Expected one variant per policy")
            continue
        metrics={}
        for metric in ("weighted_coverage","coverage","distance_m","time_s","energy_used_wh","distance_at_target_m","fitness"):
            values,diagnostics=paired_differences(group,av[0],bv[0],metric)
            metrics[metric]={**paired_summary(values.candidate_minus_baseline.to_numpy(),control["bootstrap_repetitions"],control["bootstrap_seed"]),"diagnostics":diagnostics}
        result["metrics"][scenario_id]={"study_group":study,"paired_deltas":metrics}
    return result
