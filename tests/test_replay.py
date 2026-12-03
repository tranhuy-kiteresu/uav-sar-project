"""Offline replay agrees with recorded coverage/risk and keeps legacy semantics."""
import json
from copy import deepcopy

import matplotlib.pyplot as plt
import numpy as np
import pytest

from test_ablation_dynamic import small_config
from uav_sar.experiments.run_store import read_run
from uav_sar.integration.mission_controller import run_experiment
from uav_sar.visualization.replay import replay_frame,event_timeline,plot_replay


def test_replay_matches_recorded_coverage_risk_and_observation_delay(tmp_path):
    scenario={"scenario_id":"REPLAY_TEST","weather":{"wind_speed":0},"dynamic_events":[
        {"start":1,"end":5,"center":[2,2],"radius":3,"risk":0.8},
        {"start":2,"end":None,"center":[4,4],"radius":2,"risk":0.6}]}
    saved=read_run(run_experiment(small_config(),scenario,42,tmp_path,method="row_order"))
    for index,row in enumerate(saved['telemetry']):
        frame=replay_frame(saved,index);free=frame['grid']==0
        assert frame['covered'].sum()/free.sum()==pytest.approx(float(row['coverage']))
        assert frame['risk'].max()==pytest.approx(float(row['environment_risk_max']))
        x,y=frame['position']
        assert frame['risk'][y,x]==pytest.approx(float(row['environment_risk_at_uav']))
        assert not frame['risk'][~free].any()
    timeline=event_timeline(saved)
    assert timeline[0]['first_observed_s']>=1 and timeline[0]['end_observed_s']>=5
    assert timeline[1]['end_s'] is None and timeline[1]['end_observed_s'] is None
    figure=plot_replay(saved,len(saved['telemetry'])-1)
    assert figure.axes[0].get_xlabel()=='x (grid cells)'
    plt.close(figure)
    with pytest.raises(ValueError):replay_frame(saved,-1)


def test_legacy_replay_preserves_risk_on_obstacle():
    row={'time_s':'1','x':'0','y':'0','action':'initialize','action_success':'True'}
    saved={'metadata':{'config':{'uav':{'scan_radius':1}}},
        'environment':{'grid':[[0,1],[0,0]],'base_station':[0,0],
          'dynamic_events':[{'start':0,'end':None,'center':[1,0],'radius':0,'risk':1}]},
        'telemetry':[row]}
    legacy=replay_frame(saved,0);assert legacy['risk'][0,1]==1
    saved['metadata']['risk_geometry_version']='free-cells-disk-v2'
    assert replay_frame(saved,0)['risk'][0,1]==0
