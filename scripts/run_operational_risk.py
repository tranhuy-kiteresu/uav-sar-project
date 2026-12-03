"""Create a versioned, mission-split current operational risk study."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from uuid import uuid4
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from uav_sar.risk.operational import generate_missions, train_models
from uav_sar.experiments.run_store import source_version, save_source_snapshot


def main() -> int:
    """Register inputs before generation and preserve artifacts in a unique folder."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "configs/risk_operational.yaml")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    folder = args.output or ROOT / cfg["output_dir"] / (stamp + "_" + uuid4().hex[:8])
    folder.mkdir(parents=True, exist_ok=False)
    source = source_version(ROOT)
    snapshot = save_source_snapshot(ROOT, folder / "source_snapshot.zip")
    manifest = {"registered_at_utc": datetime.now(timezone.utc).isoformat(), "config": cfg,
                "source_version": source, "source_snapshot": snapshot,
                "split_policy": "whole synthetic missions; locked test first evaluated after model selection",
                "target_provenance": "current observable engineering rules, not incident outcomes"}
    (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    frame = generate_missions(cfg)
    dataset = folder / "dataset.csv"
    frame.to_csv(dataset, index=False)
    report = train_models(frame, cfg, folder / "models")
    report["dataset_sha256"] = hashlib.sha256(dataset.read_bytes()).hexdigest()
    report["source_unchanged"] = source_version(ROOT) == source
    (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps({"folder": str(folder), "selected": report["selected_model"],
                      "test": {k: {m: v[m] for m in ("macro_f1", "critical_recall", "critical_misses")} for k, v in report["test_models"].items()},
                      "rule_f1": report["test_rule"]["macro_f1"]}, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
