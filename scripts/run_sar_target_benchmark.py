"""Compare all three SAR strategies at a predeclared detection target."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from random import Random
from statistics import mean, median

from run_sar_overview_benchmark import ROOT, inputs
from uav_sar.experiments.corpus_analysis import STRATEGIES
from uav_sar.experiments.mission_io import load_scene
from uav_sar.experiments.mission_runtime import run_mission
from uav_sar.utils.config import load_yaml


def run_map(task: tuple[str, int, dict]) -> list[dict]:
    """Run independent sorties under the same conditions, then score their detections."""
    profile, target, entry = task
    corpus, cfg, failures, mission, battery, _, _ = inputs(profile)
    scene, layers, labels = load_scene(corpus, entry["map_id"])
    rows = []
    for strategy in STRATEGIES:
        report = run_mission(dict(mission, search_mode=strategy), battery, scene, layers, labels, cfg, failures)
        if report["search_stop_rule"] != "unknown-victim-count":
            raise ValueError("The scoring target must not control the flight.")
        detected = len(report["found"])
        targets = len(labels["victims"])
        if report["victim_count"] != targets or targets < target:
            raise ValueError(f"Wrong target count on {entry['map_id']}")
        time_at_target = next((event["time_s"] for event in report["detections"]
                               if event["total"] >= target), None)
        returned = (report["stages"][-1]["phase"] == "landed"
                    and tuple(report["position_xy"]) == tuple(scene["base_xy"]))
        rows.append(dict(map_id=entry["map_id"], difficulty=entry["difficulty"], strategy=strategy,
                         seed=report["conditions"]["seed"], status=report["status"], detected=detected,
                         targets=targets, time_at_target_s=time_at_target,
                         time_to_all_s=report["timing"]["all_detected_s"],
                         returned=returned, all_found_and_returned=detected == targets and returned,
                         elapsed_s=report["elapsed_s"], coverage=report["coverage"]))
    return rows


def summarize(rows: list[dict]) -> dict:
    """Count missed targets in rates; average detection times among reached outcomes only."""
    reached = [row["time_at_target_s"] for row in rows if row["time_at_target_s"] is not None]
    full_return = [row["elapsed_s"] for row in rows if row["all_found_and_returned"]]
    return dict(maps=len(rows), reached=len(reached), returned=sum(row["returned"] for row in rows),
                mean_detected=mean(row["detected"] for row in rows),
                mean_time_at_target_s=mean(reached) if reached else None,
                all_found_and_returned=len(full_return),
                mean_full_return_s=mean(full_return) if full_return else None)


def paired_time(rows: list[dict], baseline: str, challenger: str, samples: int, seed: int) -> dict:
    """Subtract times within each map reached by both strategies."""
    reference = {row["map_id"]:row["time_at_target_s"] for row in rows if row["strategy"] == baseline}
    candidate = {row["map_id"]:row["time_at_target_s"] for row in rows if row["strategy"] == challenger}
    if reference.keys() != candidate.keys():
        raise ValueError("Unmatched map pairs")
    deltas = [value-reference[key] for key,value in candidate.items()
              if value is not None and reference[key] is not None]
    result = dict(baseline=baseline, challenger=challenger, pairs=len(reference), both=len(deltas),
                  only_baseline=sum(value is not None and candidate[key] is None for key,value in reference.items()),
                  only_challenger=sum(value is not None and reference[key] is None for key,value in candidate.items()),
                  neither=sum(value is None and candidate[key] is None for key,value in reference.items()),
                  mean_delta_s=mean(deltas) if deltas else None,
                  median_delta_s=median(deltas) if deltas else None,
                  challenger_faster=sum(delta<0 for delta in deltas),
                  baseline_faster=sum(delta>0 for delta in deltas),
                  ties=sum(delta==0 for delta in deltas))
    if len(deltas)>1:
        rng=Random(seed)
        bootstrap=sorted(mean(rng.choices(deltas, k=len(deltas))) for _ in range(samples))
        result["interval_95_s"]=[bootstrap[int(.025*(samples-1))],bootstrap[int(.975*(samples-1))]]
    return result


def write_json(path, value) -> None:
    """Persist a JSON artifact with deterministic formatting."""
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+chr(10), encoding="utf-8")


def main() -> None:
    """Register settings before flight and produce per-map and paired benchmark results."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers",type=int,default=8)
    args=parser.parse_args()
    if args.workers<1:
        parser.error("--workers must be positive")
    settings=load_yaml("experiments.yaml")["experiments"]["target_benchmark"]
    profile,target,split=settings["profile"],settings["target"],settings["split"]
    corpus,_,_,mission,battery,_,_=inputs(profile)
    source=(corpus/"manifest.json").read_bytes()
    maps=[row for row in json.loads(source)["maps"] if row["split"]==split]
    seed=mission["conditions"]["seed"]
    destination=ROOT/settings["output"]
    destination.mkdir(parents=True,exist_ok=False)
    protocol=dict(protocol="sar-paired-detection-target-v1", target=target, profile=profile, split=split,
                  created_at_utc=datetime.now(timezone.utc).isoformat(),
                  corpus_manifest_sha256=sha256(source).hexdigest(), sensor_seed=seed,
                  search_stop_rule="unknown-victim-count", mission=mission, battery=battery,
                  maps=[dict(map_id=row["map_id"],difficulty=row["difficulty"]) for row in maps],
                  expected_runs=len(maps)*len(STRATEGIES), bootstrap_samples=settings["bootstrap_samples"])
    write_json(destination/"manifest.json",protocol)
    rows=[]
    with ProcessPoolExecutor(max_workers=args.workers) as workers:
        for batch in workers.map(run_map,((profile,target,entry) for entry in maps),chunksize=2):
            rows.extend(batch)
            if len(rows)%30==0 or len(rows)==protocol["expected_runs"]:
                print(f"{len(rows)}/{protocol['expected_runs']} lượt",flush=True)
    if len({(row["map_id"],row["strategy"]) for row in rows})!=protocol["expected_runs"]:
        raise ValueError("Incomplete or duplicate map runs")
    with (destination/"runs.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    by_strategy={key:summarize([row for row in rows if row["strategy"]==key]) for key in STRATEGIES}
    method_pairs=(("sweep","priority"),("sweep","risk"),("priority","risk"))
    paired=[paired_time(rows,a,b,settings["bootstrap_samples"],seed) for a,b in method_pairs]
    summary=dict(target=target, maps=len(maps), runs=len(rows), by_strategy=by_strategy, paired=paired)
    write_json(destination/"summary.json",summary)
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
