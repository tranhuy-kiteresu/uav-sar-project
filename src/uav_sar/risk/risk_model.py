"""Inference-only model bundle; never changes a mission or issues a command."""
from __future__ import annotations
import joblib
import numpy as np
from uav_sar.risk.features import FEATURES,feature_matrix
from uav_sar.risk.observations import FEATURES_V2,predict_shared


class RiskModel:
    """Load the exact registered feature schema and expand missing training classes."""

    def __init__(self,path):
        self.bundle=joblib.load(path)
        if tuple(self.bundle["features"]) not in (FEATURES,FEATURES_V2):raise ValueError("Unsupported feature schema")
        self.estimator=self.bundle["estimator"]

    def predict_proba(self,frame) -> np.ndarray:
        """Return Low/Medium/High/Critical probabilities in fixed order."""
        if tuple(self.bundle["features"])==FEATURES_V2:
            return predict_shared(self.estimator,frame,self.bundle["max_age_s"])
        raw=self.estimator.predict_proba(feature_matrix(frame,self.bundle["features"]))
        result=np.zeros((len(frame),4))
        result[:,np.asarray(self.estimator.classes_,dtype=int)]=raw
        return result
