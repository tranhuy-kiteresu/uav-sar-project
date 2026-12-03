"""Fit only train missions; select by validation macro F1 before reading test labels."""
from __future__ import annotations
import time
from pathlib import Path
import joblib
import numpy as np
import sklearn
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from uav_sar.risk.features import FEATURES,feature_matrix,risk_class
from uav_sar.risk.risk_model import RiskModel
from uav_sar.risk.evaluate import evaluate_predictions,group_bootstrap


def train_and_evaluate(frame,cfg: dict,output: Path) -> tuple[dict,object]:
    """Freeze model selection on validation and keep an explicit M4 promotion block."""
    output.mkdir(parents=True,exist_ok=False)
    parts={s:frame[frame.split==s].copy() for s in ("train","validation","test")}
    if any(part.empty for part in parts.values()):raise ValueError("Empty learning split")
    groups={s:set(part.mission_group) for s,part in parts.items()}
    if any(groups[a]&groups[b] for a,b in (("train","validation"),("train","test"),("validation","test"))):
        raise ValueError("Mission groups leak across learning splits")
    params=cfg["models"];validation={};candidates={}
    for name,kind in (("decision_tree",DecisionTreeClassifier),("random_forest",RandomForestClassifier)):
        estimator=kind(random_state=params["random_state"],**params[name])
        estimator.fit(feature_matrix(parts["train"]),parts["train"].target_class.to_numpy())
        path=output/(name+".joblib")
        joblib.dump({"features":FEATURES,"estimator":estimator,"protocol":cfg["protocol"],
                     "thresholds":cfg["thresholds"],"horizon_s":cfg["horizon_s"]},path)
        model=RiskModel(path)
        validation[name]=evaluate_predictions(parts["validation"].target_class,model.predict_proba(parts["validation"]))
        candidates[name]=model
    selected=max(validation,key=lambda name:validation[name]["macro_f1"])
    model=candidates[selected];test=parts["test"]
    latencies=[];single_packet=[]
    for _ in range(5):
        start=time.perf_counter();p=model.predict_proba(test)
        latencies.append((time.perf_counter()-start)*1000/len(test))
    for i in range(min(100,len(test))):
        start=time.perf_counter();model.predict_proba(test.iloc[[i]])
        single_packet.append((time.perf_counter()-start)*1000)
    metrics=evaluate_predictions(test.target_class,p)
    persistent=np.eye(4)[risk_class(test.local_risk.to_numpy(),cfg["thresholds"])]
    metrics["group_bootstrap"]=group_bootstrap(test.target_class,p,test.mission_group,
                                               cfg["bootstrap_repetitions"],cfg["split_seed"])
    scenario_metrics={str(s):evaluate_predictions(test.target_class.to_numpy()[test.scenario_id.to_numpy()==s],p[test.scenario_id.to_numpy()==s]) for s in sorted(test.scenario_id.unique())}
    prediction=test[["run_id","mission_group","scenario_id","method","step","time_s","target_risk","target_class"]].copy()
    prediction["predicted_class"]=p.argmax(axis=1)
    for i,name in enumerate(("Low","Medium","High","Critical")):prediction["probability_"+name]=p[:,i]
    prediction.to_csv(output/"shadow_predictions.csv",index=False)
    gate=cfg["promotion"];reasons=["No independent scenario-family holdout or prospective closed-loop AI trial",
                                  "Offline shadow replay only; no M4 command authorization"]
    if metrics["critical_recall"] is None or metrics["critical_recall"]<gate["critical_recall_min"]:reasons.append("Critical recall gate not met or unsupported")
    false_alarm=metrics["high_critical_false_alarm_rate"]
    if false_alarm is None or false_alarm>gate["high_critical_false_alarm_max"]:reasons.append("False-alarm gate not met or unsupported")
    report={"protocol":cfg["protocol"],"selected_model":selected,"selection_metric":"validation macro F1 (four fixed classes)",
        "features":list(FEATURES),"sklearn_version":sklearn.__version__,"validation":validation,
        "test":metrics,"test_persistence":evaluate_predictions(test.target_class,persistent),
        "test_by_scenario":scenario_metrics,"latency_measurement":"five full-test batches; amortized per row, not online single-packet latency",
        "p95_batch_amortized_latency_ms":float(np.quantile(latencies,.95)),
        "p95_single_packet_latency_ms":float(np.quantile(single_packet,.95)),
        "class_probabilities_calibrated":False,"m4_enabled":False,"promotion_blockers":reasons,
        "scope":"exploratory policy-conditional future sampled exposure; no physical UAV validation"}
    return report,prediction
