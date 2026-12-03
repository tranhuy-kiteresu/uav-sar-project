"""Collect frozen observed missions, build strict v2 data and evaluate shadow AI."""
from __future__ import annotations
from concurrent.futures import ProcessPoolExecutor,as_completed
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
import argparse
import json
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from uav_sar.experiments.run_scenarios import load_experiment_config,run_case
from uav_sar.experiments.run_store import source_version,save_source_snapshot
from uav_sar.risk.dataset_generator import build_dataset,artifact_hash
from uav_sar.risk.learning_v2 import train_v2
from uav_sar.utils.config import load_yaml


def make_scenario(family,seed,cfg):
    """Fixed exogenous families; never condition a hazard on a flown or hidden-victim route."""
    c=cfg["scenario_generator"];family_index={"disk_onset":0,"disk_pulse":1,"double_onset":2}[family]
    rng=np.random.default_rng(np.random.SeedSequence([c["seed"],seed,family_index]))
    def event(start):
        return {"type":"danger_zone","start":float(start),"end":None,
          "center":[int(rng.integers(*c["x_range"])),int(rng.integers(*c["y_range"]))],
          "radius":int(rng.integers(*c["radius_range"])),"risk":float(rng.choice(c["risk_levels"]))}
    start=float(rng.uniform(*c["start_range_s"]));events=[event(start)]
    if family=="disk_pulse":events[0]["end"]=start+float(rng.uniform(*c["pulse_duration_s"]))
    if family=="double_onset":events.append(event(start+float(rng.uniform(*c["second_start_offset_s"]))))
    return {"scenario_id":family+"_"+str(seed),"scenario_family":family,
      "weather":{"wind_speed_profile":"constant","wind_speed":c["wind_m_s"],
       "wind_dir_deg":c["wind_direction_deg"],"temperature":c["temperature_c"]},"dynamic_events":events,"faults":{}}


def atomic_json(path,value):
    """Persist study checkpoints without truncating an earlier complete checkpoint."""
    temp=path.with_suffix(".tmp");temp.write_text(json.dumps(value,indent=2,allow_nan=False),encoding="utf-8");temp.replace(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",default="configs/risk_learning_v2.yaml")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args();cfg=load_yaml(Path(args.config).resolve())
    folder=args.output or ROOT/cfg["output_dir"]/("observed_v2_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_")+uuid4().hex[:8])
    if not folder.is_absolute():folder=ROOT/folder
    folder.mkdir(parents=True,exist_ok=False)
    source=source_version(ROOT);snapshot=save_source_snapshot(ROOT,folder/"source_snapshot.zip")
    old_manifest=json.loads((ROOT/cfg["development_manifest"]).read_text(encoding="utf-8"))
    cfg["allowed_simulator_hashes"]=[source["sha256"],old_manifest["source_version"]["sha256"]]
    simulation=load_experiment_config([cfg["simulation_config"]])
    simulation["experiments"]["profile"]="risk_observed_route_v2"
    simulation["risk_observation"]=deepcopy(cfg["observation"])
    simulation["research"]["workers_effective"]=cfg["workers"]
    cfg["archive_roots"]=[str(folder/"missions"),*cfg["development_archive_roots"]]
    cases=[]
    for split,families in cfg["split_families"].items():
        for family in families:
            for seed in cfg["split_seeds"][split]:
                scenario=make_scenario(family,seed,cfg)
                for method in cfg["methods"]:
                    cases.append((simulation,scenario,seed,method,folder/"missions"/f"case_{len(cases):04d}",seed+cfg["planner_seed_offset"]))
    if any(set(cfg["split_seeds"][a])&set(cfg["split_seeds"][b]) for a in cfg["split_seeds"] for b in cfg["split_seeds"] if a!=b):
        raise ValueError("Overlapping registered seed splits")
    registration={"registered_at_utc":datetime.now(timezone.utc).isoformat(),"source":source,
      "snapshot":snapshot,"config":cfg,"expected_new_missions":len(cases),
      "case_registry":[{"seed":c[2],"method":c[3],"scenario":c[1]} for c in cases]}
    atomic_json(folder/"registration.json",registration)
    print(json.dumps({"registered":str(folder),"expected_new_missions":len(cases)}),flush=True)
    records=[]
    with ProcessPoolExecutor(max_workers=cfg["workers"]) as pool:
        futures={pool.submit(run_case,*case):case for case in cases}
        for future in as_completed(futures):
            case=futures[future]
            try:
                item=future.result()
            except Exception as exc:
                item={"status":"error","seed":case[2],"method":case[3],"scenario":case[1]["scenario_id"],
                      "error":f"{type(exc).__name__}: {exc}"}
            records.append(item);atomic_json(folder/"progress.json",records)
            if len(records)%20==0 or len(records)==len(cases):
                print(json.dumps({"done":len(records),"total":len(cases),"errors":sum(r["status"]=="error" for r in records)}),flush=True)
    if any(r["status"]=="error" for r in records):
        atomic_json(folder/"error.json",{"reason":"Collection errors retained; no training attempted"});return 1
    try:
        frame,manifest=build_dataset([Path(p) if Path(p).is_absolute() else ROOT/p for p in cfg["archive_roots"]],cfg,folder/"dataset")
        print(json.dumps({"dataset_rows":len(frame),"class_support":manifest["class_support"]}),flush=True)
        report=train_v2(frame,cfg,folder/"models")
    except Exception as exc:
        atomic_json(folder/"error.json",{"reason":"Dataset/training failed; no M4 promotion", "error":f"{type(exc).__name__}: {exc}"})
        raise
    report["source_unchanged"]=source_version(ROOT)==source
    report["archives_unchanged"]=all(artifact_hash(Path(a["path"]))==a["sha256"] for a in manifest["source_archives"])
    report["dataset_sha256"]=manifest["dataset_sha256"]
    atomic_json(folder/"report.json",report)
    (folder/"models"/"model_card.md").write_text(
      "# Environmental exposure — shadow only\n\nSelected: "+report["selected_model"]+
      "\nFuture15s executed-policy exposure; no internal failure or accident probability.\n"+
      "Separate mission groups for training, calibration, validation and family-heldout test.\n"+
      "No AI control; no demonstrated mission benefit. See ../report.json.\n",encoding="utf-8")
    print(json.dumps({"report":str(folder/"report.json"),"selected":report["selected_model"],
      "offline_gates_passed":report["offline_gates_passed"],"failures":report["offline_gate_failures"],"m4_enabled":False}),flush=True)
    return int(not report["source_unchanged"] or not report["archives_unchanged"])


if __name__=="__main__":raise SystemExit(main())
