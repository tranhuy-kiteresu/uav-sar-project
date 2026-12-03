"""End-to-end experiment artifacts on small deterministic maps."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from uav_sar.experiments.run_store import read_run
from uav_sar.utils.config import load_config, load_yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("recorded_demo", ROOT / "scripts/run_demo.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


@pytest.fixture
def small_config():
    cfg = load_config("default.yaml", "uav_params.yaml", "experiments.yaml")
    cfg["map"].update(width=6, height=6, obstacle_density=0.0)
    cfg["zones"].update(p1_count=1, p1_radius=[1, 1], p2_margin=1)
    cfg["victims"].update(count=2, min_separation=1)
    cfg["uav"]["detection_prob"] = 1.0
    return cfg


def test_two_same_seed_runs_have_unique_dirs_and_matching_results(tmp_path, small_config):
    scenario = load_yaml("scenarios/s01_static_clear.yaml")
    paths = [demo.run_experiment(small_config, scenario, 42, tmp_path) for _ in range(2)]
    assert paths[0] != paths[1]
    saved = [read_run(path) for path in paths]
    for path, run in zip(paths, saved):
        assert {"metadata.json", "environment.json", "telemetry.csv", "summary.json",
                "trajectory.png"} <= {p.name for p in path.iterdir()}
        assert (path / "trajectory.png").read_bytes().startswith(b"\x89PNG")
        assert all(not v["found"] for v in run["environment"]["victims"])
        final = run["telemetry"][-1]
        assert float(final["distance_m"]) == pytest.approx(run["summary"]["distance_m"])
        assert float(final["coverage"]) == pytest.approx(run["summary"]["coverage"])
        assert len(run["summary"]["covered_cells"]) > 0
        for row in run["telemetry"]:
            assert float(row["time_s"]) == pytest.approx(float(row["environment_time_s"]))
            assert float(row["battery_wh"]) >= 0
            assert row["risk_prediction_score"] == ""
    for key in ("distance_m", "time_s", "energy_used_wh", "coverage", "status",
                "found_victim_ids", "covered_cells", "returned_to_base"):
        assert saved[0]["summary"][key] == saved[1]["summary"][key]
    assert saved[0]["environment"]["grid"] == saved[1]["environment"]["grid"]
    assert saved[0]["environment"]["victims"] == saved[1]["environment"]["victims"]
    assert saved[0]["metadata"]["code_version"] == saved[1]["metadata"]["code_version"]
    result = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts/inspect_run.py"), str(paths[0])],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    assert json.loads(result.stdout)["run_id"] == paths[0].name


def test_early_return_is_not_mission_completion(tmp_path, small_config):
    small_config["battery"]["capacity_wh"] = 0.01
    scenario = load_yaml("scenarios/s01_static_clear.yaml")
    path = demo.run_experiment(small_config, scenario, 42, tmp_path)
    summary = read_run(path)["summary"]
    assert summary["status"] == "returned_early"
    assert summary["returned_to_base"] is True
    assert summary["coverage_complete"] is False
    assert summary["termination_reason"] == "return_reserve_triggered"


def test_events_crossed_within_action_are_saved(tmp_path, small_config):
    scenario = load_yaml("scenarios/s01_static_clear.yaml")
    scenario["dynamic_events"] = [
        {"start": 0.5, "end": 0.75, "center": [3, 3], "radius": 1, "risk": 0.8},
        {"start": 1.0, "end": None, "center": [3, 3], "radius": 1, "risk": 0.8},
    ]
    path = demo.run_experiment(small_config, scenario, 42, tmp_path)
    rows = read_run(path)["telemetry"]
    assert any(0 in json.loads(row["started_event_ids"]) for row in rows)
    assert any(0 in json.loads(row["ended_event_ids"]) for row in rows)
    assert any(1 in json.loads(row["active_event_ids"]) for row in rows)


def test_demo_fault_leaves_readable_partial_run(tmp_path, small_config, monkeypatch):
    def fail_move(self, x, y):
        raise RuntimeError("injected movement fault")
    monkeypatch.setattr(demo.UAV, "move_to", fail_move)
    scenario = load_yaml("scenarios/s01_static_clear.yaml")
    with pytest.raises(RuntimeError, match="movement fault"):
        demo.run_experiment(small_config, scenario, 42, tmp_path)
    paths = list(tmp_path.iterdir())
    assert len(paths) == 1
    saved = read_run(paths[0])
    assert saved["metadata"]["status"] == "error"
    assert saved["summary"]["partial"] is True
    assert len(saved["telemetry"]) == 1


def test_help_does_not_import_fixtures_or_start_simulation():
    result = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts/run_demo.py"), "--help"],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    assert "--runs-dir" in result.stdout
