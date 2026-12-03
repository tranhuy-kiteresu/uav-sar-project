"""Saved-run deltas and overlays do not depend on live simulation objects."""
from copy import deepcopy
import json
import math
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import pytest
from uav_sar.experiments.run_store import RunStore,TELEMETRY_FIELDS,read_run
from uav_sar.experiments.compare import compare_two_runs
from uav_sar.visualization.replay import overlay_incompatibility,plot_run_overlay


def make_archive(root,method="m1",status="completed",reason=None):
    """Create synthetic saved records only; never construct a UAV or environment."""
    meta={"method":method,"scenario_id":"S01","profile":"ui_fixture","protocol":"fixture-v1",
          "seeds":{"environment":42,"planner":42},"pair_key":"same_pair","study_group":"same_study",
          "planner_signature":method,"config":{"uav":{"scan_radius":1},"battery":{"capacity_wh":80,"reserve_ratio":.2}}}
    env={"grid":[[0,0,0],[0,0,0]],"priority":[[1,2,3],[1,2,3]],
         "base_station":[0,0],"cell_size_m":10,"dynamic_events":[],"victims":[]}
    try:
        with RunStore(root,meta,env) as store:
            positions=[(0,0),(1,0)] if status=="error" else [(0,0),(1,0),(1,1),(0,0)]
            distance=0.
            for i,(x,y) in enumerate(positions):
                if i:distance+=math.hypot(x-positions[i-1][0],y-positions[i-1][1])*10
                row=dict.fromkeys(set(TELEMETRY_FIELDS)-{"run_id","step"},None)
                row.update(time_s=i*3.,environment_time_s=i*3.,phase="initial" if not i else "return" if i==3 else "search",
                           action="initialize" if not i else "move_scan",action_success=True,x=x,y=y,
                           battery_wh=80-i*.1,battery_ratio=(80-i*.1)/80,energy_used_wh=i*.1,distance_m=distance,
                           coverage=1 if i==3 else .5,weighted_coverage=1 if i==3 else .6,
                           victims_found=0,found_victim_ids=[],wind_speed_m_s=0,wind_dir_deg=0,temperature_c=28,
                           environment_risk_at_uav=0,environment_risk_max=0,
                           active_event_ids=[],started_event_ids=[],ended_event_ids=[])
                store.append(row)
            if status=="error":raise RuntimeError(reason or "saved diagnostic failure")
            store.finish({"status":status,"termination_reason":reason or "fixture_complete","partial":False,
                          "distance_m":distance,"time_s":9,"energy_used_wh":.3,"battery_wh":79.7,
                          "coverage":1.,"weighted_coverage":1.,"victims_found":0,"returned_to_base":True})
    except RuntimeError:
        if status!="error":raise
    return store.path


def test_deltas_preserve_missing_values_and_use_partial_last_row(tmp_path):
    a=read_run(make_archive(tmp_path));b=read_run(make_archive(tmp_path,"m2",status="error"))
    b["telemetry"][-1]["energy_used_wh"]=""
    table=compare_two_runs(a,b).set_index("metric")
    assert table.loc["distance_m","delta_b_minus_a"]==pytest.approx(10-a["summary"]["distance_m"])
    assert table.loc["coverage","run_b"]==.5
    assert pd.isna(table.loc["energy_used_wh","run_b"])
    assert pd.isna(table.loc["energy_used_wh","delta_b_minus_a"])
    assert table.loc["victims_found","run_b"]==0


def test_overlay_uses_only_successful_recorded_segments_and_return_style(tmp_path):
    a=read_run(make_archive(tmp_path));b=read_run(make_archive(tmp_path,"m2"))
    b["telemetry"][1]["action_success"]="False"
    assert overlay_incompatibility(a,b) is None
    figure=plot_run_overlay(a,b)
    collections={item.get_label():item for item in figure.axes[0].collections if "search" in item.get_label() or "return" in item.get_label()}
    assert len(collections["A m1: search"].get_segments())==2
    assert len(collections["B m2: search"].get_segments())==1
    assert len(collections["A m1: return"].get_segments())==1
    np.testing.assert_allclose(collections["A m1: return"].get_segments()[0],[[1,1],[0,0]])
    plt.close(figure)


@pytest.mark.parametrize("field,value",[("grid",[[0,1,0],[0,0,0]]),("base_station",[1,0]),("cell_size_m",20)])
def test_overlay_rejects_incompatible_geometry(tmp_path,field,value):
    a=read_run(make_archive(tmp_path));b=deepcopy(a);b["environment"][field]=value
    assert overlay_incompatibility(a,b)
    with pytest.raises(ValueError):plot_run_overlay(a,b)


def test_overlay_handles_missing_legacy_geometry(tmp_path):
    a=read_run(make_archive(tmp_path));b=deepcopy(a);del b["environment"]["cell_size_m"]
    assert "thiếu" in overlay_incompatibility(a,b)
