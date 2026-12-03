"""Runtime progression, reserve enforcement and deterministic incident responses."""
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest

from uav_sar.experiments.mission_conditions import mitigation
from uav_sar.experiments.mission_io import mission_defaults
from uav_sar.experiments.mission_runtime import INJECTABLE, run_mission


@pytest.fixture
def setup():
    root=Path(__file__).resolve().parents[1]
    cfg,catalog,mission,battery=mission_defaults(root)
    mission.update(search_area_xyxy=[0,0,10,10],no_target_timeout_s=2.)
    mission["conditions"]["detection_probability"]=1.
    shape=(11,11)
    layers={key:np.full(shape,value) for key,value in {
        "blocked":False,"priority":1,"wind_x_m_s":.9,"wind_y_m_s":0.,
        "wind_speed_m_s":.9,"gps_quality":.85,"link_quality":.85,"temperature_c":26.,
        "visibility":1.,"turbulence":.1,"traversal_risk":.2,"elevation_m":4.,"slope_deg":.5,
    }.items()}
    scenario={"map_id":"SAR-0003","base_xy":[0,0]}
    labels={"victims":[{"x":9,"y":9,"id":"V1"}]}
    return mission,battery,scenario,layers,labels,cfg,catalog


def test_mission_search_returns_and_reports(setup):
    mission,battery,*tail=setup
    report=run_mission(mission,battery,*tail)
    codes=[event["event_code"] for event in report["events"]]
    assert report["status"]=="completed" and report["found"]==["V1"]
    assert report["position_xy"]==(0,0) and report["energy_left_wh"]>=report["reserve_wh"]
    assert report["elapsed_s"]<=mission["max_duration_s"]
    assert report["battery_loss_wh"]==0. and report["plan"]["projected_energy_wh"]>0
    assert "NO_TARGET" in codes and "TAKEOFF" in codes and "LANDING" in codes
    assert codes[-1]=="MISSION_END"
    assert all(observation["battery_wh"]>=report["reserve_wh"] for observation in report["stages"])


@pytest.mark.parametrize("code",sorted(INJECTABLE))
def test_each_injected_fault_is_logged_and_fails_or_returns_without_search_resumption(setup,code):
    mission,battery,*tail=setup
    mission["faults"]=[dict(at_s=2.,code=code,**({"cell_xy":[10,10]} if code=="NO_FLY" else {}))]
    report=run_mission(mission,battery,*tail)
    events=report["events"]
    hit=next(event for event in events if event["event_code"]==code)
    assert hit["at_s"]>=2.
    assert report["status"] in {"returned_after_incident","aborted_in_place"}
    if code in {"GPS_LOSS","COLLISION","MOTOR_FAULT","HIGH_WIND"}:
        assert report["status"]=="aborted_in_place"
        assert not any(event["event_code"]=="LANDING" for event in events)
    else:
        assert report["status"]=="returned_after_incident" and report["position_xy"]==(0,0)
        assert report["energy_left_wh"]>=report["reserve_wh"]
    assert not any(s["phase"]=="search" and s["time_s"]>hit["at_s"]+.001 for s in report["stages"])


@pytest.mark.parametrize("field,value,error",
                         [("remaining_percent",5.,"BATTERY_INSUFFICIENT"),("temperature_c",70.,"BATTERY_OVERHEAT")])
def test_preflight_rejects_unusable_battery(setup,field,value,error):
    mission,battery,*tail=setup
    battery[field]=value
    report=run_mission(mission,battery,*tail)
    assert report["status"]=="preflight_rejected" and report["elapsed_s"]==0
    assert report["plan"] is None
    assert report["incident"]==error and not any(e["event_code"]=="TAKEOFF" for e in report["events"])


def test_mission_uses_selected_map_with_or_without_legacy_map_id(setup):
    mission,battery,scenario,*tail=setup
    assert "map_id" not in mission
    for legacy in ({}, {"map_id":"SAR-0003"}):
        selected = dict(scenario,map_id="SAR-0378")
        report = run_mission(dict(mission,**legacy),battery,selected,*tail)
        assert report["map_id"]=="SAR-0378"
        assert report["status"]=="completed"


def test_invalid_version_and_bad_fault_rejected(setup):
    mission,battery,*tail=setup
    with pytest.raises(ValueError,match="Phiên bản"):
        run_mission(dict(mission,version="unknown"),battery,*tail)
    bad=deepcopy(mission)
    bad["faults"]=[dict(at_s=5,code="NO_FLY",cell_xy=[-1,0])]
    with pytest.raises(ValueError,match="Ô cấm bay"):
        run_mission(bad,battery,*tail)


def test_manual_waypoints_stay_ordered_and_are_checked(setup):
    mission,battery,scenario,layers,labels,cfg,catalog=setup
    mission["waypoints_xy"]=[[3,0],[3,3]]
    report=run_mission(mission,battery,scenario,layers,labels,cfg,catalog)
    steps=[s["position_xy"] for s in report["stages"] if s["phase"]=="search"]
    assert steps.index((3,0)) < steps.index((3,3))
    layers["gps_quality"][3,3]=.1
    report=run_mission(mission,battery,scenario,layers,labels,cfg,catalog)
    assert report["status"]=="preflight_rejected" and report["incident"]=="WAYPOINT_UNAVAILABLE"


def test_low_detection_is_distinct_from_geometric_coverage_and_keeps_map(setup):
    mission,battery,scenario,layers,labels,cfg,catalog=setup
    snapshots={key:field.copy() for key,field in layers.items()}
    mission["conditions"]["detection_probability"]=0.
    first=run_mission(mission,battery,scenario,layers,labels,cfg,catalog)
    second=run_mission(mission,battery,scenario,layers,labels,cfg,catalog)
    assert first["status"]=="completed" and first["coverage"]==1
    assert first["found"]==[] and first["coverage"]>0 and first["detection_attempts"]>0
    assert first["timing"]["first_detection_s"] is None
    assert first["timing"]["all_detected_s"] is None
    items={item["code"]:item for item in first["postflight_review"]["items"]}
    assert "REVIEW_SENSOR" in items and "0/1" in items["REVIEW_SENSOR"]["condition"]
    assert "quét" in items["REPEAT_VALIDATION"]["condition"]
    assert first["timing"]["search_s"]+first["timing"]["return_s"]==pytest.approx(first["elapsed_s"],abs=.002)
    assert first["detections"]==second["detections"]
    assert first["stages"]==second["stages"]
    assert all(np.array_equal(layers[key],old) for key,old in snapshots.items())


def test_hidden_victim_count_cannot_change_flight_or_completion(setup):
    mission,battery,scenario,layers,_,cfg,catalog=setup
    labels={"victims":[{"x":1,"y":0,"id":"V1"}]}
    detected=run_mission(mission,battery,scenario,layers,labels,cfg,catalog)
    empty=run_mission(mission,battery,scenario,layers,{"victims":[]},cfg,catalog)
    assert detected["timing"]["all_detected_s"] < detected["timing"]["search_s"]
    assert empty["timing"]["all_detected_s"] is None
    assert detected["status"]==empty["status"]=="completed"
    assert detected["search_stop_rule"]=="unknown-victim-count"
    assert [(s["phase"],s["position_xy"],s["time_s"]) for s in detected["stages"]] == [
        (s["phase"],s["position_xy"],s["time_s"]) for s in empty["stages"]
    ]


def test_gust_changes_navigation_and_drives_postflight_delay(setup):
    mission,battery,*tail=setup
    mission["conditions"].update(gust_at_s=4.,gust_duration_s=60.,gust_m_s=6.)
    report=run_mission(mission,battery,*tail)
    assert report["status"]=="aborted_in_place" and report["incident"]=="WIND_GUST_LIMIT"
    assert {"WIND_GUST","WIND_GUST_LIMIT"} <= {e["event_code"] for e in report["events"]}
    assert report["timing"]["search_s"]>=4 and report["timing"]["return_s"]==0
    assert "WAIT_WEATHER" in [item["code"] for item in report["postflight_review"]["items"]]


def test_motor_temperature_changes_in_flight_without_injected_fault(setup):
    mission,battery,*tail=setup
    mission["conditions"].update(motor_start_c=65.,motor_limit_c=68.,motor_load=2.)
    report=run_mission(mission,battery,*tail)
    assert report["status"] in {"returned_after_incident","aborted_in_place"}
    assert any(event["event_code"]=="MOTOR_OVERHEAT" for event in report["events"])
    assert any(s["motor_temperature_c"]>68 for s in report["stages"])
    assert "COOL_MOTOR" in [item["code"] for item in report["postflight_review"]["items"]]


def test_sensor_incident_has_a_concrete_diagnosis_and_repair_comparison(setup):
    mission,battery,*tail=setup
    mission["faults"]=[{"at_s":2.,"code":"SENSOR_FAULT"}]
    report=run_mission(mission,battery,*tail)
    advice=report["postflight_review"]["items"][0]
    assert advice["code"]=="CHECK_SENSOR"
    assert "Camera" in advice["condition"] and "giây" in advice["condition"]
    assert "Kiểm tra camera" in advice["action"]
    adjusted,pack,changes=mitigation(mission,battery,report)
    assert adjusted["faults"]==[] and adjusted["sensor_ready"]
    assert mission["faults"] and any("đối chứng" in step for step in changes)
    assert run_mission(adjusted,pack,*tail)["status"]=="completed"
