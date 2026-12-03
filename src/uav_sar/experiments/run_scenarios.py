"""Load repeatable experiment configurations and run baseline batches."""
from __future__ import annotations
from copy import deepcopy
from pathlib import Path

from uav_sar.integration.mission_controller import METHODS, run_experiment
from uav_sar.utils.config import load_config, load_yaml


def _merge(base: dict, updates: dict) -> None:
    for key, value in updates.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = deepcopy(value)


def load_experiment_config(overrides: list[str] | None = None) -> dict:
    """Load common settings; overlay YAML recursively without mutating defaults."""
    cfg = load_config("default.yaml", "uav_params.yaml", "fitness_weights.yaml",
                      "ga_params.yaml", "experiments.yaml")
    for name in overrides or []:
        path = Path(name)
        override = load_yaml(path.resolve() if path.is_file() else name)
        if not isinstance(override, dict):
            raise ValueError("Experiment overrides must be a mapping")
        _merge(cfg, override)
    return cfg



def resolve_methods(cfg: dict, requested: list[str] | None = None) -> list[str]:
    """Use explicit CLI/API methods first, then YAML, then legacy batch defaults."""
    methods=requested if requested is not None else cfg.get("experiments",{}).get("methods",["m1","m2","m3"])
    if (not isinstance(methods,(list,tuple)) or not methods or
            any(not isinstance(method,str) or method not in METHODS for method in methods) or
            len(set(methods))!=len(methods)):
        raise ValueError("Provide a nonempty list of unique supported methods")
    return list(methods)


def resolve_method(cfg: dict, requested: str | None = None) -> str:
    """Resolve a single demo method while preserving the original greedy default."""
    method=requested if requested is not None else cfg.get("experiments",{}).get("method","greedy")
    return resolve_methods(cfg,[method])[0]


def run_batch(cfg: dict, scenarios: list[dict], seeds: list[int], methods: list[str] | None,
              runs_dir: Path) -> tuple[list[Path], list[dict]]:
    """Run fresh missions on paired environments; retain errors without hiding them."""
    methods=resolve_methods(cfg,methods)
    if (not isinstance(seeds,(list,tuple)) or not seeds or
            any(not isinstance(seed,int) or isinstance(seed,bool) or seed<0 for seed in seeds) or
            len(seeds)!=len(set(seeds))):
        raise ValueError("Provide unique nonnegative integer seeds")
    if (not isinstance(scenarios,(list,tuple)) or not scenarios or
            any(not isinstance(scenario,dict) for scenario in scenarios)):
        raise ValueError("Provide a nonempty list of scenario mappings")
    cfg=deepcopy(cfg)
    experiments=cfg.setdefault("experiments",{})
    experiments["configured_batch"]={key:deepcopy(experiments.get(key))
                                     for key in ("methods","seeds","scenarios")}
    experiments.update(methods=methods,seeds=list(seeds),scenarios=deepcopy(list(scenarios)))
    paths, errors = [], []
    for scenario in scenarios:
        for seed in seeds:
            for method in methods:
                try:
                    paths.append(run_experiment(cfg, scenario, seed, runs_dir, method=method))
                except Exception as exc:
                    errors.append({"method": method, "seed": seed,
                                   "scenario": scenario.get("scenario_id"),
                                   "error": f"{type(exc).__name__}: {exc}"})
    return paths, errors


def run_case(cfg: dict, scenario: dict, seed: int, method: str, case_root: Path,
             planner_seed: int | None = None) -> dict:
    """Execute one process-safe research case; retain partial artifacts on errors."""
    from .run_store import read_run
    case_root.mkdir(parents=True,exist_ok=False)
    try:
        path=run_experiment(cfg,scenario,seed,case_root,method=method,planner_seed=planner_seed)
        saved=read_run(path)
        result=saved["summary"]
        info=result.get("planner_info",{})
        history=info.get("fitness_history",[])
        return {"seed":seed,"method":method,"scenario":scenario["scenario_id"],
                "run_id":path.name,"path":str(path),"status":result["status"],
                "planner_seed_requested":saved["metadata"]["seeds"]["planner_requested"],
                "planner_rng_used":saved["metadata"]["planner_rng_used"],
                "coverage":result["coverage"],"weighted_coverage":result["weighted_coverage"],
                "distance_m":result["distance_m"],"fitness":(result.get("objective_components") or {}).get("fitness"),
                "planning_latency_s":result["planning_latency_s"],
                "returned_to_base":result["returned_to_base"],"replan_count":result["replan_count"],
                "risk_mean":(result.get("objective_components") or {}).get("R_n"),
                "initial_best_fitness":history[0] if history else None,
                "generations_run":info.get("generations_run"),
                "effective_waypoint_count":info.get("effective_waypoint_count")}
    except Exception as exc:
        return {"seed":seed,"method":method,"scenario":scenario.get("scenario_id"),
                "status":"error","error":f"{type(exc).__name__}: {exc}",
                "paths":[str(p.parent) for p in case_root.glob("*/metadata.json")]}
