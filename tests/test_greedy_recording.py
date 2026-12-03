"""Greedy data collection includes return costs and supports fully offline figures."""
import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pytest
from uav_sar.experiments.run_scenarios import load_experiment_config
from uav_sar.experiments.run_store import read_run
from uav_sar.experiments.metrics import audit_saved_run
from uav_sar.integration import mission_controller as controller
from uav_sar.visualization.replay import plot_battery

ROOT=Path(__file__).resolve().parents[1]


def small_config():
    cfg=load_experiment_config(["experiments_smoke.yaml"])
    cfg["map"].update(width=6,height=6,obstacle_density=0)
    cfg["zones"].update(p1_radius=[1,1])
    cfg["victims"].update(count=1,min_separation=1)
    return cfg


def run_saved(tmp_path,cfg=None):
    scenario={"scenario_id":"GREEDY_RECORD_TEST","weather":{"wind_speed":0},"dynamic_events":[]}
    path=controller.run_experiment(cfg or small_config(),scenario,42,tmp_path,method="greedy")
    return path,read_run(path)


def test_return_costs_and_final_summary_match_every_saved_action(tmp_path):
    path,saved=run_saved(tmp_path)
    assert saved["metadata"]["method"]=="greedy"
    audit=audit_saved_run(saved)
    assert audit["consistent"] and not audit["partial"]
    assert saved["summary"]["status"]=="completed"
    assert audit["phases"]["return"]["distance_m"]>0
    assert audit["phases"]["return"]["energy_wh"]>0
    for total,field in (("distance_m","distance_m"),("energy_wh","energy_used_wh"),("time_s","time_s")):
        assert sum(phase[total] for phase in audit["phases"].values())==pytest.approx(saved["summary"][field])
    corrupted=deepcopy(saved);corrupted["summary"]["distance_m"]+=1
    assert not audit_saved_run(corrupted)["consistent"]
    figure=plot_battery(saved)
    np.testing.assert_allclose(figure.axes[0].lines[0].get_xdata(),[float(row["time_s"]) for row in saved["telemetry"]])
    np.testing.assert_allclose(figure.axes[0].lines[0].get_ydata(),[float(row["battery_wh"]) for row in saved["telemetry"]])
    plt.close(figure)


def test_offline_export_blocks_simulator_import_and_preserves_archive(tmp_path):
    path,saved=run_saved(tmp_path/"runs");output=tmp_path/"offline"
    code="""import importlib.abc,sys,runpy
class BlockSimulator(importlib.abc.MetaPathFinder):
 def find_spec(self,fullname,path=None,target=None):
  if fullname in {'uav_sar.uav.uav_model','uav_sar.integration.mission_controller'}:
   raise AssertionError('Offline reader imported simulator')
sys.meta_path.insert(0,BlockSimulator())
sys.argv=['inspect_run',sys.argv[1],'--export-dir',sys.argv[2]]
runpy.run_path(INSPECT,run_name='__main__')
""".replace("INSPECT",repr(str(ROOT/"scripts/inspect_run.py")))
    result=subprocess.run([sys.executable,"-B","-c",code,str(path),str(output)],capture_output=True,text=True,encoding="utf-8")
    assert result.returncode==0,result.stderr
    report=json.loads((output/"audit.json").read_text(encoding="utf-8"))
    assert report["consistent"] and report["source_artifacts_unchanged"]
    for name in ("trajectory.png","battery.png"):assert (output/name).read_bytes().startswith(b"\x89PNG")
    before=(output/"audit.json").read_bytes()
    collision=subprocess.run([sys.executable,"-B",str(ROOT/"scripts/inspect_run.py"),str(path),"--export-dir",str(output)],capture_output=True)
    assert collision.returncode!=0 and before==(output/"audit.json").read_bytes()


def test_missing_search_route_is_recorded_as_early_return(tmp_path,monkeypatch):
    monkeypatch.setattr(controller,"astar",lambda *args,**kwargs:[])
    path,saved=run_saved(tmp_path)
    assert saved["summary"]["status"]=="returned_early"
    assert saved["summary"]["termination_reason"]=="target_unreachable"
    assert audit_saved_run(saved)["consistent"]


def test_injected_loss_before_landing_reports_energy_failure_not_completion(tmp_path,monkeypatch):
    original=controller.UAV.move_to
    def inject_loss(self,x,y):
        if (x,y)==self.env.map.base_station and self.state.pos!=self.env.map.base_station:
            self.state.battery_wh=0.
            self.state.energy_used_wh=self.state.battery_capacity_wh
        return original(self,x,y)
    monkeypatch.setattr(controller.UAV,"move_to",inject_loss)
    path,saved=run_saved(tmp_path)
    assert saved["summary"]["status"]=="failed"
    assert saved["summary"]["termination_reason"]=="return_insufficient_energy"
    assert not saved["summary"]["returned_to_base"]
    assert saved["summary"]["battery_wh"]==0


def test_python_error_keeps_a_readable_partial_greedy_run(tmp_path,monkeypatch):
    def broken_move(self,x,y):raise RuntimeError("greedy diagnostic failure")
    monkeypatch.setattr(controller.UAV,"move_to",broken_move)
    with pytest.raises(RuntimeError,match="diagnostic failure"):run_saved(tmp_path)
    saved=read_run(next(tmp_path.glob("*/metadata.json")).parent)
    assert saved["metadata"]["method"]=="greedy"
    assert saved["metadata"]["status"]=="error" and saved["summary"]["partial"]
    assert "greedy diagnostic failure" in saved["metadata"]["termination_reason"]
