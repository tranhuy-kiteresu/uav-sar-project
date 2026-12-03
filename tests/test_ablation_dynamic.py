"""Shared-pool ablation and independent dynamic-environment regressions."""
import json
import math
import zipfile

import numpy as np
import pytest

from uav_sar.environment.dynamic_events import DynamicEvents
from uav_sar.environment.grid_map import GridMap
from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.environment.weather import Weather
from uav_sar.experiments.run_scenarios import load_experiment_config,run_batch
from uav_sar.experiments.run_store import read_run,save_source_snapshot,source_version
from uav_sar.integration.mission_controller import run_experiment
from uav_sar.uav.energy_model import EnergyModel
from uav_sar.utils.config import load_yaml


def small_config():
    cfg=load_experiment_config(["experiments_ablation.yaml","experiments_smoke.yaml"])
    cfg["map"].update(width=8,height=8,obstacle_density=0)
    cfg["ga"].update(population_size=4,generations=2,elitism_count=1)
    cfg["experiments"]["profile"]="test"
    return cfg


def test_three_policies_have_identical_waypoint_pool_and_environment(tmp_path):
    cfg=small_config()
    paths,errors=run_batch(cfg,[load_yaml("scenarios/s01_static_clear.yaml")],[42],
                           ["row_order","row_random","m3"],tmp_path)
    assert not errors
    saved=[read_run(path) for path in paths]
    assert len({r["metadata"]["pair_key"] for r in saved})==1
    infos=[r["summary"]["planner_info"] for r in saved]
    assert len({info["waypoint_pool_sha256"] for info in infos})==1
    for info in infos:
        assert sorted(info["waypoints"])==info["waypoint_pool"]
        assert len(info["waypoints"])==len(set(map(tuple,info["waypoints"])))
    assert infos[0]["waypoints"]!=infos[1]["waypoints"]
    assert all(r["summary"]["returned_to_base"] for r in saved)


def test_risk_disk_skips_obstacles_and_does_not_accumulate():
    grid=np.zeros((7,7),dtype=np.int8);grid[3,3]=1
    gm=GridMap(grid,(0,0));risk=np.zeros_like(grid,dtype=np.float32)
    event={"start":1,"end":4,"center":[3,3],"radius":2,"risk":0.9}
    events=DynamicEvents([event,event])
    events.update_risk_map(risk,gm,0);assert not risk.any()
    events.update_risk_map(risk,gm,1)
    assert risk[3,3]==0 and risk[3,4]==1
    assert risk[5,5]==0
    snapshot=risk.copy();events.update_risk_map(risk,gm,2)
    np.testing.assert_equal(risk,snapshot)
    assert events.on_path([(4,3)],2)
    assert not events.on_path([(5,5)],2)
    events.update_risk_map(risk,gm,4);assert not risk.any()


@pytest.mark.parametrize("updates",[{"start":-1},{"end":float('nan')},{"end":0},
                                       {"radius":-1},{"radius":1.5},{"risk":1.1}])
def test_invalid_dynamic_event_rejected(updates):
    with pytest.raises(ValueError):
        DynamicEvents([{**{"start":1,"center":[1,1]},**updates}])


@pytest.mark.parametrize("cfg",[{"wind_speed_profile":"unknown"},
    {"wind_speed":-1},{"wind_speed":float('nan')},
    {"wind_speed_profile":"ramp","wind_ramp_duration_s":0},
    {"wind_speed_profile":"sine","wind_sine_period_s":0},
    {"wind_speed_profile":"ramp","wind_speed":3,"wind_max":2}])
def test_invalid_weather_rejected(cfg):
    with pytest.raises(ValueError):Weather(cfg)


def test_weather_profiles_match_closed_form_and_reset_preserves_scenario():
    ramp=Weather({"wind_speed_profile":"ramp","wind_speed":2,"wind_max":6,
                  "wind_ramp_duration_s":4})
    assert [ramp.step(t).wind_speed for t in (0,2,4,10)]==[2,4,6,6]
    sine=Weather({"wind_speed_profile":"sine","wind_speed":2,"wind_max":6,
                  "wind_sine_period_s":8})
    assert [sine.step(t).wind_speed for t in (0,2,4,6,8)]==pytest.approx([4,6,4,2,4])
    scenario={"weather":ramp.config,"dynamic_events":[
        {"start":0,"end":None,"center":[1,1],"radius":1,"risk":0.8},
        {"start":2,"end":None,"center":[2,2],"radius":1,"risk":0.9}]}
    env=SAREnvironment.from_config(small_config(),42,scenario);env.step(0)
    initial=env.risk_map.copy();assert env.step(3)["new_events"]==[scenario["dynamic_events"][1]]
    env.reset();assert env.t==0 and env.weather.wind_speed==2
    np.testing.assert_equal(env.risk_map,initial)
    assert env.step(3)["new_events"]==[scenario["dynamic_events"][1]]
    with pytest.raises(ValueError):env.step(-1)
    with pytest.raises(ValueError):env.step(float('nan'))


def test_recorded_dynamic_wind_energy_and_event_boundaries(tmp_path):
    cfg=small_config()
    scenario={"scenario_id":"TEST_DYNAMIC","weather":{"wind_speed_profile":"ramp",
        "wind_speed":0,"wind_max":2,"wind_ramp_duration_s":5,"wind_dir_deg":0},
        "dynamic_events":[{"start":1,"end":8,"center":[2,2],"radius":3,"risk":0.4},
                          {"start":2,"end":None,"center":[4,4],"radius":2,"risk":0.8}]}
    saved=read_run(run_experiment(cfg,scenario,42,tmp_path,method="row_order"))
    rows=saved["telemetry"];energy=EnergyModel(cfg)
    assert float(rows[-1]["time_s"])>8
    for row in rows:
        t=float(row["time_s"])
        assert float(row["wind_speed_m_s"])==pytest.approx(2*min(1,t/5))
        assert json.loads(row["active_event_ids"])==[i for i,e in enumerate(scenario["dynamic_events"])
                if e["start"]<=t and (e["end"] is None or t<e["end"])]
        assert float(row["time_s"])==float(row["environment_time_s"])
    for previous,current in zip(rows,rows[1:]):
        if current["action"]!="move_scan":continue
        dx,dy=int(current["x"])-int(previous["x"]),int(current["y"])-int(previous["y"])
        _,fly_s,fly_wh=energy.move_cost(dx,dy,float(previous["wind_speed_m_s"]),0)
        scan_s,scan_wh=energy.scan_cost()
        assert float(current["time_s"])-float(previous["time_s"])==pytest.approx(fly_s+scan_s)
        assert float(previous["battery_wh"])-float(current["battery_wh"])==pytest.approx(fly_wh+scan_wh)
    assert saved["summary"]["returned_to_base"]


def test_source_snapshot_contains_reproducible_source_and_excludes_data(tmp_path):
    root=tmp_path/'project';(root/'src').mkdir(parents=True);(root/'configs').mkdir()
    (root/'src/test.py').write_text('x=1',encoding='utf-8')
    (root/'configs/test.yaml').write_text('x: 1',encoding='utf-8')
    (root/'.env').write_text('secret',encoding='utf-8')
    destination=tmp_path/'snapshot.zip';result=save_source_snapshot(root,destination)
    with zipfile.ZipFile(destination) as archive:
        assert set(archive.namelist())=={'src/test.py','configs/test.yaml','SOURCE_VERSION.json'}
        assert json.loads(archive.read('SOURCE_VERSION.json'))==source_version(root)
        archive.extractall(tmp_path/'restored')
    assert source_version(tmp_path/'restored')==result['source_version']
    with pytest.raises(FileExistsError):save_source_snapshot(root,destination)
