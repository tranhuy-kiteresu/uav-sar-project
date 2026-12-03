"""Run matched adverse SAR scenarios across the original easy, medium and hard maps."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import csv
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))

from uav_sar.experiments.mission_io import load_advice_model, load_scene, mission_defaults
from uav_sar.experiments.mission_runtime import run_mission
from uav_sar.utils.config import load_yaml


CASES = {
    "baseline": ({},{},{}),
    "favorable": ({"max_duration_s":1800,"speed_m_s":8.},
                  {"wind_scale":.55,"motor_load":.65,"detection_probability":.98},{"design_capacity_wh":120.}),
    "sector_search": ({"search_area_xyxy":[0,0,19,19],"max_duration_s":1200},
                      {"wind_scale":.75,"detection_probability":.98},{}),
    "battery_blocked": ({},{},{"remaining_percent":15.}),
    "battery_limited": ({},{},{"remaining_percent":34.}),
    "motor_heating": ({},{"motor_start_c":68.,"motor_load":2.2},{}),
    "midflight_gust": ({},{"gust_at_s":60.,"gust_duration_s":80.,"gust_m_s":5.},{}),
    "poor_detection": ({},{"detection_probability":.25},{}),
}


@lru_cache(maxsize=1)
def defaults():
    return (*mission_defaults(ROOT),load_advice_model(ROOT))


def run_map(task):
    corpus,entry = task
    scene,layers,labels = load_scene(corpus,entry["map_id"])
    cfg,catalog,template,battery_template,model = defaults()
    reports = []
    for name,(mission_options,conditions,battery_options) in CASES.items():
        mission = deepcopy(template)
        mission.update(mission_options,map_id=entry["map_id"],mission_id=f"{entry['map_id']}-{name}")
        mission["conditions"].update(conditions)
        battery = dict(battery_template,**battery_options)
        report = run_mission(mission,battery,scene,layers,labels,cfg,catalog,model)
        if report["status"] in {"completed","returned_incomplete","returned_after_incident"}:
            assert tuple(report["position_xy"])==tuple(scene["base_xy"])
            assert report["energy_left_wh"]>=report["reserve_wh"]-.0001
        if report["status"] in {"preflight_rejected","aborted_in_place"}:
            assert not any(e["event_code"]=="LANDING" for e in report["events"])
        assert report["elapsed_s"]<=mission["max_duration_s"]+.001
        assert abs(sum(report["timing"][k] for k in ("search_s","return_s"))-report["elapsed_s"])<=.002
        assert report["status"]!="completed" or report["coverage"]==1.0
        report["test_case"] = name
        report["map_difficulty"] = entry["difficulty"]
        report["initial_battery_percent"] = battery["remaining_percent"]
        reports.append(report)
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus",type=Path,default=ROOT/load_yaml("experiments.yaml")["experiments"]["map_corpus"])
    parser.add_argument("--per-tier",type=int,default=4)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=4)
    args = parser.parse_args()
    if not 1<=args.per_tier<=333 or args.workers<1:
        parser.error("per-tier must be 1–333 and workers must be positive")
    index = json.loads((args.corpus/"manifest.json").read_text(encoding="utf8"))["maps"]
    selected = [item for tier in ("easy","medium","hard")
                for item in [row for row in index if row["difficulty"]==tier][:args.per_tier]]
    if len(selected)!=args.per_tier*3:
        parser.error("Corpus lacks enough maps in one or more difficulty tiers")
    args.output.mkdir(parents=True,exist_ok=False)
    outcomes = Counter()
    by_case = {key:Counter() for key in CASES}
    runs = 0
    with ((args.output/"missions.jsonl").open("x",encoding="utf8") as detail,
          (args.output/"summary.csv").open("x",encoding="utf-8-sig",newline="") as overview,
          ProcessPoolExecutor(max_workers=args.workers) as pool):
        writer = None
        for batch in pool.map(run_map,[(args.corpus,item) for item in selected]):
            for report in batch:
                runs += 1
                outcomes[report["status"]] += 1
                by_case[report["test_case"]][report["status"]] += 1
                timing = report["timing"]
                row = dict(map_id=report["map_id"],map_difficulty=report["map_difficulty"],
                           test_case=report["test_case"],status=report["status"],incident=report["incident"],
                           initial_battery_percent=report["initial_battery_percent"],
                           initial_usable_wh=report["initial_usable_wh"],search_area_xyxy=str(report["search_area_xyxy"]),
                           detected=len(report["found"]),
                           targets=report["victim_count"],elapsed_s=report["elapsed_s"],**timing,
                           energy_left_wh=report["energy_left_wh"],decision=report["postflight_review"]["decision"])
                if writer is None:
                    writer = csv.DictWriter(overview,fieldnames=list(row))
                    writer.writeheader()
                writer.writerow(row)
                detail.write(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
            print(f"{runs}/{len(selected)*len(CASES)} sorties",flush=True)
    # Compare every saved corpus file with the existing hashes, including maps not sampled.
    verified = sum(1 for item in index for name,expected in item["files_sha256"].items()
                   if hashlib.sha256((args.corpus/item["path"]/name).read_bytes()).hexdigest()==expected)
    assert verified==sum(len(item["files_sha256"]) for item in index), "Corpus validation failed"
    summary = dict(maps=len(selected),runs=runs,outcomes=outcomes,by_case=by_case,
                   corpus_verified_files=verified,map_ids=[item["map_id"] for item in selected],
                   purpose="curated stress-test set, not a field prevalence estimate")
    (args.output/"summary.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf8")
    print(json.dumps(summary,ensure_ascii=True),flush=True)


if __name__=="__main__":
    main()
