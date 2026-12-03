"""Versioned environmental exposure datasets, grouped calibration and shadow evaluation."""
from __future__ import annotations
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import time
import numpy as np
import pandas as pd
from uav_sar.experiments.run_store import read_run
from uav_sar.experiments.metrics import audit_saved_run
from uav_sar.risk.dataset_generator import artifact_hash
from uav_sar.risk.features import feature_matrix,risk_class
from uav_sar.risk.observations import FEATURES_V2,RouteObservation,rule_probabilities,predict_shared
from uav_sar.risk.evaluate import evaluate_predictions,group_bootstrap

PROTOCOL="risk-observed-route-exposure-v2"


def extract_rows(saved,cfg,observations=None):
    """Label future truth independently of current causal feature records."""
    physical={float(r["time_s"]):r for r in saved["telemetry"]
              if r["action"] in {"initialize","move_scan","planning_hover","scan"}
              and str(r["action_success"]).lower() in {"true","1"}}
    times=np.array(sorted(physical));truth=np.array([float(physical[t]["environment_risk_at_uav"]) for t in times])
    if not len(times):return []
    risk_class(truth,cfg["thresholds"])
    episodes={};active=-1
    for i,t in enumerate(times):
        if truth[i]>=cfg["thresholds"][2]:
            if i==0 or truth[i-1]<cfg["thresholds"][2]:active+=1;episodes[active]=float(t)
        physical[t]={**physical[t],"episode":active if truth[i]>=cfg["thresholds"][2] else -1}
    local_only=observations is None
    if local_only:
        device=RouteObservation(cfg["observation"],saved["metadata"]["seeds"]["environment"],saved["environment"])
        observations=[]
        for t in times:
            device.capture(physical[t],np.zeros(np.shape(saved["environment"]["grid"])))
            observations.append(device.query([],physical[t]["phase"],int(physical[t]["step"])))
    rows=[];seen=set();meta=saved["metadata"]
    for observed in observations:
        now=float(observed["time_s"])
        if now in seen:raise ValueError("Duplicate observation decision timestamp")
        seen.add(now)
        packet_time=observed["packet_time_s"]
        if now not in physical or packet_time is not None and packet_time>now:
            raise ValueError("Future or unmatched observation packet")
        features=observed["features"]
        if set(features)!=set(FEATURES_V2) or not np.isfinite(list(features.values())).all():
            raise ValueError("Observation feature schema mismatch")
        if not local_only and observed["telemetry_step"]>int(physical[now]["step"]):
            # Fault/decision rows can follow a physical action at the same time.
            matching=[r for r in saved["telemetry"] if float(r["time_s"])==now and int(r["step"])==observed["telemetry_step"]]
            if not matching:raise ValueError("Observation step mismatch")
        end=now+cfg["horizon_s"]
        if end>times[-1]+1e-9:continue
        future=np.flatnonzero((times>now)&(times<=end))
        if not len(future):continue
        score=float(truth[future].max())
        ids=sorted({physical[times[i]]["episode"] for i in future if physical[times[i]]["episode"]>=0})
        rows.append({"run_id":meta["run_id"],"mission_group":"environment_seed:"+str(meta["seeds"]["environment"]),
          "environment_seed":meta["seeds"]["environment"],"scenario_family":meta.get("scenario_family",meta["scenario_id"]),
          "scenario_id":meta["scenario_id"],"method":meta["method"],"time_s":now,
          "step":observed["telemetry_step"],"packet_time_s":packet_time,
          "observation_mode":"local_only_development" if local_only else "recorded_observed_route",
          **features,"target_risk":score,"target_class":int(risk_class(score,cfg["thresholds"])),
          "label_window_end_s":end,"critical_episode_ids":json.dumps(ids),
          "critical_episode_onsets_s":json.dumps([episodes[i] for i in ids])})
    return rows


def build_dataset_v2(roots,cfg,output):
    """Require declared source hashes/protocol/generator, immutable mission split and logs."""
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    rows=[];sources=[];skipped=[];seen=set()
    split_for_seed={}
    for split,seeds in cfg["split_seeds"].items():
        for seed in seeds:
            if seed in split_for_seed:raise ValueError("Seed group overlaps splits")
            split_for_seed[seed]=split
    allowed=set(cfg["allowed_simulator_hashes"])
    for root in roots:
        if not Path(root).is_dir():raise FileNotFoundError(root)
        for marker in sorted(Path(root).rglob("metadata.json")):
            saved=read_run(marker.parent);m=saved["metadata"];summary=saved["summary"]
            if m["run_id"] in seen:raise ValueError("Duplicate source run_id")
            seen.add(m["run_id"])
            if m.get("protocol")!="current-state-internal-fault-rule-replan-v6":raise ValueError("Simulator protocol mismatch")
            if m.get("code_version",{}).get("sha256") not in allowed:raise ValueError("Unregistered simulator source")
            if saved["environment"].get("map_generation",{}).get("version")!="connected-quality-v2":
                raise ValueError("Map generator mismatch")
            seed=m["seeds"]["environment"]
            if seed not in split_for_seed:raise ValueError("Unregistered seed")
            split=split_for_seed[seed]
            if not summary or summary.get("partial",True) or m["status"] not in {"completed","returned_early","failed"}:
                skipped.append({"run_id":m["run_id"],"status":m["status"],"reason":"not finalized launched mission"});continue
            if not audit_saved_run(saved)["consistent"]:raise ValueError("Inconsistent source mission")
            log=marker.parent/"observations.jsonl"
            observed=[json.loads(l) for l in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else None
            if observed is None and split!="development":raise ValueError("Missing causal observation log")
            family=m.get("scenario_family",m["scenario_id"])
            if split!="development" and family not in cfg["split_families"][split]:raise ValueError("Unregistered scenario family")
            extracted=extract_rows(saved,cfg,observed)
            rows.extend({**row,"split":split} for row in extracted)
            sources.append({"run_id":m["run_id"],"path":str(marker.parent.resolve()),"sha256":artifact_hash(marker.parent),
               "simulator_source":m["code_version"],"simulator_protocol":m["protocol"],
               "map_generator":"connected-quality-v2","family":family,"split":split,
               "status":m["status"],"rows":len(extracted),"censored_or_unqueried":len(saved["telemetry"])-len(extracted)})
    if not rows:raise ValueError("No eligible v2 samples")
    frame=pd.DataFrame(rows)
    if frame.groupby("mission_group").split.nunique().max()!=1:raise ValueError("Mission split leakage")
    test_families=set(cfg["split_families"]["test"])
    if test_families & set().union(*(set(cfg["split_families"][s]) for s in ("train","validation","calibration"))):
        raise ValueError("Test scenario family leaked into fitting/calibration")
    for split in ("train","validation","calibration","test"):
        if not (frame.split==split).any():raise ValueError("Empty split: "+split)
    frame.to_csv(output/"dataset.csv",index=False)
    manifest={"protocol":PROTOCOL,"features":list(FEATURES_V2),"config":cfg,"row_count":len(frame),
      "mission_count":len(sources),"source_archives":sources,"skipped":skipped,
      "group_splits":{s:sorted(frame.loc[frame.split==s,"mission_group"].unique()) for s in frame.split.unique()},
      "class_support":{s:{str(c):int(((frame.split==s)&(frame.target_class==c)).sum()) for c in range(4)} for s in frame.split.unique()},
      "target_scope":"sampled future environmental executed-path exposure; not internal-fault or counterfactual risk",
      "dataset_sha256":hashlib.sha256((output/"dataset.csv").read_bytes()).hexdigest()}
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2,allow_nan=False),encoding="utf-8")
    return frame,manifest


def event_metrics(frame,probabilities):
    """Count observable Critical episodes and contiguous false alarms, not correlated rows."""
    p=np.asarray(probabilities).argmax(axis=1);episodes=defaultdict(list);false_episodes=0;seconds=0.
    work=frame.copy();work["prediction"]=p
    for run,g in work.groupby("run_id"):
        g=g.sort_values("time_s");seconds+=float(g.time_s.max()-g.time_s.min())
        false=(g.prediction.to_numpy()>=2)&(g.target_class.to_numpy()<2)
        false_episodes+=int((false & ~np.r_[False,false[:-1]]).sum())
        for row in g.itertuples():
            for eid,onset in zip(json.loads(row.critical_episode_ids),json.loads(row.critical_episode_onsets_s)):
                episodes[(run,eid)].append((onset,row.time_s,row.prediction==3))
    lead=[];missed=0
    for samples in episodes.values():
        alerts=[t for onset,t,pred in samples if pred]
        if not alerts:missed+=1
        else:lead.append(float(samples[0][0]-min(alerts)))
    return {"critical_episodes":len(episodes),"critical_episodes_missed":missed,
      "critical_episode_recall":None if not episodes else 1-missed/len(episodes),
      "lead_time_s_median":None if not lead else float(np.median(lead)),
      "false_alarm_episodes":false_episodes,"evaluation_hours":seconds/3600,
      "false_alarm_episodes_per_hour":None if seconds<=0 else false_episodes/(seconds/3600)}


def train_v2(frame,cfg,output):
    """Fixed models: fit train, calibrate separate missions, choose validation, test once."""
    import joblib,sklearn,xgboost
    from sklearn.tree import DecisionTreeClassifier
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.frozen import FrozenEstimator
    from sklearn.utils.class_weight import compute_sample_weight
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    groups={s:set(frame.loc[frame.split==s,"mission_group"]) for s in ("train","validation","calibration","test")}
    for a in groups:
        for b in groups:
            if a!=b and groups[a]&groups[b]:raise ValueError("Mission groups leak")
    parts={s:frame[frame.split==s].copy() for s in groups}
    if any(part.empty for part in parts.values()):raise ValueError("Empty learning split")
    test_families=set(parts["test"].scenario_family)
    if test_families & set().union(*(set(parts[k].scenario_family) for k in ("train","validation","calibration"))):
        raise ValueError("Test family leaks into model fitting/calibration")
    if set(parts["train"].target_class)!=set(range(4)):raise ValueError("Training needs all four classes; no synthetic class injection")
    constructors={"decision_tree":DecisionTreeClassifier,"random_forest":RandomForestClassifier,
                  "xgboost":xgboost.XGBClassifier}
    models={};validation={};raw_validation={};seed=cfg["models"]["random_state"]
    matrix=lambda part:feature_matrix(part,FEATURES_V2)
    def predict(model,part):
        return predict_shared(model,part,cfg["observation"]["max_age_s"])
    for name,ctor in constructors.items():
        model=ctor(random_state=seed,**cfg["models"][name])
        kw={"sample_weight":compute_sample_weight("balanced",parts["train"].target_class)} if name=="xgboost" else {}
        model.fit(matrix(parts["train"]),parts["train"].target_class,**kw)
        raw_validation[name]=evaluate_predictions(parts["validation"].target_class,predict(model,parts["validation"]))
        calibrated=CalibratedClassifierCV(FrozenEstimator(model),method="sigmoid")
        calibrated.fit(matrix(parts["calibration"]),parts["calibration"].target_class)
        models[name]=calibrated
        validation[name]=evaluate_predictions(parts["validation"].target_class,predict(calibrated,parts["validation"]))
        joblib.dump({"features":FEATURES_V2,"estimator":calibrated,"protocol":PROTOCOL,
                     "thresholds":cfg["thresholds"],"horizon_s":cfg["horizon_s"],"max_age_s":cfg["observation"]["max_age_s"],"calibrated":True},output/(name+".joblib"))
    selected=max(validation,key=lambda name:validation[name]["macro_f1"])
    (output/"selection.json").write_text(json.dumps({"selected":selected,"criterion":"validation macro F1 after separate calibration","validation":validation}),encoding="utf-8")
    test=parts["test"];reports={};predictions=test[["run_id","mission_group","scenario_family","method","time_s","target_class"]].copy()
    for name,model in models.items():
        p=predict(model,test);reports[name]={**evaluate_predictions(test.target_class,p),"events":event_metrics(test,p)}
        predictions[name]=p.argmax(axis=1)
    for name,p in {"persistence":np.eye(4)[risk_class(test.local_risk.to_numpy(),cfg["thresholds"])],
                   "observed_route_rule":rule_probabilities(test,cfg["thresholds"],cfg["observation"]["max_age_s"])}.items():
        # Both rule baselines apply the same no-observation fallback as the models.
        stale=(test.observation_missing.to_numpy()>0)|(test.observation_age_s.to_numpy()>cfg["observation"]["max_age_s"])
        p[stale]=np.eye(4)[3]
        reports[name]={**evaluate_predictions(test.target_class,p),"events":event_metrics(test,p)}
        predictions[name]=p.argmax(axis=1)
    p=predict(models[selected],test)
    reports[selected]["group_bootstrap"]=group_bootstrap(test.target_class,p,test.mission_group,cfg["bootstrap_repetitions"],cfg["split_seed"])
    latency=[]
    for i in range(min(cfg["latency_packets"],len(test))):
        start=time.perf_counter();predict(models[selected],test.iloc[[i]]);latency.append((time.perf_counter()-start)*1000)
    p95=float(np.quantile(latency,.95));gate=cfg["promotion"];metric=reports[selected];blockers=[]
    for key,ok in {"critical_recall":metric["critical_recall"] is not None and metric["critical_recall"]>=gate["critical_recall_min"],
       "false_alarm":metric["high_critical_false_alarm_rate"] is not None and metric["high_critical_false_alarm_rate"]<=gate["high_critical_false_alarm_max"],
       "critical_episode_support":metric["events"]["critical_episodes"]>=gate["min_critical_episodes"],
       "single_packet_latency":p95<=gate["p95_single_packet_ms_max"]}.items():
        if not ok:blockers.append(key)
    robustness={}
    for name in ("outage","stale"):
        modified=test.copy()
        modified["observation_missing"]=1. if name=="outage" else 0.
        modified["observation_age_s"]=cfg["observation"]["max_age_s"]+1
        q=predict(models[selected],modified)
        robustness[name]={**evaluate_predictions(test.target_class,q),"fallback_rows":len(modified)}
    predictions.to_csv(output/"shadow_predictions.csv",index=False)
    return {"protocol":PROTOCOL,"selected_model":selected,"validation":validation,"raw_validation":raw_validation,
      "test_models_and_rules":reports,"class_probabilities_calibrated":True,"calibration":"sigmoid; disjoint mission groups",
      "robustness":robustness,"p95_single_packet_ms":p95,"offline_gates_passed":not blockers,"offline_gate_failures":blockers,
      "m4_enabled":False,"mission_benefit_demonstrated":False,
      "promotion_blockers":[*blockers,"No independently registered prospective closed-loop AI-versus-rule trial"],
      "versions":{"sklearn":sklearn.__version__,"xgboost":xgboost.__version__,
        "numpy":np.__version__,"pandas":pd.__version__},
      "scope":"same-packet predictive comparison and offline shadow; no control benefit claimed"}
