"""Load the mission examples, a corpus scene and the evaluated advice model."""
import json
from pathlib import Path

import joblib
import numpy as np

from ..utils.config import load_config, load_yaml


def load_scene(corpus, map_id):
    root = Path(corpus).resolve()
    index = json.loads((root/"manifest.json").read_text(encoding="utf8"))["maps"]
    item = next((item for item in index if item["map_id"]==map_id),None)
    if item is None:
        raise ValueError("Không tìm thấy mã bản đồ trong danh mục.")
    folder = (root/item["path"]).resolve()
    if not folder.is_relative_to(root):
        raise ValueError("Đường dẫn bản đồ không hợp lệ.")
    scenario = json.loads((folder/"scenario.json").read_text(encoding="utf8"))
    labels = json.loads((folder/"labels.json").read_text(encoding="utf8"))
    with np.load(folder/"layers.npz",allow_pickle=False) as data:
        layers = dict(data)
    return scenario,layers,labels


def mission_defaults(root):
    return (load_config("uav_params.yaml","assignment.yaml"),
            load_yaml("sar_failure_catalog.yaml"),
            load_yaml("sar_mission.yaml"),
            load_yaml(Path(root)/"data/maps/sar_battery_sample.yaml"))


def load_advice_model(root):
    reports = sorted((Path(root)/"data/risk_dataset/processed/operational_v1").glob("*/report.json"),reverse=True)
    if not reports:
        return None
    report = json.loads(reports[0].read_text(encoding="utf8"))
    return joblib.load(reports[0].parent/"models"/(report["selected_model"]+".joblib"))
