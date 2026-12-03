"""Scientific comparison must not pool incompatible or duplicate observations."""
import pandas as pd
import pytest

from uav_sar.experiments.compare import aggregate_runs, catalog_runs, paired_differences
from uav_sar.experiments.run_store import RunStore, TELEMETRY_FIELDS


def make_saved_run(root, method="m1", pair_key="same", coverage=0.5, distance=100.0):
    row = {name: None for name in TELEMETRY_FIELDS if name not in {"run_id", "step"}}
    row.update(time_s=1.0, environment_time_s=1.0, x=0, y=0, coverage=coverage,
               weighted_coverage=coverage, distance_m=distance, battery_wh=10,
               environment_risk_at_uav=0.0, found_victim_ids=[], active_event_ids=[],
               started_event_ids=[], ended_event_ids=[])
    metadata = {"method": method, "protocol": "test-v2", "study_group": "study",
                "pair_key": pair_key, "planner_signature": method, "scenario_id": "S01",
                "seeds": {"environment": 42, "planner": 42}, "profile": "test",
                "code_version": {"sha256": "test"}}
    with RunStore(root, metadata, {"grid": [[0, 0], [0, 0]]}) as store:
        store.append(row)
        store.finish({"status": "returned_early", "termination_reason": "test",
                      "partial": False, "coverage": coverage, "distance_m": distance,
                      "returned_to_base": True, "time_s": 1, "energy_used_wh": 1})
    return store.path


def test_missing_coverage_is_not_zero_distance(tmp_path):
    make_saved_run(tmp_path, "m1", coverage=0.5)
    frame, errors = catalog_runs(tmp_path, 0.9)
    assert errors == []
    assert pd.isna(frame.iloc[0].distance_at_target_m)
    result = aggregate_runs(frame).iloc[0]
    assert result.n_target_reached == 0
    assert result.target_rate == 0
    assert pd.isna(result.distance_at_target_m_mean)
    assert pd.isna(result.distance_m_std)


def test_paired_comparison_excludes_duplicates_and_incompatible_environments(tmp_path):
    make_saved_run(tmp_path, "m1", coverage=1, distance=100)
    make_saved_run(tmp_path, "m2", coverage=1, distance=80)
    frame, _ = catalog_runs(tmp_path, 0.9)
    pairs, diagnostics = paired_differences(frame, "m1/m1", "m2/m2")
    assert diagnostics["pairs"] == 1
    assert pairs.iloc[0].candidate_minus_baseline == -20
    assert pairs.iloc[0].improvement_pct == 20
    make_saved_run(tmp_path, "m1", coverage=1, distance=110)
    frame, _ = catalog_runs(tmp_path, 0.9)
    pairs, diagnostics = paired_differences(frame, "m1/m1", "m2/m2")
    assert pairs.empty
    assert diagnostics["missing_or_duplicate"] == 1
    frame.loc[frame.method == "m2", "pair_key"] = "different_environment"
    pairs, _ = paired_differences(frame, "m1/m1", "m2/m2")
    assert pairs.empty


def test_grouping_keeps_protocol_studies_separate(tmp_path):
    make_saved_run(tmp_path, "m1", coverage=1)
    frame, _ = catalog_runs(tmp_path, 0.9)
    other = frame.copy()
    other["study_group"] = "other_protocol"
    result = aggregate_runs(pd.concat([frame, other], ignore_index=True))
    assert len(result) == 2


def test_catalog_reports_damaged_archive_and_validates_target(tmp_path):
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "metadata.json").write_text("{}", encoding="utf-8")
    frame, errors = catalog_runs(tmp_path)
    assert frame.empty and len(errors) == 1
    with pytest.raises(ValueError):
        catalog_runs(tmp_path, 0)
