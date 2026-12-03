"""Four-class evaluation with explicit absent support and mission-group uncertainty."""
from __future__ import annotations
import numpy as np
from sklearn.metrics import confusion_matrix, f1_score, precision_recall_fscore_support
from uav_sar.risk.features import LEVELS


def evaluate_predictions(y, probabilities) -> dict:
    """Report Critical misses, false alarms and multiclass probability error."""
    y=np.asarray(y,dtype=int);p=np.asarray(probabilities,dtype=float)
    if (len(y)==0 or p.shape!=(len(y),4) or not np.isfinite(p).all() or
            (p<0).any() or not np.allclose(p.sum(axis=1),1) or ((y<0)|(y>3)).any()):
        raise ValueError("Invalid labels or four-class probabilities")
    predicted=p.argmax(axis=1)
    precision,recall,f1,support=precision_recall_fscore_support(y,predicted,labels=range(4),zero_division=0)
    low=y<2;critical=y==3
    confidence=p.max(axis=1);correct=predicted==y;reliability=[]
    for left,right in zip(np.linspace(0,1,11)[:-1],np.linspace(0,1,11)[1:]):
        mask=(confidence>=left)&((confidence<right) if right<1 else (confidence<=right))
        reliability.append({"lower":float(left),"upper":float(right),"n":int(mask.sum()),
            "mean_confidence":float(confidence[mask].mean()) if mask.any() else None,
            "accuracy":float(correct[mask].mean()) if mask.any() else None})
    ece=sum(item["n"]/len(y)*abs(item["accuracy"]-item["mean_confidence"]) for item in reliability if item["n"])
    return {"reliability_bins":reliability,"expected_calibration_error":ece,"n":len(y),"accuracy":float((predicted==y).mean()),
        "macro_f1":float(f1_score(y,predicted,labels=range(4),average="macro",zero_division=0)),
        "classes":{name:{"support":int(support[i]),"precision":float(precision[i]),
                           "recall":None if not support[i] else float(recall[i]),"f1":float(f1[i])} for i,name in enumerate(LEVELS)},
        "critical_recall":None if not critical.any() else float((predicted[critical]==3).mean()),
        "critical_misses":int(((predicted!=3)&critical).sum()),
        "high_critical_false_alarm_rate":None if not low.any() else float((predicted[low]>=2).mean()),
        "brier_multiclass":float(np.mean(np.sum((p-np.eye(4)[y])**2,axis=1))),
        "confusion_matrix":confusion_matrix(y,predicted,labels=range(4)).tolist()}


def group_bootstrap(y,probabilities,groups,repetitions: int,seed: int) -> dict:
    """Resample independent seed groups, preserving within-mission temporal dependence."""
    y=np.asarray(y);p=np.asarray(probabilities);groups=np.asarray(groups)
    unique=np.unique(groups);rng=np.random.default_rng(seed)
    indices={g:np.flatnonzero(groups==g) for g in unique};values=[];critical=[]
    for _ in range(repetitions):
        index=np.concatenate([indices[g] for g in rng.choice(unique,len(unique),replace=True)])
        predicted=p[index].argmax(axis=1);truth=y[index]
        values.append(f1_score(truth,predicted,labels=range(4),average="macro",zero_division=0))
        if (truth==3).any():critical.append(float((predicted[truth==3]==3).mean()))
    return {"independent_groups":len(unique),"repetitions":repetitions,
        "macro_f1_percentile_95":np.quantile(values,[.025,.975]).tolist() if values else None,
        "critical_recall_percentile_95":np.quantile(critical,[.025,.975]).tolist() if critical else None,
        "bootstrap_samples_with_critical":len(critical)}
