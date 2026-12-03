"""Apply the frozen shadow model to new GA seed groups; never fit on transfer data."""
from pathlib import Path
import sys,json,hashlib
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"src"))
from uav_sar.experiments.run_store import read_run,source_version
from uav_sar.risk.dataset_generator import mission_rows,artifact_hash
from uav_sar.risk.features import risk_class
from uav_sar.risk.risk_model import RiskModel
from uav_sar.risk.evaluate import evaluate_predictions,group_bootstrap
BASE=Path(__file__).resolve().parent
COHORT=ROOT/"data/scenarios_output/research_evaluation_20261030T101549_302773Z_3d67997f"
cohort_report=json.loads((COHORT/"report.json").read_text(encoding="utf-8"))
assert cohort_report["attempted_runs"]==cohort_report["expected_runs"]==120
assert cohort_report["python_errors"]==0 and cohort_report["source_unchanged"]
config=json.loads((BASE/"registration.json").read_text(encoding="utf-8"))["config"]
manifest=json.loads((BASE/"dataset/manifest.json").read_text(encoding="utf-8"))
report=json.loads((BASE/"report.json").read_text(encoding="utf-8"))
model_path=BASE/"models"/(report["selected_model"]+".joblib")
model_hash=hashlib.sha256(model_path.read_bytes()).hexdigest()
model=RiskModel(model_path)
source=source_version(ROOT);records=json.loads((COHORT/"progress.json").read_text(encoding="utf-8"))
old_groups={group for groups in manifest["groups"].values() for group in groups}
rows=[];archives=[]
for record in records:
    path=Path(record["path"]);saved=read_run(path)
    assert f"environment_seed:{saved['metadata']['seeds']['environment']}" not in old_groups
    rows.extend(mission_rows(saved,config))
    archives.append({"path":str(path),"sha256":artifact_hash(path)})
frame=pd.DataFrame(rows);p=model.predict_proba(frame);frame["predicted_class"]=p.argmax(axis=1)
for i,name in enumerate(("Low","Medium","High","Critical")):frame["probability_"+name]=p[:,i]
metrics=evaluate_predictions(frame.target_class,p)
metrics["group_bootstrap"]=group_bootstrap(frame.target_class,p,frame.mission_group,config["bootstrap_repetitions"],config["split_seed"])
by_policy_scenario={}
for (method,scenario),indices in frame.groupby(["method","scenario_id"]).groups.items():
    index=np.asarray(list(indices))
    by_policy_scenario[method+"/"+scenario]=evaluate_predictions(frame.target_class.to_numpy()[index],p[index])
output=BASE/"ga_transfer_validation";output.mkdir(exist_ok=False)
frame.to_csv(output/"shadow_predictions.csv",index=False)
result={"protocol":config["protocol"],"frozen_model_sha256":model_hash,"source":source,
    "missions":len(records),"independent_seed_groups":frame.mission_group.nunique(),"rows":len(frame),
    "test":metrics,"by_policy_scenario":by_policy_scenario,
    "persistence":evaluate_predictions(frame.target_class,np.eye(4)[risk_class(frame.local_risk.to_numpy(),config["thresholds"])]),
    "archives":archives,"archives_unchanged":all(artifact_hash(Path(a["path"]))==a["sha256"] for a in archives),
    "model_unchanged":hashlib.sha256(model_path.read_bytes()).hexdigest()==model_hash,
    "source_unchanged":source_version(ROOT)==source,"m4_enabled":False,
    "scope":"new seeds and GA policies, same two scenario families; offline shadow only; no tuning"}
(output/"report.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
print(json.dumps({"missions":len(records),"seed_groups":result["independent_seed_groups"],"rows":len(frame),
                  "F1":metrics["macro_f1"],"critical_recall":metrics["critical_recall"],
                  "by_policy_scenario":{key:{"F1":value["macro_f1"],"Critical_support":value["classes"]["Critical"]["support"],"critical_recall":value["critical_recall"]} for key,value in by_policy_scenario.items()},"archives_unchanged":result["archives_unchanged"]}))
