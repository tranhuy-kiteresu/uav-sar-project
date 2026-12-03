"""Persistence regressions without importing the simulator."""
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from uav_sar.experiments import run_store
from uav_sar.experiments.run_store import (
    RunStore, TELEMETRY_FIELDS, read_run, source_version,
)


def snapshot():
    row = {name: None for name in TELEMETRY_FIELDS if name not in {"run_id", "step"}}
    row.update(time_s=0.0, environment_time_s=0.0, x=1, y=1,
               active_event_ids=[], started_event_ids=[], ended_event_ids=[])
    return row


def test_two_runs_do_not_overwrite_and_roundtrip(tmp_path):
    paths = []
    for _ in range(2):
        with RunStore(tmp_path, {"method": "greedy"}, {"grid": [[0]]}) as store:
            store.append(snapshot())
            store.finish({"status": "completed", "termination_reason": "test",
                          "risk_prediction_score": None})
            paths.append(store.path)
    assert paths[0] != paths[1]
    for path in paths:
        saved = read_run(path)
        assert saved["environment"]["grid"] == [[0]]
        assert saved["summary"]["risk_prediction_score"] is None
        assert saved["telemetry"][0]["risk_prediction_score"] == ""
        assert saved["telemetry"][0]["active_event_ids"] == "[]"
        assert saved["metadata"]["status"] == "completed"


def test_collision_cannot_overwrite_existing_run(tmp_path, monkeypatch):
    frozen = datetime(2026, 10, 28, tzinfo=timezone.utc)
    monkeypatch.setattr(run_store, "datetime", SimpleNamespace(now=lambda tz: frozen))
    monkeypatch.setattr(run_store, "uuid4", lambda: SimpleNamespace(hex="a" * 32))
    with RunStore(tmp_path, {}, {}) as store:
        original = (store.path / "metadata.json").read_bytes()
        with pytest.raises(FileExistsError):
            RunStore(tmp_path, {}, {})
        assert (store.path / "metadata.json").read_bytes() == original
        store.finish({"status": "failed", "termination_reason": "test"})


def test_exception_preserves_partial_telemetry_and_propagates(tmp_path):
    with pytest.raises(ValueError, match="injected fault"):
        with RunStore(tmp_path, {}, {}) as store:
            store.append(snapshot())
            raise ValueError("injected fault")
    saved = read_run(store.path)
    assert saved["metadata"]["status"] == "error"
    assert saved["summary"]["partial"] is True
    assert saved["summary"]["telemetry_rows"] == 1
    assert saved["summary"]["last_telemetry"]["time_s"] == 0.0


def test_interrupt_preserves_recording(tmp_path):
    with pytest.raises(KeyboardInterrupt):
        with RunStore(tmp_path, {}, {}) as store:
            store.append(snapshot())
            raise KeyboardInterrupt()
    assert read_run(store.path)["metadata"]["status"] == "interrupted"


def test_running_data_is_flushed_and_missing_ai_is_not_zero(tmp_path):
    with RunStore(tmp_path, {}, {}) as store:
        store.append(snapshot())
        saved = read_run(store.path)
        assert len(saved["telemetry"]) == 1
        assert saved["summary"] is None
        assert saved["telemetry"][0]["risk_prediction_level"] == ""
        store.finish({"status": "returned_early", "termination_reason": "reserve"})
        with pytest.raises(RuntimeError):
            store.append(snapshot())


def test_reject_nonfinite_telemetry_without_writing_row(tmp_path):
    with RunStore(tmp_path, {}, {}) as store:
        row = snapshot()
        row["battery_wh"] = float("nan")
        with pytest.raises(ValueError):
            store.append(row)
        assert store.rows == 0
        store.finish({"status": "failed", "termination_reason": "invalid input"})
    assert read_run(store.path)["telemetry"] == []


def test_reader_rejects_mismatched_run(tmp_path):
    with RunStore(tmp_path, {}, {}) as store:
        store.finish({"status": "failed", "termination_reason": "test"})
    path = store.path / "summary.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    summary["run_id"] = "another_run"
    path.write_text(json.dumps(summary), encoding="utf-8")
    with pytest.raises(ValueError, match="Summary"):
        read_run(store.path)


def test_source_hash_changes_when_code_changes(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    path = source / "example.py"
    path.write_text("x = 1", encoding="utf-8")
    before = source_version(tmp_path)
    path.write_text("x = 2", encoding="utf-8")
    assert before != source_version(tmp_path)


def test_atomic_json_retries_transient_windows_lock_only(tmp_path, monkeypatch):
    from pathlib import Path
    original = Path.replace
    calls = []
    def transient(path, target):
        calls.append(path)
        if len(calls) == 1:
            error = PermissionError("temporary Windows lock")
            error.winerror = 5
            raise error
        return original(path, target)
    monkeypatch.setattr(Path, "replace", transient)
    monkeypatch.setattr(run_store.time, "sleep", lambda delay: None)
    path = tmp_path / "decision_trace.json"
    run_store._write_json(path, {"events": [1]})
    assert len(calls) == 2 and json.loads(path.read_text()) == {"events": [1]}
    def persistent(path, target):
        raise PermissionError("real permission failure")
    monkeypatch.setattr(Path, "replace", persistent)
    with pytest.raises(PermissionError):
        run_store._write_json(path, {"events": [2]})
    assert json.loads(path.read_text()) == {"events": [1]}
