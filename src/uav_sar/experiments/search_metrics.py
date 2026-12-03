"""Offline victim-discovery metrics and paired analyses, with explicit censoring."""
from __future__ import annotations
import json
import math
from pathlib import Path
import numpy as np


def list_scan_events(root: Path) -> list[dict]:
    """Read append-only observations without importing the simulator."""
    path = root / "scan_events.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def discovery_metrics(environment: dict, events: list[dict], cfg: dict) -> dict:
    """Ground truth is allowed only here, after actual observations are recorded."""
    ids = {v["id"] for v in environment["victims"]}
    seen = set()
    first = None
    thresholds = {str(value): None for value in cfg["search_study"]["discovery_fraction_targets"]}
    for event in events:
        for detection in event["detections"]:
            if detection["id"] not in ids:
                raise ValueError("Detected ID absent from evaluator ground truth")
            seen.add(detection["id"])
        if seen and first is None:
            first = event["time_s"]
        for level in thresholds:
            if ids and len(seen)/len(ids) >= float(level) and thresholds[level] is None:
                thresholds[level] = {"time_s": event["time_s"], "energy_used_wh": event.get("energy_used_wh"),
                                     "distance_m": event.get("distance_m")}
    return {"victims_total": len(ids), "unique_victims_found": len(seen),
            "victim_found_ratio": len(seen)/len(ids) if ids else None,
            "first_detection_time_s": first, "first_detection_censored": first is None,
            "observation_end_time_s": events[-1]["time_s"] if events else None,
            "discovery_thresholds": thresholds, "scan_opportunities": len(events),
            "risk_proxy_time_integral": math.fsum(float(a.get("environment_risk", 0))*(b["time_s"]-a["time_s"])
                                                  for a,b in zip(events, events[1:])),
            "risk_integral_convention": "left boundary sampled risk times elapsed seconds"}


def analyze_search_records(records: list[dict], cfg: dict) -> dict:
    """Retain all attempts; complete-case paired deltas explicitly report exclusions."""
    from .run_store import read_run
    rows = []
    for record in records:
        item = {"seed": record["seed"], "method": record["method"], "status": record["status"],
                "victim_found_ratio": None, "returned_with_reserve": None}
        if record.get("path"):
            saved = read_run(Path(record["path"]))
            summary = saved["summary"] or {}
            if not summary.get("partial", True):
                item.update(summary.get("search_metrics", {}))
                item.update({k: summary.get(k) for k in ("energy_used_wh", "distance_m", "time_s",
                             "returned_with_reserve", "planning_latency_s", "coverage", "termination_reason")})
        rows.append(item)
    groups = {}
    for method in cfg["research"]["methods"]:
        group = [row for row in rows if row["method"] == method]
        values = [row["victim_found_ratio"] for row in group if row["victim_found_ratio"] is not None]
        groups[method] = {"attempted": len(group), "measured": len(values), "missing_outcomes": len(group)-len(values),
                          "mean_victim_found_ratio": float(np.mean(values)) if values else None,
                          "sample_std": float(np.std(values, ddof=1)) if len(values) > 1 else None,
                          "returned_with_reserve_count": sum(row["returned_with_reserve"] is True for row in group),
                          "denominator_all_attempts": len(group),
                          "found_ratio_lower_bound_missing_zero": sum(values)/len(group) if group else None,
                          "found_ratio_upper_bound_missing_one": (sum(values)+len(group)-len(values))/len(group) if group else None}
    candidate = cfg["research"]["candidate_method"]
    baseline = next(m for m in cfg["research"]["methods"] if m != candidate)
    pairs = []
    for seed in sorted({row["seed"] for row in rows}):
        a = [row for row in rows if row["seed"] == seed and row["method"] == baseline]
        b = [row for row in rows if row["seed"] == seed and row["method"] == candidate]
        if len(a) != 1 or len(b) != 1:
            raise ValueError("Paired study requires exactly one attempt per policy and seed")
        if a[0]["victim_found_ratio"] is not None and b[0]["victim_found_ratio"] is not None:
            pairs.append({"seed": seed, "candidate_minus_baseline": b[0]["victim_found_ratio"]-a[0]["victim_found_ratio"]})
    deltas = [p["candidate_minus_baseline"] for p in pairs]
    ci = None
    if len(deltas) >= 2:
        rng = np.random.default_rng(cfg["research"]["bootstrap_seed"])
        samples = rng.choice(deltas, size=(cfg["research"]["bootstrap_repetitions"], len(deltas))).mean(axis=1)
        ci = [float(x) for x in np.quantile(samples, [.025, .975])]
    return {"primary_metric": "victim_found_ratio", "groups": groups, "runs": rows, "pairs": pairs,
            "paired_bootstrap_95": ci,
            "bootstrap_unit": "paired environment seed; small pilots not efficacy evidence",
            "paired_count": len(pairs), "excluded_missing_pairs": len({r["seed"] for r in rows})-len(pairs),
            "mean_paired_delta": float(np.mean(deltas)) if deltas else None,
            "paired_sample_std": float(np.std(deltas, ddof=1)) if len(deltas)>1 else None,
            "scope": "descriptive simulation; no real UAV calibration or mission AI control"}
