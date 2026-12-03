"""Pre-register and execute the frozen research cohort; never replace failed seeds."""
from __future__ import annotations

import argparse
import json
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from concurrent.futures import ProcessPoolExecutor, as_completed

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))

from uav_sar.experiments.run_scenarios import load_experiment_config, run_case
from uav_sar.experiments.run_store import source_version, save_source_snapshot
from uav_sar.experiments.compare import catalog_runs, aggregate_runs, paired_differences
from uav_sar.utils.config import load_yaml
from uav_sar.experiments.controlled import validate_design, analyze_controlled


def save_progress(path: Path, records: list[dict]) -> None:
    """Atomically checkpoint the sequential cohort after every attempted mission."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(records,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    temporary.replace(path)


def main() -> int:
    """Freeze config/source before evaluation and save every success or error."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",default="configs/experiments_research.yaml")
    parser.add_argument("--mode",choices=["pilot","evaluation","validation"],default="evaluation")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    cfg=load_experiment_config([args.config])
    research=cfg["research"]
    count=research["evaluation_count"]
    if count < 30:
        parser.error("Research evaluation requires at least 30 seeds")
    evaluation=list(range(research["evaluation_start_seed"],research["evaluation_start_seed"]+count))
    pilot=research["pilot_seeds"]
    if set(pilot)&set(evaluation):
        parser.error("Pilot and evaluation seeds must be disjoint")
    validation=research.get("validation_seeds",[])
    if set(validation)&(set(pilot)|set(evaluation)):
        parser.error("Validation, pilot and evaluation seeds must be disjoint")
    if args.mode=="validation" and (not validation or not research.get("validation_scenarios")):
        parser.error("Validation needs validation_seeds and validation_scenarios")
    seeds=pilot if args.mode=="pilot" else (validation if args.mode=="validation" else evaluation)
    methods=research.get("pilot_methods",["m3"]) if args.mode=="pilot" else research.get("validation_methods",research["methods"]) if args.mode=="validation" else research["methods"]
    candidate=research.get("validation_candidate",research.get("candidate_method","m3")) if args.mode=="validation" else research.get("candidate_method","m3")
    if cfg.get("search_study") and (len(methods) != 2 or set(methods) != {"m2", "belief_search"}):
        parser.error("Search pilot/evaluation/validation must register both m2 and belief_search")
    offset=research.get("planner_seed_offset",0)
    if not isinstance(offset,int) or isinstance(offset,bool) or offset<0:
        parser.error("planner_seed_offset must be a nonnegative integer")
    control=cfg.get("controlled_change")
    if control:
        try:validate_design(control,methods)
        except ValueError as exc:parser.error(str(exc))
    workers=1 if args.mode=="pilot" else research.get("workers",1)
    if not isinstance(workers,int) or workers < 1:
        parser.error("workers must be a positive integer")
    cfg["research"]["workers_effective"]=workers
    if args.mode!="evaluation":
        cfg["experiments"]["profile"]=args.mode
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    base=Path(cfg["experiments"]["output_dir"])
    if not base.is_absolute():
        base=ROOT/base
    folder=args.output or base/("research_"+args.mode+"_"+stamp+"_"+uuid4().hex[:8])
    if not folder.is_absolute():
        folder=ROOT/folder
    folder.mkdir(parents=True,exist_ok=False)
    run_root=folder/"runs"
    run_root.mkdir()
    cfg["research"]["manifest_path"]=str(folder/"manifest.json")
    scenarios=[load_yaml(name) for name in research[
        "validation_scenarios" if args.mode=="validation" else "scenarios"]]
    source=source_version(ROOT)
    snapshot=save_source_snapshot(ROOT,folder/"source_snapshot.zip")
    manifest={"registered_at_utc":datetime.now(timezone.utc).isoformat(),"mode":args.mode,
              "config":cfg,"source_version":source,"seeds":seeds,"methods":methods,
              "scenarios":scenarios,"expected_runs":len(seeds)*len(methods)*len(scenarios),
              "planner_seeds":{str(seed):seed+offset for seed in seeds},
              "execution_workers":workers,"source_snapshot":snapshot,
              "candidate_method":candidate,"primary_metric":"victim_found_ratio" if cfg.get("search_study") else "weighted_coverage", "coverage_target":cfg["analysis"]["coverage_target"]}
    with (folder/"manifest.json").open("x",encoding="utf-8") as stream:
        json.dump(manifest,stream,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps({"registered":str(folder/"manifest.json"),"expected_runs":manifest["expected_runs"]},ensure_ascii=True),flush=True)
    if control:
        for role,method in (("before",control["before_method"]),("after",control["after_method"])):
            version_cfg=deepcopy(cfg);version_cfg.setdefault("experiments",{})["method"]=method
            version={"role":role,"method":method,"config":version_cfg,"source_version":source,
                     "environment_seeds":seeds,"planner_seeds":manifest["planner_seeds"],"scenarios":scenarios}
            with (folder/(role+"_version.json")).open("x",encoding="utf-8") as stream:
                json.dump(version,stream,ensure_ascii=False,indent=2,allow_nan=False)
    records=[]
    cases=[(cfg,scenario,seed,method,run_root/f"case_{index:04d}",seed+offset)
           for index,(scenario,seed,method) in enumerate(
               (scenario,seed,method) for scenario in scenarios for seed in seeds for method in methods)]
    def publish(item):
        records.append(item)
        save_progress(folder/"progress.json",records)
        print(json.dumps({"done":len(records),"total":manifest["expected_runs"],**item},ensure_ascii=True),flush=True)
    if workers==1:
        for case in cases:
            publish(run_case(*case))
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            futures={executor.submit(run_case,*case):case for case in cases}
            for future in as_completed(futures):
                case=futures[future]
                try:
                    item=future.result()
                except Exception as exc:
                    item={"seed":case[2],"method":case[3],"scenario":case[1].get("scenario_id"),
                          "status":"error","error":f"{type(exc).__name__}: {exc}"}
                publish(item)
    frame,read_errors=catalog_runs(run_root,cfg["analysis"]["coverage_target"])
    statistics=aggregate_runs(frame)
    statistics.to_csv(folder/"statistics.csv",index=False)
    comparisons={}
    if args.mode!="pilot" and not frame.empty:
        for (study,scenario_id),group in frame.groupby(["study_group","scenario_id"]):
            for baseline in (method for method in methods if method!=candidate):
                base_variants=group[group.method==baseline].variant.unique()
                candidates=group[group.method==candidate].variant.unique()
                if len(base_variants)==1 and len(candidates)==1:
                    for metric in ("weighted_coverage","coverage","distance_m","time_s","distance_at_target_m","fitness","risk_mean","energy_used_wh","replan_count"):
                        pairs,diagnostics=paired_differences(group,base_variants[0],candidates[0],metric)
                        prefix=f"{scenario_id}_{study[:8]}_" if frame.scenario_id.nunique()>1 else ""
                        name=f"{prefix}{candidate}_vs_{baseline}_{metric}"
                        pairs.to_csv(folder/(name+".csv"),index=False)
                        comparisons[name]={"scenario_id":scenario_id,"diagnostics":diagnostics,
                            "mean_candidate_minus_baseline":None if pairs.empty else float(pairs.candidate_minus_baseline.mean()),
                            "std_candidate_minus_baseline":None if len(pairs)<2 else float(pairs.candidate_minus_baseline.std(ddof=1))}
    controlled=analyze_controlled(records,cfg,frame) if control else None
    if controlled is not None:
        with (folder/"controlled_report.json").open("x",encoding="utf-8") as stream:
            json.dump(controlled,stream,ensure_ascii=False,indent=2,allow_nan=False)
        import pandas as pd
        pd.DataFrame(controlled["pairs"]).to_csv(folder/"controlled_pairs.csv",index=False)
    if cfg.get("search_study"):
        from uav_sar.experiments.search_metrics import analyze_search_records
        search_report = analyze_search_records(records, cfg)
        with (folder/"search_report.json").open("x", encoding="utf-8") as stream:
            json.dump(search_report, stream, ensure_ascii=False, indent=2, allow_nan=False)
    unchanged=source_version(ROOT)==source
    report={"mode":args.mode,"attempted_runs":len(records),"expected_runs":manifest["expected_runs"],
            "python_errors":sum(r["status"]=="error" for r in records),"read_errors":read_errors,
            "source_unchanged":unchanged,"comparisons":comparisons,
            "controlled_design_valid":None if controlled is None else controlled["design_valid"],
            "statistics":json.loads(statistics.to_json(orient="records"))}
    with (folder/"report.json").open("x",encoding="utf-8") as stream:
        json.dump(report,stream,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps({"report":str(folder/"report.json"),"attempted":len(records),"python_errors":report["python_errors"],"source_unchanged":unchanged},ensure_ascii=True),flush=True)
    return int(bool(report["python_errors"] or read_errors or not unchanged or (controlled is not None and not controlled["design_valid"])))


if __name__=="__main__":
    raise SystemExit(main())
