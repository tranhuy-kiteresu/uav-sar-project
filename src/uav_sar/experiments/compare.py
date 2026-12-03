"""Read experiment archives and compare only explicitly compatible runs."""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

from .run_store import read_run

CATALOG_COLUMNS = (
    "run_id", "path", "created_at", "method", "variant", "scenario_id", "profile",
    "seed", "planner_seed", "protocol", "source_sha", "study_group", "pair_key",
    "status", "termination_reason", "is_finalized", "returned_to_base",
    "coverage", "weighted_coverage", "distance_m", "time_s", "energy_used_wh",
    "battery_wh", "victims_found", "planning_latency_s", "coverage_target",
    "target_reached", "distance_at_target_m", "fitness", "replan_count", "risk_mean", "risk_peak",
)


def catalog_runs(root: Path, coverage_target: float = 0.9) -> tuple[pd.DataFrame, list[str]]:
    """Load old/new runs without simulation; report damaged artifacts explicitly."""
    if not math.isfinite(coverage_target) or not 0 < coverage_target <= 1:
        raise ValueError("Coverage target must be in (0, 1]")
    records, errors = [], []
    for marker in sorted(Path(root).rglob("metadata.json")):
        try:
            saved = read_run(marker.parent)
            meta = saved["metadata"]
            summary = saved["summary"] or {}
            status = meta["status"]
            finalized = status in {"completed", "returned_early", "failed", "not_launched"} and not summary.get("partial", True)
            last = summary.get("last_telemetry") or {}
            data = summary if finalized else last
            def number(key):
                value = data.get(key)
                if value is None:
                    return None
                value = float(value)
                return value if math.isfinite(value) else None
            reached_distance = None
            for row in saved["telemetry"]:
                if float(row["coverage"]) >= coverage_target:
                    reached_distance = float(row["distance_m"])
                    break
            source = meta.get("code_version", {}).get("sha256", "unknown")
            signature = meta.get("planner_signature", "legacy")
            records.append({
                "run_id": meta["run_id"], "path": str(marker.parent.resolve()),
                "created_at": meta.get("created_at_utc", ""),
                "method": meta.get("method", "unknown"),
                "variant": meta.get("method", "unknown") + "/" + signature[:8],
                "scenario_id": meta.get("scenario_id", "unknown"),
                "profile": meta.get("profile", "legacy"),
                "seed": meta.get("seeds", {}).get("environment"),
                "planner_seed": meta.get("seeds", {}).get("planner"),
                "protocol": meta.get("protocol", "legacy-v1"),
                "source_sha": source,
                "study_group": meta.get("study_group", "legacy-" + source),
                "pair_key": meta.get("pair_key"),
                "status": status, "termination_reason": meta.get("termination_reason"),
                "is_finalized": finalized,
                "returned_to_base": summary.get("returned_to_base") if finalized else None,
                "coverage": number("coverage"), "weighted_coverage": number("weighted_coverage"),
                "distance_m": number("distance_m"), "time_s": number("time_s"),
                "energy_used_wh": number("energy_used_wh"), "battery_wh": number("battery_wh"),
                "victims_found": number("victims_found"),
                "planning_latency_s": number("planning_latency_s"),
                "coverage_target": coverage_target,
                "target_reached": reached_distance is not None if finalized else None,
                "distance_at_target_m": reached_distance if finalized else None,
                "fitness": (summary.get("objective_components") or {}).get("fitness") if finalized else None,
                "replan_count":summary.get("replan_count") if finalized else None,
                "risk_mean":(summary.get("objective_components") or {}).get("R_n") if finalized else None,
                "risk_peak":summary.get("environment_risk_peak_sampled_at_uav") if finalized else None,
            })
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f"{marker.parent}: {type(exc).__name__}: {exc}")
    return pd.DataFrame(records, columns=CATALOG_COLUMNS), errors


def aggregate_runs(frame: pd.DataFrame) -> pd.DataFrame:
    """Mean/sample std by compatible study/scenario/planner variant, not across protocols."""
    records = []
    for (study, scenario, variant), group in frame.groupby(
        ["study_group", "scenario_id", "variant"], dropna=False
    ):
        final = group[group["is_finalized"]]
        launched=final[final["status"]!="not_launched"]
        reached = final[final["target_reached"].eq(True)]
        result = {
            "study_group": study, "scenario_id": scenario, "variant": variant,
            "n_runs": len(group), "n_finalized": len(final),
            "n_environment_seeds": final["seed"].nunique(),
            "n_launched":len(launched),"n_not_launched":len(final)-len(launched),
            "launch_rate":len(launched)/len(final) if len(final) else None,
            "n_errors": group["status"].isin(["error", "interrupted"]).sum(),
            "n_running": (group["status"] == "running").sum(),
            "n_target_reached": len(reached),
            "completion_rate": (final["status"] == "completed").mean() if len(final) else None,
            "return_rate": launched["returned_to_base"].astype(bool).mean() if len(launched) else None,
            "target_rate": len(reached)/len(final) if len(final) else None,
        }
        for metric in ("distance_m", "time_s", "energy_used_wh", "coverage",
                       "weighted_coverage", "victims_found", "planning_latency_s", "fitness", "replan_count", "risk_mean", "risk_peak"):
            values = pd.to_numeric(final[metric], errors="coerce")
            result[metric + "_mean"] = values.mean()
            result[metric + "_std"] = values.std(ddof=1)
        values = pd.to_numeric(reached["distance_at_target_m"], errors="coerce")
        result["distance_at_target_m_mean"] = values.mean()
        result["distance_at_target_m_std"] = values.std(ddof=1)
        records.append(result)
    return pd.DataFrame(records)


def paired_differences(frame: pd.DataFrame, baseline: str, candidate: str,
                       metric: str = "distance_at_target_m") -> tuple[pd.DataFrame, dict]:
    """Pair exactly one finalized run per variant and physical environment key.

    Duplicate replicates and missing target measurements are reported, not hidden.
    Negative candidate_minus_baseline means an improvement for distance/time/energy.
    """
    allowed = {"distance_at_target_m", "distance_m", "time_s", "energy_used_wh", "weighted_coverage", "coverage", "fitness", "replan_count", "risk_mean", "risk_peak", "planning_latency_s"}
    if metric not in allowed or baseline == candidate:
        raise ValueError("Choose distinct variants and a supported metric")
    selected = frame[frame["variant"].isin([baseline, candidate])]
    diagnostics = {"legacy_or_unfinalized": 0, "missing_or_duplicate": 0,
                   "metric_missing": 0, "pairs": 0}
    finalized=selected[selected["is_finalized"] & selected["pair_key"].notna()]
    diagnostics["legacy_or_unfinalized"]=len(selected)-len(finalized)
    diagnostics["not_launched"]=int((finalized["status"]=="not_launched").sum())
    eligible=finalized[finalized["status"].ne("not_launched")]
    pairs = []
    for key, group in eligible.groupby("pair_key"):
        a, b = group[group["variant"] == baseline], group[group["variant"] == candidate]
        if len(a) != 1 or len(b) != 1:
            diagnostics["missing_or_duplicate"] += 1
            continue
        a, b = a.iloc[0], b.iloc[0]
        if a["study_group"] != b["study_group"] or a["protocol"] != b["protocol"]:
            diagnostics["missing_or_duplicate"] += 1
            continue
        x, y = a[metric], b[metric]
        if pd.isna(x) or pd.isna(y):
            diagnostics["metric_missing"] += 1
            continue
        pairs.append({"pair_key": key, "seed": a["seed"],
                      "baseline_run": a["run_id"], "candidate_run": b["run_id"],
                      "baseline_value": x, "candidate_value": y,
                      "candidate_minus_baseline": y-x,
                      "improvement_pct": 100*((y-x) if metric in {"weighted_coverage","coverage"} else (x-y))/x if x else None})
    diagnostics["pairs"] = len(pairs)
    columns = ["pair_key", "seed", "baseline_run", "candidate_run", "baseline_value",
               "candidate_value", "candidate_minus_baseline", "improvement_pct"]
    return pd.DataFrame(pairs, columns=columns), diagnostics


def compare_two_runs(run_a: dict, run_b: dict) -> pd.DataFrame:
    """Describe two saved runs with B-A deltas; missing and partial values stay explicit."""
    fields=(("distance_m","m"),("time_s","s"),("energy_used_wh","Wh"),
            ("battery_wh","Wh"),("coverage","ratio"),("weighted_coverage","ratio"),
            ("victims_found","count"))
    def value(saved,key):
        summary=saved.get("summary") or {}
        final={} if summary.get("partial",True) else summary
        result=final.get(key)
        if result is None and saved["telemetry"]:result=saved["telemetry"][-1].get(key)
        if result is None or result=="":return None
        number=float(result)
        return number if math.isfinite(number) else None
    records=[]
    for key,unit in fields:
        a,b=value(run_a,key),value(run_b,key)
        records.append({"metric":key,"unit":unit,"run_a":a,"run_b":b,
                        "delta_b_minus_a":None if a is None or b is None else b-a})
    return pd.DataFrame(records)
