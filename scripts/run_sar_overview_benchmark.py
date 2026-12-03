"""Run one fixed SAR mission on every map and summarize results by difficulty."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from uav_sar.experiments.mission_io import load_scene, mission_defaults
from uav_sar.experiments.mission_runtime import run_mission
from uav_sar.utils.config import load_yaml

DIFFICULTIES = ("easy", "medium", "hard")


@lru_cache(maxsize=2)
def inputs(profile: str) -> tuple[Path, dict, dict, dict, dict, str, Path]:
    """Load the shared mission, battery and simulator configuration once per process."""
    settings = load_yaml("experiments.yaml")["experiments"]
    library = ROOT / settings["mission_catalog"]
    benchmark = settings["overview_benchmark"]
    row = next(r for r in load_yaml(library)["missions"]
               if r["mission"]["mission_id"] == benchmark["mission_id"])
    battery = load_yaml(library.parent / row["battery_file"])
    cfg, failures, _, _ = mission_defaults(ROOT)
    mission = row["mission"]
    output = benchmark["output"]
    if profile == "extended":
        extended = benchmark["extended"]
        mission = dict(mission, max_duration_s=extended["max_duration_s"])
        battery = dict(battery, design_capacity_wh=extended["design_capacity_wh"])
        output = extended["output"]
    return ROOT / settings["map_corpus"], cfg, failures, mission, battery, row["title"], ROOT / output


def run_map(task: tuple[str, dict]) -> dict:
    """Return the measured result of a single map using the normal mission runtime."""
    profile, entry = task
    corpus, cfg, failures, mission, battery, _, _ = inputs(profile)
    scene, layers, labels = load_scene(corpus, entry["map_id"])
    report = run_mission(mission, battery, scene, layers, labels, cfg, failures)
    if report["search_stop_rule"] != "unknown-victim-count":
        raise ValueError("The overview benchmark requires an unknown victim count.")
    detected = len(report["found"])
    targets = len(labels["victims"])
    if report["victim_count"] != targets or not 0 <= detected <= targets:
        raise ValueError(f"Inconsistent victim count on {entry['map_id']}")
    returned = tuple(report["position_xy"]) == tuple(scene["base_xy"]) and report["stages"][-1]["phase"] == "landed"
    completed = targets > 0 and detected == targets and returned
    return dict(map_id=entry["map_id"], difficulty=entry["difficulty"], status=report["status"],
                detected=detected, targets=targets, completed=completed, elapsed_s=report["elapsed_s"],
                all_detected_s=report["timing"]["all_detected_s"])


def summarize(rows: list[dict]) -> dict:
    """Use all runs for detection averages and only attained outcomes for their elapsed times."""
    completed = [r["elapsed_s"] for r in rows if r["completed"]]
    all_detected = [r["all_detected_s"] for r in rows if r["all_detected_s"] is not None]
    return dict(maps=len(rows), completed=len(completed), all_detected=len(all_detected),
                mean_detected=mean(r["detected"] for r in rows),
                mean_targets=mean(r["targets"] for r in rows),
                mean_completed_s=mean(completed) if completed else None,
                mean_all_detected_s=mean(all_detected) if all_detected else None)


def main() -> None:
    """Run the configured corpus and write a CSV ledger plus the overview summary."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--profile", choices=("standard", "extended"), default="extended")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")
    corpus, _, _, mission, battery, title, destination = inputs(args.profile)
    manifest_bytes = (corpus / "manifest.json").read_bytes()
    maps = json.loads(manifest_bytes)["maps"]
    expected_ids = {entry["map_id"] for entry in maps}
    if len(expected_ids) != len(maps) or {entry["difficulty"] for entry in maps} != set(DIFFICULTIES):
        raise ValueError("Invalid map manifest")
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        for row in executor.map(run_map, ((args.profile, entry) for entry in maps), chunksize=3):
            rows.append(row)
            if len(rows) % 25 == 0 or len(rows) == len(maps):
                print(f"{len(rows)}/{len(maps)} maps", flush=True)
    if {row["map_id"] for row in rows} != expected_ids or len(rows) != len(maps):
        raise ValueError("Some maps were omitted or repeated")
    result = dict(
        created_at_utc=datetime.now(timezone.utc).isoformat(), maps=len(rows),
        corpus_manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
        profile=args.profile, mission_title=title, mission=mission, battery=battery,
        search_stop_rule="unknown-victim-count",
        by_difficulty={key:summarize([r for r in rows if r["difficulty"] == key]) for key in DIFFICULTIES},
    )
    destination.mkdir(parents=True, exist_ok=True)
    with (destination / "runs.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    pending = destination / "summary.tmp"
    pending.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    pending.replace(destination / "summary.json")
    print(json.dumps(result["by_difficulty"], indent=2))


if __name__ == "__main__":
    main()
