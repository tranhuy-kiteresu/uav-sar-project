"""Paired defense experiment on held-out SAR environment maps and matched conditions."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import csv
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import random
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))

from run_sar_condition_study import CASES
from uav_sar.experiments.corpus_analysis import STRATEGIES
from uav_sar.experiments.mission_io import load_scene, mission_defaults
from uav_sar.experiments.mission_runtime import run_mission
from uav_sar.utils.config import load_yaml


SEED = 20261203
SCENARIOS = ("baseline","battery_limited","motor_heating","midflight_gust","poor_detection")
RETURNED = {"completed","returned_incomplete","returned_after_incident"}


@lru_cache(maxsize=1)
def inputs():
    return mission_defaults(ROOT)


def run_map(task):
    corpus,entry = task
    map_id = entry["map_id"]
    scene,layers,labels = load_scene(corpus,map_id)
    cfg,catalog,template,pack = inputs()
    rows = []
    for name in SCENARIOS:
        mission_overrides,conditions_overrides,battery_overrides = CASES[name]
        mission = deepcopy(template)
        mission.update(mission_overrides,mission_id=f"{map_id}-{name}")
        mission["conditions"].update(conditions_overrides)
        battery = dict(pack,**battery_overrides)
        for strategy in STRATEGIES:
            report = run_mission(dict(mission,search_mode=strategy),battery,scene,layers,labels,cfg,catalog)
            assert report["search_stop_rule"]=="unknown-victim-count"
            returned = report["status"] in RETURNED
            assert report["elapsed_s"]<=mission["max_duration_s"]+.001
            if returned:
                assert tuple(report["position_xy"])==tuple(scene["base_xy"])
                assert report["energy_left_wh"]>=report["reserve_wh"]-.0001
            else:
                assert not any(e["event_code"]=="LANDING" for e in report["events"])
            targets = report["victim_count"]
            detected = len(report["found"])
            assert 0<=detected<=targets and targets==8
            t4 = next((event["time_s"] for event in report["detections"] if event["total"]>=4),None)
            rows.append(dict(map_id=map_id,difficulty=entry["difficulty"],scenario=name,method=strategy,
                             seed=report["conditions"]["seed"],status=report["status"],
                             incident=report["incident"],returned=int(returned),
                             completed=int(report["status"]=="completed"),
                             all_detected_and_returned=int(detected==targets and returned),
                             detected=detected,targets=targets,coverage=report["coverage"],
                             time_to_4_s=t4,time_to_8_s=report["timing"]["all_detected_s"],
                             elapsed_s=report["elapsed_s"],search_s=report["timing"]["search_s"],
                             return_s=report["timing"]["return_s"],energy_used_wh=report["energy_used_wh"],
                             energy_left_wh=report["energy_left_wh"],reserve_wh=report["reserve_wh"]))
    return rows


def summarize(rows):
    t4 = [r["time_to_4_s"] for r in rows if r["time_to_4_s"] is not None]
    t8 = [r["time_to_8_s"] for r in rows if r["time_to_8_s"] is not None]
    returned = [r for r in rows if r["returned"]]
    return dict(runs=len(rows),status_counts=Counter(r["status"] for r in rows),
                mean_detected=mean(r["detected"] for r in rows),
                returned=len(returned),completed=sum(r["completed"] for r in rows),
                all_detected_and_returned=sum(r["all_detected_and_returned"] for r in rows),
                reached_4=len(t4),mean_time_to_4_reached_s=mean(t4) if t4 else None,
                reached_8=len(t8),mean_time_to_8_reached_s=mean(t8) if t8 else None,
                mean_elapsed_s=mean(r["elapsed_s"] for r in rows),
                mean_cover=mean(r["coverage"] for r in rows),
                mean_energy_left_returned_wh=mean(r["energy_left_wh"] for r in returned) if returned else None)


def comparisons(rows):
    reference = {(r["map_id"],r["scenario"]):r for r in rows if r["method"]=="sweep"}
    results = {}
    for method in ("priority","risk"):
        by_map = defaultdict(list)
        paired_time_delta = []
        for row in rows:
            if row["method"]!=method:
                continue
            base = reference[row["map_id"],row["scenario"]]
            by_map[row["map_id"]].append(row["detected"]-base["detected"])
            if row["time_to_4_s"] is not None and base["time_to_4_s"] is not None:
                paired_time_delta.append(row["time_to_4_s"]-base["time_to_4_s"])
        map_deltas = [mean(values) for values in by_map.values()]
        rng = random.Random(SEED)
        samples = sorted(mean(rng.choices(map_deltas,k=len(map_deltas))) for _ in range(4000))
        results[method] = dict(matched_cases=sum(map(len,by_map.values())),map_clusters=len(by_map),
                               mean_delta_detected=mean(map_deltas),
                               map_cluster_bootstrap_interval_95=[samples[99],samples[3899]],
                               matched_cases_both_reached_4=len(paired_time_delta),
                               mean_time_to_4_delta_s=mean(paired_time_delta) if paired_time_delta else None)
    return results


def write_json(path,data):
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus",type=Path,default=ROOT/load_yaml("experiments.yaml")["experiments"]["map_corpus"])
    parser.add_argument("--per-tier",type=int,default=4)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=4)
    args = parser.parse_args()
    if not 1<=args.per_tier<=34 or args.workers<1:
        parser.error("per-tier must be 1–34 and workers must be positive")
    original = (args.corpus/"manifest.json").read_bytes()
    index = json.loads(original)["maps"]
    rng = random.Random(SEED)
    selected = [entry for tier in ("easy","medium","hard")
                for entry in rng.sample([m for m in index if m["split"]=="test" and m["difficulty"]==tier],args.per_tier)]
    args.output.mkdir(parents=True,exist_ok=False)
    manifest = dict(protocol="paired-corpus-defense-v2",registered_at_utc=datetime.now(timezone.utc).isoformat(),
                    map_selection_seed=SEED,split="test",per_tier=args.per_tier,
                    corpus_manifest_sha256=hashlib.sha256(original).hexdigest(),
                    maps=[dict(map_id=m["map_id"],difficulty=m["difficulty"],files=m["files_sha256"]) for m in selected],
                    settings={name:CASES[name] for name in SCENARIOS},strategies=STRATEGIES,
                    primary_metric="number of detected victims",
                    search_stop_rule="unknown-victim-count",
                    completion_definition="full P1/P2 coverage and return without an incident",
                    planning_rule="AI advice disabled identically; same underlying runtime and sensor seed",
                    uncertainty_method="descriptive bootstrap resampling the map; five scenarios are repeated measurements",
                    expected_runs=len(selected)*len(SCENARIOS)*len(STRATEGIES))
    write_json(args.output/"manifest.json",manifest)
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        for batch in executor.map(run_map,[(args.corpus,entry) for entry in selected]):
            rows.extend(batch)
            print(f"{len(rows)}/{manifest['expected_runs']} finished",flush=True)
    keys = {(r["map_id"],r["scenario"],r["method"]) for r in rows}
    assert len(keys)==len(rows)==manifest["expected_runs"]
    with (args.output/"runs.csv").open("x",encoding="utf-8-sig",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report = dict(maps=len(selected),runs=len(rows),
                  by_method={method:summarize([r for r in rows if r["method"]==method]) for method in STRATEGIES},
                  by_scenario={scenario:{method:summarize([r for r in rows if r["method"]==method and r["scenario"]==scenario])
                                for method in STRATEGIES} for scenario in SCENARIOS},
                  comparisons_vs_sweep=comparisons(rows))
    write_json(args.output/"summary.json",report)
    print(json.dumps({"maps":report["maps"],"runs":report["runs"],"by_method":report["by_method"],
                      "comparisons_vs_sweep":report["comparisons_vs_sweep"]},ensure_ascii=True),flush=True)


if __name__=="__main__":
    main()
