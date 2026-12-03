"""Run paired baseline experiments; default repetition count comes from YAML."""
import argparse
import json
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from uav_sar.experiments.run_scenarios import load_experiment_config, run_batch, resolve_methods
from uav_sar.integration.mission_controller import METHODS
from uav_sar.utils.config import load_yaml


def main() -> int:
    """Run methods on the same seed/scenario list and report any runtime errors."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", action="append", default=[])
    parser.add_argument("--methods", nargs="+", choices=METHODS)
    parser.add_argument("--seeds", nargs="+", type=int)
    parser.add_argument("--scenarios", nargs="+")
    parser.add_argument("--runs-dir", type=Path)
    args = parser.parse_args()
    cfg = load_experiment_config(args.config)
    try:
        methods=resolve_methods(cfg,args.methods)
    except ValueError as exc:
        parser.error(str(exc))
    seeds = args.seeds if args.seeds is not None else cfg["experiments"].get("seeds")
    if seeds is None:
        seeds=list(range(cfg["seed"],cfg["seed"]+cfg["experiments"]["repetitions"]))
    names=args.scenarios if args.scenarios is not None else cfg["experiments"].get("scenarios",["scenarios/s01_static_clear.yaml"])
    if not isinstance(names,(list,tuple)) or not names or any(not isinstance(name,(str,dict)) for name in names):
        parser.error("scenarios must be a nonempty list of YAML paths or scenario mappings")
    scenarios = []
    for name in names:
        if isinstance(name,dict):
            scenarios.append(deepcopy(name))
        else:
            candidate = Path(name)
            scenarios.append(load_yaml(candidate.resolve() if candidate.is_file() else name))
    output = args.runs_dir or Path(cfg["experiments"]["output_dir"])
    if not output.is_absolute():
        output = ROOT / output
    paths, errors = run_batch(cfg, scenarios, seeds, methods, output)
    print(json.dumps({"runs": [str(p) for p in paths], "errors": errors}, ensure_ascii=True))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
