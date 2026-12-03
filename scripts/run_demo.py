"""Record greedy/M1/M2/M3 with the same simulator, budget policy and artifacts."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from uav_sar.integration.mission_controller import METHODS, run_experiment
from uav_sar.uav.uav_model import UAV  # Retain the existing test/caller import.
from uav_sar.experiments.run_store import read_run
from uav_sar.experiments.run_scenarios import load_experiment_config, resolve_method
from uav_sar.utils.config import load_yaml

def main() -> int:
    """Run one recorded baseline through the shared mission controller."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--method", choices=METHODS)
    parser.add_argument("--planner-seed", type=int)
    parser.add_argument("--config", action="append", default=[], help="YAML overrides, repeatable")
    parser.add_argument("--scenario", help="YAML path, or path relative to configs/")
    parser.add_argument("--runs-dir", type=Path, help="Override experiment output root")
    parser.add_argument("--out", type=Path, help="Optional extra image root/<run_id>/")
    args = parser.parse_args()
    cfg = load_experiment_config(args.config)
    try:
        method=resolve_method(cfg,args.method)
    except ValueError as exc:
        parser.error(str(exc))
    seed = cfg["seed"] if args.seed is None else args.seed
    cfg["seed"] = seed
    if args.scenario:
        candidate = Path(args.scenario)
        scenario = load_yaml(candidate.resolve() if candidate.is_file() else args.scenario)
    else:
        scenario = load_yaml("scenarios/s01_static_clear.yaml")
    if not isinstance(scenario, dict):
        parser.error("Scenario YAML must contain a mapping")
    runs_dir = args.runs_dir or Path(cfg["experiments"]["output_dir"])
    if not runs_dir.is_absolute():
        runs_dir = ROOT / runs_dir
    extra = args.out
    if extra is not None and not extra.is_absolute():
        extra = ROOT / extra
    path = run_experiment(cfg, scenario, seed, runs_dir, extra,
                          method=method, planner_seed=args.planner_seed)
    saved = read_run(path)
    summary = saved["summary"]
    print(json.dumps({
        "run_id": saved["metadata"]["run_id"], "directory": str(path),
        "status": summary["status"], "reason": summary["termination_reason"],
        "distance_m": summary["distance_m"], "coverage": summary["coverage"],
        "returned_to_base": summary["returned_to_base"],
    }, ensure_ascii=True))
    return 2 if summary["status"]=="not_launched" else 1 if summary["status"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
