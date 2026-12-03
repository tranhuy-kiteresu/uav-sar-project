"""End-user labels, truthful outcomes, paired charts and immutable offline reading."""
from pathlib import Path
import hashlib
import io
import json
import subprocess
import sys
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest
from test_run_comparison import make_archive
APP = Path(__file__).resolve().parents[1] / "dashboard/flight_archive_app.py"
sys.path.insert(0, str(APP.parent))
from presentation import (flight_series, friendly_history, comparison_is_paired, read_ai_study,
                          route_figure, number, scenario_name)


def app_for(root, monkeypatch):
    from uav_sar.utils.config import load_config
    cfg = load_config("experiments.yaml")
    cfg["experiments"]["output_dir"] = str(root)
    monkeypatch.setattr("uav_sar.utils.config.load_config", lambda *args: cfg)
    monkeypatch.setattr("operator_panel.show_operator", lambda *args, **kwargs: None)
    # Keep fixtures independent of the user's real AI report and its availability.
    monkeypatch.setattr("presentation.read_ai_study", lambda root: (None, None))
    return AppTest.from_file(str(APP)).run(timeout=40)


def select(app, label, value):
    next(widget for widget in app.selectbox if widget.label == label).set_value(value)
    return app.run(timeout=40)


def text(app):
    return " ".join(str(el.value) for group in (app.markdown, app.caption, app.info, app.error, app.warning) for el in group)


def test_dashboard_handles_empty_directory(tmp_path, monkeypatch):
    app = app_for(tmp_path, monkeypatch)
    assert not app.exception
    assert any("Chưa có chuyến" in el.value for el in app.info)


def test_friendly_ui_has_charts_and_no_raw_tables_json_code_or_paths(tmp_path, monkeypatch):
    a = make_archive(tmp_path, "m1")
    make_archive(tmp_path, "m2")
    app = app_for(tmp_path, monkeypatch)
    assert not app.exception
    assert not app.dataframe and not app.json and not app.code
    assert [tab.label for tab in app.tabs] == ["Tổng quan", "Khám phá chuyến bay", "Đối chiếu chiến lược", "Đánh giá AI"]
    assert len(app.get("vega_lite_chart")) >= 4
    assert {w.label for w in app.sidebar.selectbox} >= {"Bộ thử nghiệm", "Bối cảnh", "Chiến lược", "Kết quả nhiệm vụ", "Bản đồ"}
    assert all(a.name not in option for widget in app.selectbox for option in widget.options)
    assert a.name not in text(app) and str(tmp_path) not in text(app)
    assert not any(raw in text(app) for raw in ["battery_wh", "run_id", "time_s", "delta_b_minus_a"])


def test_error_and_partial_data_remain_visible_without_raw_exception(tmp_path, monkeypatch):
    make_archive(tmp_path, "m1")
    failed = make_archive(tmp_path, "m2", status="error", reason="RuntimeError private source path")
    app = select(app_for(tmp_path, monkeypatch), "Chọn chuyến bay", failed.name)
    assert not app.exception
    assert any("Gián đoạn mô phỏng" in el.value for el in app.error)
    assert any("từng phần" in el.value for el in app.warning)
    assert "private source path" not in text(app)
    from uav_sar.experiments.run_store import read_run
    series = flight_series(read_run(failed))
    assert series["Thời gian (phút)"].tolist() == [0, .05]
    assert series["Pin còn lại (Wh)"].tolist() == [80., 79.9]
    assert series["Diện tích đã quét (%)"].tolist() == [50., 50.]


def test_csv_exports_follow_filters_and_exact_pair_without_raw_columns(tmp_path, monkeypatch):
    import streamlit as st
    a = make_archive(tmp_path, "m1")
    b = make_archive(tmp_path, "m2")
    error = make_archive(tmp_path, "greedy", status="error")
    captured = {}
    original = st.download_button
    def capture(label, data, *args, **kwargs):
        captured[label] = data
        return original(label, data, *args, **kwargs)
    monkeypatch.setattr(st, "download_button", capture)
    app = select(app_for(tmp_path, monkeypatch), "Chuyến A · mốc đối chiếu", a.name)
    app = select(app, "Chuyến B · phương án đối chiếu", b.name)
    assert not app.exception
    combined = pd.read_csv(io.BytesIO(captured["Tải diễn biến hai chuyến"]))
    assert set(combined["Chuyến bay"]) == {"A", "B"} and len(combined) == 8
    assert "run_id" not in combined
    changes = pd.read_csv(io.BytesIO(captured["Tải kết quả đối chiếu"]))
    assert len(changes) == 8
    assert changes.loc[changes["Chỉ số"] == "Diện tích đã quét", "Chuyến A"].iloc[0] == 100
    app = select(app, "Kết quả nhiệm vụ", "Gián đoạn mô phỏng")
    assert not app.exception
    history = pd.read_csv(io.BytesIO(captured["Tải kết quả đang xem"]))
    assert len(history) == 1 and history["Kết quả"].tolist() == ["Gián đoạn mô phỏng"]
    series = pd.read_csv(io.BytesIO(captured["Tải diễn biến chuyến bay"]))
    assert len(series) == 2


def test_corrupt_archive_warns_without_showing_path_or_hiding_error(tmp_path, monkeypatch):
    make_archive(tmp_path, "m1", status="error")
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "metadata.json").write_text("{}", encoding="utf-8")
    app = app_for(tmp_path, monkeypatch)
    assert not app.exception
    assert any("bản ghi không đọc được" in el.value for el in app.warning)
    assert str(broken) not in text(app)
    assert any(m.label == "Chuyến bay đang xem" and m.value == "1" for m in app.metric)


def test_comparison_warns_for_different_maps(tmp_path, monkeypatch):
    make_archive(tmp_path, "m1")
    b = make_archive(tmp_path, "m2")
    path = b / "environment.json"
    env = json.loads(path.read_text(encoding="utf-8"))
    env["grid"][0][2] = 1
    path.write_text(json.dumps(env), encoding="utf-8")
    app = app_for(tmp_path, monkeypatch)
    assert not app.exception
    assert any("khác bản đồ" in el.value for el in app.warning)


def test_refresh_finds_new_archive(tmp_path, monkeypatch):
    make_archive(tmp_path, "m1")
    app = app_for(tmp_path, monkeypatch)
    make_archive(tmp_path, "m2")
    next(button for button in app.sidebar.button if button.label == "Cập nhật danh sách").click()
    app.run(timeout=40)
    assert not app.exception
    assert any(m.label == "Chuyến bay đang xem" and m.value == "2" for m in app.metric)


def test_fresh_dashboard_process_blocks_simulator_import_and_does_not_write_archives(tmp_path):
    make_archive(tmp_path,"m1");make_archive(tmp_path,"m2",status="error")
    before={str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in tmp_path.rglob("*") if path.is_file()}
    code="""import sys,runpy,importlib.abc
from pathlib import Path
sys.path.insert(0,SOURCE)
class BlockSimulator(importlib.abc.MetaPathFinder):
 def find_spec(self,fullname,path=None,target=None):
  if fullname in {'uav_sar.uav.uav_model','uav_sar.integration.mission_controller','uav_sar.environment.sar_env'}:
   raise AssertionError('UI imported live simulator')
sys.meta_path.insert(0,BlockSimulator())
from unittest.mock import patch
from uav_sar.utils.config import load_config
from streamlit.testing.v1 import AppTest
cfg=load_config('experiments.yaml');cfg['experiments']['output_dir']=ARCHIVES
with patch('uav_sar.utils.config.load_config',return_value=cfg):
 app=AppTest.from_file(APP).run(timeout=30)
 assert not app.exception,app.exception
 assert not app.dataframe and not app.json
 assert any(m.label=='Chuyến bay đang xem' and m.value=='2' for m in app.metric)
 assert not any(key in sys.modules for key in ('uav_sar.uav.uav_model','uav_sar.integration.mission_controller','uav_sar.environment.sar_env'))
""".replace("SOURCE",repr(str(APP.parents[1]/"src"))).replace("ARCHIVES",repr(str(tmp_path))).replace("APP",repr(str(APP)))
    result=subprocess.run([sys.executable,"-X","utf8","-B","-c",code],capture_output=True,text=True,encoding="utf-8")
    assert result.returncode==0,result.stderr
    after={str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in tmp_path.rglob("*") if path.is_file()}
    assert before==after



def test_unknown_map_is_explicit_and_filterable(tmp_path, monkeypatch):
    make_archive(tmp_path, "m1")
    unknown = make_archive(tmp_path, "m2", status="error")
    path = unknown / "metadata.json"
    meta = json.loads(path.read_text(encoding="utf-8"))
    meta.pop("seeds")
    path.write_text(json.dumps(meta), encoding="utf-8")
    app = app_for(tmp_path, monkeypatch)
    selector = next(w for w in app.sidebar.selectbox if w.label == "Bản đồ")
    assert "Chưa xác định bản đồ" in selector.options
    app = select(app, "Bản đồ", "Bản đồ 01")
    assert not app.exception
    assert any(m.label == "Chuyến bay đang xem" and m.value == "1" for m in app.metric)


def test_saved_decisions_are_a_story_without_json(tmp_path, monkeypatch):
    path = make_archive(tmp_path, "m1")
    trace = {"run_id": path.name, "events": [{"kind": "fault_observed", "state": {"time_s": 10}},
              {"kind": "return_planned", "cpu_latency_s": .01}]}
    (path / "decision_trace.json").write_text(json.dumps(trace), encoding="utf-8")
    app = app_for(tmp_path, monkeypatch)
    assert not app.exception and not app.json
    assert "Phát hiện sự cố trên UAV" in text(app) and "Đã tính đường về trạm" in text(app)
    assert "fault_observed" not in text(app)


def test_invalid_decision_trace_warns_without_hiding_flight(tmp_path, monkeypatch):
    path = make_archive(tmp_path, "m1")
    (path / "decision_trace.json").write_text("[]", encoding="utf-8")
    app = app_for(tmp_path, monkeypatch)
    assert not app.exception
    assert any("Không đọc được diễn biến" in el.value for el in app.warning)


def test_default_comparison_matches_scenario_and_study_not_just_seed(tmp_path, monkeypatch):
    a = make_archive(tmp_path, "m1")
    b = make_archive(tmp_path, "m2")
    wrong = make_archive(tmp_path, "greedy")
    path = wrong / "metadata.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["scenario_id"] = "S04"
    path.write_text(json.dumps(data), encoding="utf-8")
    app = select(app_for(tmp_path, monkeypatch), "Chuyến A · mốc đối chiếu", a.name)
    assert not app.exception
    assert next(w for w in app.selectbox if w.label == "Chuyến B · phương án đối chiếu").value == b.name
    app = select(app, "Chuyến B · phương án đối chiếu", wrong.name)
    assert any("khác điều kiện" in el.value for el in app.warning)


def test_missing_metrics_stay_missing_and_rejected_motion_is_not_drawn(tmp_path):
    import matplotlib.pyplot as plt
    from uav_sar.experiments.run_store import read_run
    saved = read_run(make_archive(tmp_path))
    saved["telemetry"][1]["battery_wh"] = ""
    series = flight_series(saved)
    assert pd.isna(series["Pin còn lại (Wh)"].iloc[1])
    saved["telemetry"][1]["action_success"] = "False"
    figure = route_figure(saved)
    paths = [item for item in figure.axes[0].collections if item.get_label() == "Đường tìm kiếm"]
    assert len(paths[0].get_segments()) == 1
    plt.close(figure)
    assert number(None) is None and number(float("nan")) is None


def test_ai_v2_loading_and_failure_gates_are_presented_truthfully(tmp_path, monkeypatch):
    import presentation
    folder = tmp_path / "processed" / "observed_v2_fixture"
    folder.mkdir(parents=True)
    model = {"macro_f1": .84, "critical_recall": .87, "critical_misses": 112,
             "high_critical_false_alarm_rate": .014, "events": {"critical_episodes_missed": 4}}
    rule = dict(model, critical_misses=67, critical_recall=.92)
    report = {"protocol": "risk-observed-route-exposure-v2", "selected_model": "xgboost",
              "test_models_and_rules": {"xgboost": model, "observed_route_rule": rule},
              "offline_gates_passed": False, "m4_enabled": False}
    (folder / "report.json").write_text(json.dumps(report), encoding="utf-8")
    study, error = read_ai_study(folder.parent)
    assert error is None and study["report"]["selected_model"] == "xgboost"
    make_archive(tmp_path / "runs")
    app = app_for(tmp_path / "runs", monkeypatch)
    monkeypatch.setattr(presentation, "read_ai_study", lambda root: (study, None))
    app.run(timeout=40)
    assert not app.exception and not app.json and not app.dataframe
    assert any("Chưa đạt điều kiện" in el.value for el in app.error)
    assert "67 mẫu" in text(app) and "112 mẫu" in text(app)
    assert any("87.0 %" == m.value for m in app.metric)
    (folder / "report.json").write_text("[]", encoding="utf-8")
    assert read_ai_study(folder.parent)[1]


def test_route_markers_show_only_detections_known_at_selected_time(tmp_path):
    import matplotlib.pyplot as plt
    from uav_sar.experiments.run_store import read_run
    saved = read_run(make_archive(tmp_path))
    saved["environment"]["victims"] = [{"id": 0, "x": 1, "y": 0}, {"id": 1, "x": 2, "y": 1}]
    saved["telemetry"][1]["found_victim_ids"] = "[0]"
    early = route_figure(saved, index=0)
    assert not [c for c in early.axes[0].collections if c.get_label() == "Nạn nhân đã phát hiện"]
    plt.close(early)
    later = route_figure(saved, index=1)
    markers = [c for c in later.axes[0].collections if c.get_label() == "Nạn nhân đã phát hiện"]
    assert len(markers) == 1
    assert markers[0].get_offsets().tolist() == [[10., 0.]]
    plt.close(later)


def test_overlay_detection_markers_are_scoped_to_each_flight(tmp_path):
    import matplotlib.pyplot as plt
    from uav_sar.experiments.run_store import read_run
    a = read_run(make_archive(tmp_path, "m1"))
    b = read_run(make_archive(tmp_path, "m2"))
    for saved in (a, b):
        saved["environment"]["victims"] = [{"id": 0, "x": 1, "y": 0}, {"id": 1, "x": 2, "y": 1}]
    a["telemetry"][-1]["found_victim_ids"] = "[0]"
    b["telemetry"][-1]["found_victim_ids"] = "[1]"
    fig = route_figure(a, b)
    markers = {c.get_label(): c.get_offsets().tolist() for c in fig.axes[0].collections if "nạn nhân đã phát hiện" in c.get_label()}
    assert markers["Chuyến A · nạn nhân đã phát hiện"] == [[10., 0.]]
    assert markers["Chuyến B · nạn nhân đã phát hiện"] == [[20., 10.]]
    plt.close(fig)


def test_cohort_selection_does_not_load_unselected_telemetry(tmp_path, monkeypatch):
    import uav_sar.experiments.compare as compare
    make_archive(tmp_path / "assignment_evaluation_new" / "runs", "m2")
    make_archive(tmp_path / "older_study" / "runs", "m1")
    original = compare.catalog_runs
    touched = []
    def scoped(root, *args, **kwargs):
        touched.append(str(root))
        assert "older_study" not in str(root)
        return original(root, *args, **kwargs)
    monkeypatch.setattr(compare, "catalog_runs", scoped)
    app = app_for(tmp_path, monkeypatch)
    assert not app.exception and touched
    assert all("assignment_evaluation_new" in path for path in touched)


def test_research_cohort_names_have_stable_identity_and_no_dates():
    import re
    from presentation import cohort_name
    from uav_sar.utils.config import load_yaml
    registry = load_yaml("experiment_labels.yaml")
    labels = []
    for key, expected in registry["cohorts"].items():
        label = cohort_name(key, 1, None)
        assert label == expected == cohort_name(key, 99, None)
        assert not re.search(r"20[0-9]{6}|[0-9]{2}/[0-9]{2}/20[0-9]{2}", label)
        assert key == "single" or key not in label
        assert cohort_name(key, 1, 30) == label + " · 30 lần chạy"
        labels.append(label)
    assert len(labels) == len(set(labels))
    assert "P1/P2" in cohort_name("assignment_evaluation_future", 4, None)
    fallback = cohort_name("unknown_20261107T000000", 7, None)
    assert fallback == "EXP · Bộ thực nghiệm bổ sung · Nhóm 07"


def test_research_labels_appear_in_selector_without_dates(tmp_path, monkeypatch):
    make_archive(tmp_path / "assignment_evaluation_20261107_v1" / "runs", "m2")
    make_archive(tmp_path / "faults_quality_evaluation_20261101_v2" / "runs", "m1")
    app = app_for(tmp_path, monkeypatch)
    assert not app.exception
    widget = next(w for w in app.sidebar.selectbox if w.label == "Bộ thử nghiệm")
    assert any(label.startswith("SAR-P12-EVAL") for label in widget.options)
    assert any(label.startswith("FAULT-EVAL") for label in widget.options)
    assert all("2026" not in label and "/11/" not in label for label in widget.options)
    app = select(app, "Bộ thử nghiệm", "faults_quality_evaluation_20261101_v2")
    assert not app.exception
    assert any("FAULT-EVAL" in item.value for item in app.caption)
