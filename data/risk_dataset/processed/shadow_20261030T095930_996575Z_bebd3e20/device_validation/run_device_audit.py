"""Reproduce fixed-model device sensitivity; no fitting or controller calls."""
import sys,json,hashlib
from copy import deepcopy
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[5]
sys.path.insert(0,str(ROOT/"src"))
from uav_sar.experiments.run_store import read_run,source_version
from uav_sar.risk.dataset_generator import mission_rows,artifact_hash
from uav_sar.risk.risk_model import RiskModel
from uav_sar.risk.evaluate import evaluate_predictions
BASE=Path(__file__).resolve().parent.parent
OUT=Path(__file__).resolve().parent
cfg=json.loads((BASE/"registration.json").read_text(encoding="utf-8"))["config"]
manifest=json.loads((BASE/"dataset/manifest.json").read_text(encoding="utf-8"))
report=json.loads((BASE/"report.json").read_text(encoding="utf-8"))
path=BASE/"models"/(report["selected_model"]+".joblib")
model_sha=hashlib.sha256(path.read_bytes()).hexdigest()
model=RiskModel(path);source=source_version(ROOT)
heldout=set(manifest["groups"]["test"]);missions=[]
for item in manifest["source_archives"]:
    saved=read_run(Path(item["path"]))
    if f"environment_seed:{saved['metadata']['seeds']['environment']}" in heldout:missions.append(saved)
variants={"perfect":deepcopy(cfg),"configured":deepcopy(cfg),"stress":deepcopy(cfg),"outage":deepcopy(cfg)}
for key in variants["perfect"]["observation"]:
    if key!="seed":variants["perfect"]["observation"][key]=0.
variants["stress"]["observation"].update(latency_s=3.,dropout_probability=.10,risk_noise_std=.08,battery_noise_std=.005)
variants["outage"]["observation"]["dropout_probability"]=1.
metrics={};frames={}
original=pd.read_csv(BASE/"dataset/dataset.csv")
original=original[original.split=="test"].sort_values(["run_id","step"]).reset_index(drop=True)
for name,settings in variants.items():
    frame=pd.DataFrame([row for saved in missions for row in mission_rows(saved,settings)])
    frame=frame.sort_values(["run_id","step"]).reset_index(drop=True)
    assert frame[["run_id","step","target_class"]].equals(original[["run_id","step","target_class"]])
    if name=="configured":
        from uav_sar.risk.features import FEATURES
        np.testing.assert_allclose(frame[list(FEATURES)],original[list(FEATURES)],rtol=1e-12,atol=1e-12)
    probabilities=model.predict_proba(frame)
    frame["predicted_class"]=probabilities.argmax(axis=1)
    metrics[name]={"observation_config":settings["observation"],"metrics":evaluate_predictions(frame.target_class,probabilities),
                   "missing_fraction":float(frame.observation_missing.mean()),
                   "age_p95_s":float(frame.observation_age_s.quantile(.95))}
    frames[name]=frame
chosen=next(saved for saved in missions if saved["metadata"]["method"]=="row_order" and saved["metadata"]["scenario_id"]=="S03_BOUND")
run_id=chosen["metadata"]["run_id"]
fig,axes=plt.subplots(3,1,figsize=(12,9),sharex=True)
truth=pd.DataFrame(chosen["telemetry"])
axes[0].plot(truth.time_s.astype(float),truth.environment_risk_at_uav.astype(float),color="black",label="True current local risk")
for name in ("configured","stress"):
    trace=frames[name][frames[name].run_id==run_id]
    trace.to_csv(OUT/(name+"_trace.csv"),index=False)
    axes[0].plot(trace.time_s,trace.local_risk,alpha=.65,label=name+" observed risk")
    axes[1].plot(trace.time_s,trace.observation_age_s,label=name+" packet age")
trace=frames["configured"][frames["configured"].run_id==run_id]
axes[2].step(trace.time_s,trace.target_class,where="post",label="True next-15s class",color="black")
axes[2].step(trace.time_s,trace.predicted_class,where="post",label="RF shadow class",alpha=.7)
axes[0].set_ylabel("Risk score 0-1");axes[1].set_ylabel("Observation age (s)");axes[2].set_ylabel("Class 0-3")
axes[2].set_xlabel("Mission time (s)")
for axis in axes:axis.legend();axis.grid(alpha=.2)
fig.suptitle("Python observation-device simulation; fixed held-out mission "+run_id[:16])
fig.tight_layout();fig.savefig(OUT/"device_shadow_trace.png",dpi=150);plt.close(fig)
all_unchanged=all(artifact_hash(Path(item["path"]))==item["sha256"] for item in manifest["source_archives"])
result={"fixed_model_sha256":model_sha,"model_unchanged":hashlib.sha256(path.read_bytes()).hexdigest()==model_sha,
        "source_unchanged":source_version(ROOT)==source,"archives_unchanged":all_unchanged,
        "missions":len(missions),"independent_test_seed_groups":len(heldout),"variants":metrics,
        "trace_run_id":run_id,"scope":"same holdout sensitivity, not independent test or closed-loop validation"}
(OUT/"report.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
print(json.dumps({"missions":len(missions),"unchanged":all_unchanged,"variants":{name:{"F1":v["metrics"]["macro_f1"],"critical_recall":v["metrics"]["critical_recall"],"missing_fraction":v["missing_fraction"],"age_p95_s":v["age_p95_s"]} for name,v in metrics.items()}}))
