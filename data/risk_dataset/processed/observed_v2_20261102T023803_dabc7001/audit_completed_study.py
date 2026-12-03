"""Audit a completed frozen v2 study; no fitting, simulation or source mutation."""
from pathlib import Path
from collections import Counter,defaultdict
import hashlib
import json
import sys
import csv
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"src"))
from uav_sar.experiments.run_store import read_run,source_version
from uav_sar.experiments.metrics import audit_saved_run
from uav_sar.risk.dataset_generator import artifact_hash
from uav_sar.risk.risk_model import RiskModel
from uav_sar.risk.observations import FEATURES_V2
study=Path(__file__).resolve().parent
registration=json.loads((study/"registration.json").read_text(encoding="utf-8"))
cfg=registration["config"]
manifest=json.loads((study/"dataset/manifest.json").read_text(encoding="utf-8"))
report=json.loads((study/"report.json").read_text(encoding="utf-8"))
selection=json.loads((study/"models/selection.json").read_text(encoding="utf-8"))
assert source_version(ROOT)==registration["source"]
assert hashlib.sha256((study/"source_snapshot.zip").read_bytes()).hexdigest()==registration["snapshot"]["sha256"]
assert hashlib.sha256((study/"dataset/dataset.csv").read_bytes()).hexdigest()==manifest["dataset_sha256"]
assert report["source_unchanged"] and report["archives_unchanged"] and not report["m4_enabled"]
assert selection["selected"]==max(selection["validation"],key=lambda k:selection["validation"][k]["macro_f1"])==report["selected_model"]
assert (study/"models/selection.json").stat().st_mtime_ns<=(study/"report.json").stat().st_mtime_ns
frame=pd.read_csv(study/"dataset/dataset.csv",float_precision="round_trip")
assert set(FEATURES_V2)==set(manifest["features"])
assert frame.groupby("mission_group").split.nunique().max()==1
assert set(frame[frame.split=="test"].scenario_family)=={"double_onset"}
assert not set(frame[frame.split.isin(["train","validation","calibration"])].scenario_family)&{"double_onset"}
old=frame[frame.split=="development"]
assert set(old.environment_seed)==set(range(1600,1630))
assert old.route_missing.eq(1).all() and old.observation_mode.eq("local_only_development").all()
assert old.known_route_m.eq(0).all() and old.route_risk_max.eq(0).all()
by_run={run:g for run,g in frame.groupby("run_id")}
pairs={};physical_rows=0;observation_count=0;label_count=0;short=[];status=Counter();mission_stats=[]
for item in manifest["source_archives"]:
 path=Path(item["path"]);assert artifact_hash(path)==item["sha256"]
 saved=read_run(path);m=saved["metadata"];e=saved["environment"];s=saved["summary"]
 assert audit_saved_run(saved)["consistent"]
 status[s["status"]]+=1
 if item["rows"]==0:short.append({"run_id":m["run_id"],"seed":m["seeds"]["environment"],"split":item["split"],"reason":s["termination_reason"]})
 physical={float(r["time_s"]):r for r in saved["telemetry"] if r["action"] in {"initialize","move_scan","scan","planning_hover"} and r["action_success"]=="True"}
 times=np.array(sorted(physical));truth=np.array([float(physical[t]["environment_risk_at_uav"]) for t in times])
 physical_rows+=len(saved["telemetry"])
 g=by_run.get(m["run_id"])
 if g is not None:
  for row in g.itertuples():
   left=np.searchsorted(times,row.time_s,side="right");right=np.searchsorted(times,row.label_window_end_s,side="right")
   assert right>left and row.label_window_end_s<=times[-1]+1e-9
   expected=float(truth[left:right].max());assert abs(expected-row.target_risk)<1e-12
   assert np.searchsorted(cfg["thresholds"],expected,side="right")==row.target_class
   label_count+=1
 if item["split"]=="development":continue
 assert m["risk_observation_contract"]==cfg["observation"]
 key=(m["scenario_id"],m["seeds"]["environment"])
 pairs.setdefault(key,{})[m["method"]]=saved
 observed=[json.loads(line) for line in (path/"observations.jsonl").read_text(encoding="utf-8").splitlines()]
 observation_count+=len(observed)
 logged={o["time_s"]:o for o in observed}
 assert len(logged)==len(observed)
 for o in observed:
  r=saved["telemetry"][o["telemetry_step"]]
  assert float(r["time_s"])==o["time_s"]
  assert o["planned_route"][0]==[int(r["x"]),int(r["y"])]
  if o["packet_time_s"] is not None:
   assert o["packet_time_s"]<=o["time_s"]
   assert abs(o["features"]["observation_age_s"]-(o["time_s"]-o["packet_time_s"]))<1e-8
  for a,b in zip(o["planned_route"],o["planned_route"][1:]):
   assert max(abs(b[0]-a[0]),abs(b[1]-a[1]))==1 and e["grid"][b[1]][b[0]]==0
 if g is not None:
  for row in g.itertuples():
   original=logged[row.time_s]
   for feature in FEATURES_V2:assert abs(float(getattr(row,feature))-original["features"][feature])<1e-10
 reserve=m["config"]["battery"]["capacity_wh"]*m["config"]["battery"]["reserve_ratio"]
 mission_stats.append({"split":item["split"],"family":item["family"],"method":m["method"],"status":s["status"],
  "returned_with_reserve":s["returned_to_base"] and s["battery_wh"]>=reserve-1e-7,
  "weighted_coverage":s["weighted_coverage"],"energy_wh":s["energy_used_wh"],"distance_m":s["distance_m"]})
assert len(pairs)==210
for pair in pairs.values():
 assert set(pair)=={"row_order","row_rule"}
 a,b=pair.values()
 assert {k:v for k,v in a["environment"].items() if k!="run_id"}=={k:v for k,v in b["environment"].items() if k!="run_id"}
 assert a["metadata"]["pair_key"]==b["metadata"]["pair_key"]
 assert a["summary"]["planner_info"]["waypoints"]==b["summary"]["planner_info"]["waypoints"]
# Verify selected serialized inference against frozen prediction labels; never reselect by test.
pred=pd.read_csv(study/"models/shadow_predictions.csv",float_precision="round_trip")
test=frame[frame.split=="test"].reset_index(drop=True)
assert len(test)==len(pred)
assert test.run_id.tolist()==pred.run_id.tolist()
model_file=study/"models"/(report["selected_model"]+".joblib")
before_hash=hashlib.sha256(model_file.read_bytes()).hexdigest()
model=RiskModel(model_file)
indices=np.linspace(0,len(test)-1,min(500,len(test)),dtype=int)
actual=model.predict_proba(test.iloc[indices]).argmax(axis=1)
assert np.array_equal(actual,pred.iloc[indices][report["selected_model"]].to_numpy())
assert hashlib.sha256(model_file.read_bytes()).hexdigest()==before_hash
# Paired seed bootstrap of predictive differences, using fixed hard predictions.
y=pred.target_class.to_numpy();selected=pred[report["selected_model"]].to_numpy();rule=pred.observed_route_rule.to_numpy()
groups=pred.mission_group.to_numpy();unique=np.unique(groups);lookup={g:np.flatnonzero(groups==g) for g in unique}
rng=np.random.default_rng(cfg["split_seed"]);deltas=[]
for _ in range(cfg["bootstrap_repetitions"]):
 index=np.concatenate([lookup[g] for g in rng.choice(unique,len(unique),replace=True)])
 deltas.append(f1_score(y[index],selected[index],labels=range(4),average="macro",zero_division=0)-f1_score(y[index],rule[index],labels=range(4),average="macro",zero_division=0))
predictive={"metric":"macroF1 selected minus observed-route rule","independent_seed_groups":len(unique),
 "mean_observed_delta":float(report["test_models_and_rules"][report["selected_model"]]["macro_f1"]-report["test_models_and_rules"]["observed_route_rule"]["macro_f1"]),
 "paired_group_bootstrap_95":np.quantile(deltas,[.025,.975]).tolist(),"model_reselected":False}
(study/"predictive_delta_ci.json").write_text(json.dumps(predictive,indent=2),encoding="utf-8")
policy=[]
for method,g in test.groupby("method"):
 index=g.index.to_numpy();truth=g.target_class.to_numpy();estimate=pred.iloc[index][report["selected_model"]].to_numpy()
 policy.append({"method":method,"rows":len(g),"missions":g.run_id.nunique(),"critical_rows":int((truth==3).sum()),
  "critical_missions":g.loc[g.target_class==3,"run_id"].nunique(),
  "critical_seed_groups":g.loc[g.target_class==3,"mission_group"].nunique(),
  "critical_recall":None if not (truth==3).any() else float((estimate[truth==3]==3).mean())})
proof={"new_missions":len(mission_stats),"same_world_pairs":len(pairs),"source_missions_including_development":len(manifest["source_archives"]),
 "contributing_missions":sum(a["rows"]>0 for a in manifest["source_archives"]),"zero_window_sources":short,
 "physical_telemetry_rows_audited":physical_rows,"observation_records_audited":observation_count,
 "future_labels_recomputed":label_count,"dataset_rows":len(frame),"statuses_including_development":dict(status),
 "source_zip_dataset_and_source_archives_verified":True,"model_reload_predictions_match":True,
 "test_by_policy_support":policy,"predictive_difference":predictive,
 "mission_benefit_demonstrated":False,"m4_enabled":False}
(study/"audit.json").write_text(json.dumps(proof,indent=2,allow_nan=False),encoding="utf-8")
with (study/"baseline_mission_outcomes.csv").open("w",newline="",encoding="utf-8") as f:
 writer=csv.DictWriter(f,fieldnames=list(mission_stats[0]));writer.writeheader();writer.writerows(mission_stats)
print(json.dumps({k:v for k,v in proof.items() if k!="zero_window_sources"}))
print(json.dumps({"zero_window_missions":len(short)}))
