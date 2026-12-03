"""Đọc cấu hình YAML. Mọi tham số lấy từ configs/, không hard-code."""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = ROOT / "configs"


def load_yaml(path):
    """Đọc 1 file YAML (đường dẫn tuyệt đối hoặc tương đối với configs/)."""
    p = Path(path)
    if not p.is_absolute():
        p = CONFIG_DIR / p
    with open(p, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_config(*names):
    """Gộp nhiều file cấu hình: load_config('default.yaml', 'uav_params.yaml')."""
    cfg = {}
    for n in names or ("default.yaml", "uav_params.yaml"):
        cfg.update(load_yaml(n))
    return cfg
