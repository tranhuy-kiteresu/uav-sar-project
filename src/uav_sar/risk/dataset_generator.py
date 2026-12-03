"""Build a retrospective, seed-grouped dataset without rewriting flight archives."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
from uav_sar.experiments.run_store import read_run
from uav_sar.risk.features import risk_class
from uav_sar.uav.sensors import ObservationDevice


def artifact_hash(path: Path) -> str:
    """Hash all four numeric/metadata artifacts; images do not define training data."""
    digest=hashlib.sha256()
    for name in ("metadata.json","environment.json","telemetry.csv","summary.json",
                 *(["observations.jsonl"] if (path/"observations.jsonl").is_file() else [])):
        digest.update(name.encode());digest.update((path/name).read_bytes())
    return digest.hexdigest()


def mission_rows(saved: dict, cfg: dict) -> list[dict]:
    """Label complete future windows; features only see packets available by now."""
    horizon=float(cfg["horizon_s"])
    if not np.isfinite(horizon) or horizon<=0:
        raise ValueError("horizon_s must be positive")
    meta=saved["metadata"]
    seed=int(meta["seeds"]["environment"])
    # One causal packet per physical time; trigger/final duplicate rows are not samples.
    physical={}
    for row in saved["telemetry"]:
        if row["action"] in {"initialize","move_scan","planning_hover","scan"} and str(row["action_success"]).lower() in {"true","1"}:
            physical.setdefault(float(row["time_s"]),row)
    rows=[physical[t] for t in sorted(physical)]
    if not rows:return []
    times=np.array([float(r["time_s"]) for r in rows])
    truth=np.array([float(r["environment_risk_at_uav"]) for r in rows])
    risk_class(truth,cfg["thresholds"])
    device=ObservationDevice(cfg["observation"],seed)
    result=[]
    for i,row in enumerate(rows):
        observation=device.observe(row,saved["environment"])
        now=times[i]
        if now+horizon>times[-1]+1e-9:continue
        end=int(np.searchsorted(times,now+horizon,side="right"))
        if end<=i+1:continue
        target=float(truth[i+1:end].max())
        result.append({"run_id":meta["run_id"],"mission_group":f"environment_seed:{seed}",
            "environment_seed":seed,"scenario_id":meta["scenario_id"],"method":meta["method"],
            "step":int(row["step"]),"time_s":now,**observation,
            "target_risk":target,"target_class":int(risk_class(target,cfg["thresholds"])),
            "label_window_end_s":now+horizon})
    return result


def assign_splits(frame: pd.DataFrame,cfg: dict) -> tuple[pd.DataFrame,dict]:
    """Group all policies/scenarios sharing a map seed; never split individual rows."""
    groups=sorted(frame.mission_group.unique())
    if len(groups)<5:raise ValueError("Need at least five independent seed groups")
    a,b=float(cfg["train_fraction"]),float(cfg["validation_fraction"])
    if not (0<a<1 and 0<b<1 and a+b<1):raise ValueError("Invalid split fractions")
    order=np.random.default_rng(cfg["split_seed"]).permutation(groups)
    n_train=int(len(groups)*a);n_val=int(len(groups)*b)
    if min(n_train,n_val,len(groups)-n_train-n_val)<1:raise ValueError("Empty split")
    mapping={g:("train" if i<n_train else "validation" if i<n_train+n_val else "test") for i,g in enumerate(order)}
    frame=frame.copy();frame["split"]=frame.mission_group.map(mapping)
    return frame,{split:sorted(g for g,s in mapping.items() if s==split) for split in ("train","validation","test")}


def build_dataset(roots: list[Path],cfg: dict,output: Path) -> tuple[pd.DataFrame,dict]:
    """Persist rows, exact archive provenance and fixed group assignment once."""
    if cfg.get("protocol")=="risk-observed-route-exposure-v2":
        from uav_sar.risk.learning_v2 import build_dataset_v2
        return build_dataset_v2(roots,cfg,output)
    output.mkdir(parents=True,exist_ok=False)
    rows=[];sources=[];skipped=[];seen=set()
    for root in roots:
        if not root.is_dir():raise FileNotFoundError(root)
        for metadata in sorted(root.rglob("metadata.json")):
            path=metadata.parent;saved=read_run(path);meta=saved["metadata"];summary=saved["summary"]
            if meta["run_id"] in seen:continue
            seen.add(meta["run_id"])
            if (meta.get("protocol")!="shared-wind-budget-rule-replan-v5" or not summary or
                    summary.get("partial",True) or meta["status"] not in {"completed","returned_early","failed"}):
                skipped.append({"path":str(path),"reason":"not a finalized launched v5 mission"});continue
            extracted=mission_rows(saved,cfg)
            rows.extend(extracted)
            sources.append({"run_id":meta["run_id"],"path":str(path.resolve()),"sha256":artifact_hash(path),"rows":len(extracted)})
    if not rows:raise ValueError("No eligible uncensored samples")
    frame,groups=assign_splits(pd.DataFrame(rows),cfg)
    frame.to_csv(output/"dataset.csv",index=False)
    manifest={"protocol":cfg["protocol"],"config":cfg,"source_archives":sources,"skipped":skipped,
              "groups":groups,"row_count":len(frame),"mission_count":frame.run_id.nunique(),
              "class_support":{s:{str(c):int(((frame.split==s)&(frame.target_class==c)).sum()) for c in range(4)} for s in groups},
              "dataset_sha256":hashlib.sha256((output/"dataset.csv").read_bytes()).hexdigest(),
              "target_scope":"sampled future executed path, policy conditional; not counterfactual risk"}
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2,allow_nan=False),encoding="utf-8")
    return frame,manifest
