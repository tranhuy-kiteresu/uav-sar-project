"""Operational feature causality, mission split, alerts and frozen model evidence."""
from copy import deepcopy
import math
import joblib
import numpy as np
import pandas as pd
import pytest
from uav_sar.utils.config import load_yaml
from uav_sar.risk.operational import (FEATURES, envelope, generate_missions,
                                      predict_advice, train_models, episode_metrics)


def config():
    cfg = load_yaml("risk_operational.yaml")
    for key, start, count in (("train", 17100, 30), ("validation", 17300, 9), ("test", 17400, 9)):
        cfg["splits"][key].update(start=start, count=count)
    return cfg


def nominal(cfg):
    packet = dict(cfg["nominal"])
    packet.pop("pressure_deviation_pa")
    a = cfg["atmosphere"]
    packet["pressure_pa"] = a["sea_level_pressure_pa"] * math.exp(-packet["altitude_m"]/a["scale_height_m"])
    return packet


class LowEstimator:
    classes_ = np.arange(4)
    def predict_proba(self, frame):
        return np.tile([1., 0., 0., 0.], (len(frame), 1))


def test_operational_features_and_hard_warning_do_not_command_flight():
    cfg = config()
    packet = nominal(cfg)
    assert envelope(packet, cfg)[0] == 0
    packet["motor_health"] = 0.
    bundle = {"protocol": cfg["protocol"], "features": FEATURES,
              "estimator": LowEstimator(), "config": cfg}
    result = predict_advice(packet, bundle)
    assert result["ai_level"] == "Low" and result["rule_level"] == "Critical"
    assert result["alert_level"] == "Critical" and result["flight_command"] is None
    assert any("động cơ" in item for item in result["recommendations"])
    assert predict_advice(dict(packet, future_fault=True, hidden_victim_x=9), bundle) == result
    for field, value in (("pressure_pa", None), ("wind_m_s", float("nan")), ("battery_ratio", -1), ("observation_age_s", 6)):
        with pytest.raises(ValueError):
            predict_advice(dict(packet, **{field: value}), bundle)


def test_each_required_operating_factor_can_raise_critical():
    cfg = config()
    for key, rule in cfg["rules"].items():
        packet = nominal(cfg)
        threshold = rule["thresholds"][-1]
        if key == "pressure_deviation_pa":
            packet["pressure_pa"] += threshold + 1
        else:
            packet[key] = threshold
            if key == "altitude_m":
                a = cfg["atmosphere"]
                packet["pressure_pa"] = a["sea_level_pressure_pa"]*math.exp(-threshold/a["scale_height_m"])
        assert envelope(packet, cfg)[0] == 3, key


def test_whole_mission_split_constant_altitude_and_reproducibility():
    cfg = config()
    frame = generate_missions(cfg)
    pd.testing.assert_frame_equal(frame, generate_missions(cfg))
    assert frame.groupby("mission_id").split.nunique().max() == 1
    assert frame.groupby("mission_id").altitude_m.nunique().max() == 1
    assert len(set(frame.columns) & set(FEATURES)) == 9
    assert all(set(part.target_class) == set(range(4)) for _, part in frame.groupby("split"))
    cfg["splits"]["test"]["start"] = cfg["splits"]["train"]["start"]
    with pytest.raises(ValueError, match="overlap"):
        generate_missions(cfg)


def test_critical_episode_metrics_and_false_duration():
    frame = pd.DataFrame({"mission_id": ["a"]*6, "step": range(6), "target_class": [0,3,3,0,3,3]})
    metrics = episode_metrics(frame, np.array([2,0,3,0,0,0]), 10.)
    assert metrics["critical_episodes"] == 2 and metrics["missed_critical_episodes"] == 1
    assert metrics["false_alert_seconds"] == 10


def test_three_models_and_saved_inference_are_mission_disjoint(tmp_path):
    cfg = config()
    cfg["splits"]["train"]["count"] = 30
    cfg["splits"]["validation"]["count"] = 9
    cfg["splits"]["test"]["count"] = 9
    cfg["models"]["random_forest"]["n_estimators"] = 10
    cfg["models"]["xgboost"]["n_estimators"] = 10
    frame = generate_missions(cfg)
    report = train_models(frame, cfg, tmp_path / "models")
    assert set(report["test_models"]) == {"decision_tree", "random_forest", "xgboost"}
    assert report["test_rule"]["macro_f1"] == 1
    assert report["m4_enabled"] is False and report["mission_benefit_demonstrated"] is False
    selected = report["selected_model"]
    bundle = joblib.load(tmp_path / "models" / (selected+".joblib"))
    assert predict_advice(nominal(cfg), bundle)["flight_command"] is None
    duplicate = frame.copy()
    duplicate.loc[duplicate.split == "test", "mission_id"] = frame[frame.split == "train"].iloc[0].mission_id
    with pytest.raises(ValueError, match="overlapping"):
        train_models(duplicate, cfg, tmp_path / "rejected")


def test_operator_ui_renders_critical_advice_without_raw_data(tmp_path, monkeypatch):
    import json
    import sys
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    dashboard = Path(__file__).resolve().parents[1] / "dashboard"
    sys.path.insert(0, str(dashboard))
    import operator_panel
    cfg = config()
    bundle = {"protocol": cfg["protocol"], "features": FEATURES,
              "estimator": LowEstimator(), "config": cfg}
    monkeypatch.setattr(operator_panel.joblib, "load", lambda path: bundle)
    folder = tmp_path / "data/risk_dataset/processed/operational_v1/study"
    folder.mkdir(parents=True)
    metrics = {"macro_f1": .8, "critical_recall": .7, "critical_misses": 3,
               "episodes": {"missed_critical_episodes": 1}}
    report = {"selected_model": "decision_tree", "split_missions": {"train": 30, "validation": 9, "test": 9},
              "test_models": {"decision_tree": metrics}, "test_rule": {"macro_f1": 1}}
    (folder / "report.json").write_text(json.dumps(report), encoding="utf-8")
    code = "from pathlib import Path\nfrom operator_panel import show_operator\nshow_operator(Path(" + repr(str(tmp_path)) + "))"
    app = AppTest.from_string(code).run(timeout=30)
    assert not app.exception
    next(widget for widget in app.number_input if widget.label.startswith("Tình trạng động cơ")).set_value(0.)
    app.button[0].click()
    app.run(timeout=30)
    assert not app.exception
    assert any("nguy cấp" in item.value for item in app.error)
    assert not app.json and not app.code and not app.dataframe
    assert any("động cơ" in item.value for item in app.markdown)
