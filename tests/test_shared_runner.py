"""Method selection, explicit coverage policies and identical execution contracts."""
from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys
import numpy as np
import pytest
import yaml
from uav_sar.environment.grid_map import GridMap
from uav_sar.experiments.run_scenarios import load_experiment_config,run_batch,resolve_method,resolve_methods
from uav_sar.experiments.run_store import read_run,TELEMETRY_FIELDS
from uav_sar.experiments.metrics import audit_saved_run
from uav_sar.planning.coverage import lawnmower_order,row_endpoints
from uav_sar.uav.energy_model import EnergyModel
from uav_sar.visualization.replay import replay_frame
from uav_sar.utils.config import load_yaml

ROOT=Path(__file__).resolve().parents[1]
METHODS=["m1","m2","m3","greedy"]


def small_config():
    cfg=load_experiment_config(["experiments_baselines.yaml"])
    cfg["map"].update(width=6,height=6,obstacle_density=0)
    cfg["victims"].update(count=1,min_separation=1)
    cfg["ga"].update(population_size=4,generations=2,elitism_count=1)
    cfg["battery"]["capacity_wh"]=2.
    return cfg


def test_yaml_selection_cli_precedence_and_legacy_defaults():
    assert resolve_method({})=="greedy"
    assert resolve_methods({})==["m1","m2","m3"]
    cfg=small_config();original=deepcopy(cfg)
    assert resolve_method(cfg)=="m2"
    assert resolve_methods(cfg)==METHODS
    assert resolve_method(cfg,"greedy")=="greedy"
    assert resolve_methods(cfg,["greedy","m1"])==["greedy","m1"]
    assert cfg==original


@pytest.mark.parametrize("methods",[[],"m1",["m1","m1"],["m4"]])
def test_invalid_method_selection_fails_before_mission(tmp_path,methods):
    cfg=small_config();cfg["experiments"]["methods"]=methods
    with pytest.raises(ValueError):run_batch(cfg,[load_yaml("scenarios/s01_static_clear.yaml")],[42],None,tmp_path)
    assert not list(tmp_path.rglob("metadata.json"))


def test_m2_is_zigzag_coverage_order_not_only_a_pathfinder():
    grid=GridMap(np.array([[0,1,0,0],[0,0,1,0],[1,0,0,0]],dtype=np.int8),(0,0))
    assert lawnmower_order(grid)==[(0,0),(2,0),(3,0),(3,1),(1,1),(0,1),(1,2),(2,2),(3,2)]


def test_all_four_methods_use_same_state_physics_budget_metrics_and_schema(tmp_path):
    cfg=small_config();original=deepcopy(cfg);scenario=load_yaml("scenarios/s01_static_clear.yaml")
    paths,errors=run_batch(cfg,[scenario],[42,43],None,tmp_path)
    assert len(paths)==8 and errors==[] and cfg==original
    saved=[read_run(path) for path in paths]
    for seed in (42,43):
        group=[run for run in saved if run["metadata"]["seeds"]["environment"]==seed]
        assert len({run["metadata"]["pair_key"] for run in group})==1
        assert len({json.dumps({k:v for k,v in run["environment"].items() if k!="run_id"},sort_keys=True) for run in group})==1
        assert len({json.dumps({k:v for k,v in run["telemetry"][0].items() if k!="run_id"},sort_keys=True) for run in group})==1
    for run in saved:
        meta=run["metadata"];summary=run["summary"];rows=run["telemetry"]
        assert meta["schema_version"]==1 and list(rows[0])==list(TELEMETRY_FIELDS)
        assert meta["method"]==meta["config"]["experiments"]["method"]
        assert meta["config"]["experiments"]["methods"]==METHODS
        assert summary["returned_to_base"] and summary["battery_wh"]>=.4-1e-8
        audit=audit_saved_run(run);assert audit["consistent"] and not audit["partial"]
        assert sum(phase["distance_m"] for phase in audit["phases"].values())==pytest.approx(summary["distance_m"])
        frame=replay_frame(run,len(rows)-1)
        assert int(frame["covered"].sum())==len(summary["covered_cells"])
        energy=EnergyModel(meta["config"])
        for before,after in zip(rows,rows[1:]):
            if after["action"]!="move_scan" or after["action_success"].lower()!="true":continue
            dx,dy=int(after["x"])-int(before["x"]),int(after["y"])-int(before["y"])
            d,t,e=energy.move_cost(dx,dy,float(before["wind_speed_m_s"]),float(before["wind_dir_deg"]))
            st,se=energy.scan_cost()
            assert float(after["distance_m"])-float(before["distance_m"])==pytest.approx(d)
            assert float(after["time_s"])-float(before["time_s"])==pytest.approx(t+st)
            assert float(before["battery_wh"])-float(after["battery_wh"])==pytest.approx(e+se)
        info=summary["planner_info"]
        grid=GridMap(np.asarray(run["environment"]["grid"],dtype=np.int8),tuple(run["environment"]["base_station"]))
        if meta["method"]=="m2":
            assert info["waypoint_strategy"]=="lawnmower_all_free_cells"
            assert info["waypoints"]==[list(cell) for cell in lawnmower_order(grid)]
        if meta["method"] in {"m1","m3"}:
            initial=replay_frame(run,0)["covered"]
            cells=[(x,y) for y in range(grid.height) for x in range(grid.width) if grid.is_free(x,y) and not initial[y,x]]
            if meta["method"]=="m1":
                np.random.default_rng(seed=meta["seeds"]["planner"]).shuffle(cells)
                assert info["waypoints"]==[list(cell) for cell in cells]
            else:
                expected={cell for cell in row_endpoints(grid) if cell in set(cells)}
                assert {tuple(cell) for cell in info["waypoints"]}==expected


def test_cli_uses_yaml_and_explicit_method_overrides_it(tmp_path):
    cfg=small_config();cfg["experiments"].update(methods=["m2","greedy"],seeds=[42])
    config=tmp_path/"profile.yaml";config.write_text(yaml.safe_dump(cfg),encoding="utf-8")
    result=subprocess.run([sys.executable,"-B",str(ROOT/"scripts/run_all_experiments.py"),"--config",str(config),"--runs-dir",str(tmp_path/"batch")],capture_output=True,text=True,encoding="utf-8")
    assert result.returncode==0,result.stderr
    data=json.loads(result.stdout);assert not data["errors"] and len(data["runs"])==2
    assert {read_run(Path(p))["metadata"]["method"] for p in data["runs"]}=={"m2","greedy"}
    override=subprocess.run([sys.executable,"-B",str(ROOT/"scripts/run_all_experiments.py"),"--config",str(config),"--methods","m1","--runs-dir",str(tmp_path/"override")],capture_output=True,text=True,encoding="utf-8")
    assert override.returncode==0,override.stderr
    runs=json.loads(override.stdout)["runs"]
    assert len(runs)==1 and read_run(Path(runs[0]))["metadata"]["method"]=="m1"
    for explicit,expected in (([],"m2"),(["--method","greedy"],"greedy")):
        command=[sys.executable,"-B",str(ROOT/"scripts/run_demo.py"),"--config",str(config),"--runs-dir",str(tmp_path/"demo"),*explicit]
        result=subprocess.run(command,capture_output=True,text=True,encoding="utf-8")
        assert result.returncode==0,result.stderr
        assert read_run(Path(json.loads(result.stdout)["directory"]))["metadata"]["method"]==expected


def test_one_method_error_is_saved_and_does_not_stop_other_methods(tmp_path,monkeypatch):
    from uav_sar.uav.uav_model import UAV
    original=UAV.move_to
    def fail_only_m2(self,x,y):
        if self.cfg["experiments"]["method"]=="m2":raise RuntimeError("injected m2 failure")
        return original(self,x,y)
    monkeypatch.setattr(UAV,"move_to",fail_only_m2)
    paths,errors=run_batch(small_config(),[load_yaml("scenarios/s01_static_clear.yaml")],[42],None,tmp_path)
    assert len(paths)==3 and len(errors)==1 and errors[0]["method"]=="m2"
    assert "injected m2 failure" in errors[0]["error"]
    partial=[read_run(p.parent) for p in tmp_path.rglob("metadata.json") if json.loads(p.read_text(encoding="utf-8"))["status"]=="error"]
    assert len(partial)==1 and partial[0]["summary"]["partial"]


def test_unsupported_faults_remain_rejected_for_every_method(tmp_path):
    scenario=load_yaml("scenarios/s04_battery_drop.yaml")
    scenario["faults"]["unknown"]={}
    paths,errors=run_batch(small_config(),[scenario],[42],None,tmp_path)
    assert paths==[] and {error["method"] for error in errors}==set(METHODS)
    assert all("Unsupported internal fault" in error["error"] for error in errors)
    assert not list(tmp_path.rglob("metadata.json"))


@pytest.mark.parametrize("scenarios,seeds",[([],[42]),([None],[42]),([{}],[]),([{}],[42,42])])
def test_empty_or_invalid_batches_are_not_reported_as_success(tmp_path,scenarios,seeds):
    with pytest.raises(ValueError):run_batch(small_config(),scenarios,seeds,None,tmp_path)
    assert not list(tmp_path.rglob("metadata.json"))


@pytest.mark.parametrize("method",["m1","m2","greedy"])
def test_routing_weight_changes_variant_identity_without_breaking_pairing(tmp_path,method,monkeypatch):
    from uav_sar.integration import mission_controller as controller
    captured=[]
    class MetadataCaptured(Exception):pass
    def capture(root,metadata,environment):
        captured.append(deepcopy(metadata))
        raise MetadataCaptured()
    monkeypatch.setattr(controller,"RunStore",capture)
    scenario=load_yaml("scenarios/s01_static_clear.yaml")
    for weight in (0.,20.):
        cfg=small_config();cfg["path_planning"]["risk_weight"]=weight
        with pytest.raises(MetadataCaptured):
            controller.run_experiment(cfg,scenario,42,tmp_path,method=method)
    a,b=captured
    assert a["planner_signature"]!=b["planner_signature"]
    assert a["planner_config"]["path_planning"]["risk_weight"]==0
    assert b["planner_config"]["path_planning"]["risk_weight"]==20
    assert a["study_group"]==b["study_group"] and a["pair_key"]==b["pair_key"]
    assert not list(tmp_path.iterdir())


def test_api_batch_records_effective_selection_and_preserves_configured_defaults(tmp_path):
    cfg=small_config();original=deepcopy(cfg)
    scenario=load_yaml("scenarios/s01_static_clear.yaml");scenario["scenario_id"]="API_OVERRIDE_S01"
    snapshot=deepcopy(scenario)
    paths,errors=run_batch(cfg,[scenario],[99],["m2"],tmp_path)
    assert errors==[] and cfg==original and scenario==snapshot
    metadata=read_run(paths[0])["metadata"];effective=metadata["config"]["experiments"]
    assert effective["methods"]==["m2"] and effective["seeds"]==[99]
    assert effective["scenarios"]==[snapshot]
    assert effective["configured_batch"]=={key:original["experiments"][key] for key in ("methods","seeds","scenarios")}
    assert metadata["scenario"]==snapshot and metadata["seeds"]["environment"]==99


def test_cli_override_snapshot_can_replay_without_original_scenario_file(tmp_path):
    cfg=small_config();config=tmp_path/"defaults.yaml"
    config.write_text(yaml.safe_dump(cfg),encoding="utf-8")
    scenario=load_yaml("scenarios/s01_static_clear.yaml");scenario["scenario_id"]="CLI_OVERRIDE_S01"
    scenario_file=tmp_path/"override.yaml";scenario_file.write_text(yaml.safe_dump(scenario),encoding="utf-8")
    command=[sys.executable,"-B",str(ROOT/"scripts/run_all_experiments.py"),"--config",str(config),
             "--methods","m2","--seeds","99","--scenarios",str(scenario_file),"--runs-dir",str(tmp_path/"first")]
    first=subprocess.run(command,capture_output=True,text=True,encoding="utf-8")
    assert first.returncode==0,first.stderr
    saved=read_run(Path(json.loads(first.stdout)["runs"][0]))
    effective=saved["metadata"]["config"]
    assert effective["experiments"]["seeds"]==[99]
    assert effective["experiments"]["scenarios"]==[scenario]
    assert effective["experiments"]["configured_batch"]["seeds"]==[42,43]
    replay_config=tmp_path/"effective.yaml";replay_config.write_text(yaml.safe_dump(effective),encoding="utf-8")
    scenario_file.unlink()  # Only this test-created temporary input is removed.
    repeated=subprocess.run([sys.executable,"-B",str(ROOT/"scripts/run_all_experiments.py"),"--config",str(replay_config),
                             "--runs-dir",str(tmp_path/"replayed")],capture_output=True,text=True,encoding="utf-8")
    assert repeated.returncode==0,repeated.stderr
    rerun=read_run(Path(json.loads(repeated.stdout)["runs"][0]))
    assert rerun["metadata"]["run_id"]!=saved["metadata"]["run_id"]
    assert [{k:v for k,v in row.items() if k!="run_id"} for row in saved["telemetry"]]==[{k:v for k,v in row.items() if k!="run_id"} for row in rerun["telemetry"]]


def test_catalog_keeps_routing_variants_separate(tmp_path):
    from uav_sar.experiments.compare import catalog_runs,aggregate_runs
    scenario=load_yaml("scenarios/s01_static_clear.yaml")
    for weight in (0.,20.):
        cfg=small_config();cfg["path_planning"]["risk_weight"]=weight
        paths,errors=run_batch(cfg,[scenario],[42],["m2"],tmp_path)
        assert not errors and len(paths)==1
    frame,errors=catalog_runs(tmp_path)
    assert errors==[] and frame.study_group.nunique()==1
    assert frame.variant.nunique()==2
    statistics=aggregate_runs(frame)
    assert len(statistics)==2 and statistics.n_runs.eq(1).all()
