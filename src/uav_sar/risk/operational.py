"""Current operational risk under an explicit, synthetic engineering envelope."""
from __future__ import annotations

import json
import math
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier
from .evaluate import evaluate_predictions

FEATURES = ("altitude_m", "distance_controller_m", "pressure_pa", "temperature_c",
            "wind_m_s", "battery_ratio", "drain_wh_s", "motor_health", "gps_quality")
LEVELS = ("Low", "Medium", "High", "Critical")


def validate_packet(packet: dict, cfg: dict) -> None:
    """Reject missing, stale, nonfinite and out-of-contract observations."""
    for key in FEATURES:
        value = packet.get(key)
        low, high = cfg["valid_ranges"][key]
        if not isinstance(value, (int, float, np.number)) or not math.isfinite(float(value)) or not low <= float(value) <= high:
            raise ValueError("Invalid or missing observation: " + key)
    age = packet.get("observation_age_s", 0.)
    if not math.isfinite(float(age)) or not 0 <= age <= cfg["max_observation_age_s"]:
        raise ValueError("Stale or invalid observation age")


def envelope(packet: dict, cfg: dict) -> tuple[int, list[dict]]:
    """Return maximum severity of observable threshold breaches, never a forecast."""
    validate_packet(packet, cfg)
    reference = cfg["atmosphere"]
    expected = reference["sea_level_pressure_pa"] * math.exp(-packet["altitude_m"] / reference["scale_height_m"])
    values = dict(packet, pressure_deviation_pa=abs(packet["pressure_pa"] - expected))
    reasons = []
    for key, rule in cfg["rules"].items():
        value = values[key]
        level = sum(value >= t if rule["direction"] == "high" else value <= t for t in rule["thresholds"])
        if level:
            reasons.append({"feature": key, "severity": level, "value": value,
                            "recommendation": rule["recommendation"]})
    return max((r["severity"] for r in reasons), default=0), reasons


def generate_missions(cfg: dict) -> pd.DataFrame:
    """Generate separate temporal missions; labels use current observed state only."""
    seeds = set()
    rows = []
    dynamics = cfg["dynamics"]
    families = list(cfg["generation_ranges"])
    for split, spec in cfg["splits"].items():
        for mission_seed in range(spec["start"], spec["start"] + spec["count"]):
            if mission_seed in seeds:
                raise ValueError("Mission seeds overlap between splits")
            seeds.add(mission_seed)
            rng = np.random.default_rng(mission_seed + cfg["seed"])
            family = families[mission_seed % len(families)]
            low, high = cfg["generation_ranges"][family]
            amplitude = rng.uniform(*dynamics["amplitude_range"])
            base = dict(cfg["nominal"])
            base["altitude_m"] = rng.uniform(*dynamics["normal_altitude_range_m"])
            if family == "altitude_m":
                base[family] = low + amplitude*(high-low)
            for step in range(cfg["steps_per_mission"]):
                fraction = step / max(1, cfg["steps_per_mission"]-1)
                packet = base.copy()
                # A flat horizontal map; altitude remains constant within each mission.
                if family != "altitude_m":
                    progress = np.clip(fraction + rng.normal(0, dynamics["progress_noise_std"]), 0, 1) * amplitude
                    packet[family] = (high-progress*(high-low) if cfg["rules"][family]["direction"] == "low"
                                      else low+progress*(high-low))
                packet["battery_ratio"] = min(packet["battery_ratio"], dynamics["battery_start_ratio"]-dynamics["battery_drop_ratio"]*fraction)
                pressure_offset = packet.pop("pressure_deviation_pa")
                a = cfg["atmosphere"]
                packet["pressure_pa"] = a["sea_level_pressure_pa"]*math.exp(-packet["altitude_m"]/a["scale_height_m"])+pressure_offset
                label, _ = envelope(packet, cfg)
                rows.append(dict(packet, mission_id=f"op-{mission_seed}", mission_seed=mission_seed,
                                 split=split, family=family, step=step, time_s=step*cfg["step_s"],
                                 target_class=label, generator_version=cfg["generator_version"]))
    return pd.DataFrame(rows)


def episode_metrics(frame: pd.DataFrame, predictions: np.ndarray, step_s: float) -> dict:
    """Count contiguous Critical episodes and false alert duration, preserving missions."""
    critical_events = missed = false_seconds = 0
    for _, group in frame.assign(prediction=predictions).groupby("mission_id", sort=False):
        group = group.sort_values("step")
        active = False
        detected = False
        for row in group.itertuples():
            critical = row.target_class == 3
            if critical and not active:
                critical_events += 1
                detected = False
            if active and not critical and not detected:
                missed += 1
            if critical:
                detected |= row.prediction == 3
            active = critical
            false_seconds += step_s * (row.target_class < 2 and row.prediction >= 2)
        if active and not detected:
            missed += 1
    return {"critical_episodes": critical_events, "missed_critical_episodes": missed,
            "false_alert_seconds": float(false_seconds), "missions": int(frame.mission_id.nunique()),
            "duration_convention": "each sampled row represents one configured step; no independence of rows"}


def train_models(frame: pd.DataFrame, cfg: dict, output: Path) -> dict:
    """Select on validation missions, then evaluate every frozen model once on test."""
    parts = {key: frame[frame.split == key].copy() for key in ("train", "validation", "test")}
    groups = {k: set(v.mission_id) for k, v in parts.items()}
    if any(v.empty for v in parts.values()) or any(groups[a] & groups[b] for a, b in (("train", "validation"), ("train", "test"), ("validation", "test"))):
        raise ValueError("Empty split or overlapping missions")
    if set(parts["train"].target_class) != set(range(4)):
        raise ValueError("Training missions must contain all four risk classes")
    output.mkdir(parents=True, exist_ok=False)
    kinds = {"decision_tree": DecisionTreeClassifier, "random_forest": RandomForestClassifier,
             "xgboost": XGBClassifier}
    models, validation = {}, {}
    for name, kind in kinds.items():
        estimator = kind(random_state=cfg["seed"], **cfg["models"][name])
        estimator.fit(parts["train"][list(FEATURES)], parts["train"].target_class)
        validation[name] = evaluate_predictions(parts["validation"].target_class,
                                                estimator.predict_proba(parts["validation"][list(FEATURES)]))
        models[name] = estimator
    selected = max(validation, key=lambda key: validation[key]["macro_f1"])
    # Freeze selection before opening test labels. Re-running creates a new dataset version, not a new claim of independence.
    (output / "selection.json").write_text(json.dumps({"selected_model": selected, "validation": validation}, indent=2), encoding="utf-8")
    test = parts["test"]
    metrics = {}
    export = test[["mission_id", "mission_seed", "family", "step", "time_s", "target_class"]].copy()
    for name, estimator in models.items():
        p = estimator.predict_proba(test[list(FEATURES)])
        metrics[name] = evaluate_predictions(test.target_class, p)
        metrics[name]["episodes"] = episode_metrics(test, p.argmax(axis=1), cfg["step_s"])
        export[name] = p.argmax(axis=1)
        joblib.dump({"protocol": cfg["protocol"], "features": FEATURES, "estimator": estimator,
                     "config": cfg, "selected_model": selected, "probabilities_calibrated": False}, output / f"{name}.joblib")
    truth = np.array([envelope(row, cfg)[0] for row in test.to_dict("records")])
    rule = evaluate_predictions(test.target_class, np.eye(4)[truth])
    rule["episodes"] = episode_metrics(test, truth, cfg["step_s"])
    export["rule"] = truth
    export.to_csv(output / "test_predictions.csv", index=False)
    return {"protocol": cfg["protocol"], "generator_version": cfg["generator_version"],
            "features": list(FEATURES), "selected_model": selected, "validation": validation,
            "test_models": metrics, "test_rule": rule, "split_missions": {k: len(v) for k, v in groups.items()},
            "split_rows": {k: len(v) for k, v in parts.items()},
            "target": "current operational envelope class from assumed rules",
            "probabilities_calibrated": False, "m4_enabled": False,
            "mission_benefit_demonstrated": False,
            "limitations": ["Synthetic telemetry and rule-defined labels; the defining rule is an oracle for this target.",
                            "No real incident labels, independent device calibration or future-fault prediction.",
                            "Altitude is constant per 2D mission; pressure is a reference atmosphere with synthetic deviations.",
                            "Test missions are disjoint, not a claim of unseen physical domains."]}


def predict_advice(packet: dict, bundle: dict) -> dict:
    """Give operator advice only; expose ML/rule disagreement and never issue commands."""
    cfg = bundle["config"]
    if bundle.get("protocol") != cfg["protocol"] or tuple(bundle.get("features", ())) != FEATURES:
        raise ValueError("Incompatible operational model")
    severity, reasons = envelope(packet, cfg)
    frame = pd.DataFrame([{k: packet[k] for k in FEATURES}])
    estimator = bundle["estimator"]
    probabilities = estimator.predict_proba(frame)[0]
    if list(estimator.classes_) != list(range(4)):
        raise ValueError("Operational model lacks four risk classes")
    predicted = int(np.argmax(probabilities))
    recommendation = [r["recommendation"] for r in sorted(reasons, key=lambda r: -r["severity"])]
    if not recommendation:
        recommendation = [cfg["recommendations"]["normal"]]
    if predicted != severity:
        recommendation.insert(0, cfg["recommendations"]["disagreement"])
    if max(predicted, severity) >= 2:
        recommendation.insert(0, cfg["recommendations"]["critical" if max(predicted, severity) == 3 else "alert"])
    return {"ai_level": LEVELS[predicted], "rule_level": LEVELS[severity],
            "alert_level": LEVELS[max(predicted, severity)], "probabilities": probabilities.tolist(),
            "recommendations": list(dict.fromkeys(recommendation)), "reasons": reasons,
            "probabilities_calibrated": False, "flight_command": None}
