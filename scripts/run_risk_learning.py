"""Create grouped dataset, fit baselines and replay shadow predictions offline."""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from uav_sar.utils.config import load_yaml
from uav_sar.risk.dataset_generator import build_dataset,artifact_hash
from uav_sar.risk.train import train_and_evaluate
from uav_sar.experiments.run_store import source_version,save_source_snapshot


def main() -> int:
    """Persist a unique reproducible study without modifying any source mission archive."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",default="configs/risk_learning.yaml")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args();cfg=load_yaml(Path(args.config).resolve())
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    output=args.output or ROOT/cfg["output_dir"]/("shadow_"+stamp+"_"+uuid4().hex[:8])
    if not output.is_absolute():output=ROOT/output
    output.mkdir(parents=True,exist_ok=False)
    source=source_version(ROOT);snapshot=save_source_snapshot(ROOT,output/"source_snapshot.zip")
    (output/"registration.json").write_text(json.dumps({"config":cfg,"source":source,"snapshot":snapshot},indent=2),encoding="utf-8")
    print(json.dumps({"registered":str(output)},ensure_ascii=True),flush=True)
    try:
        roots=[ROOT/name for name in cfg["archive_roots"]]
        frame,manifest=build_dataset(roots,cfg,output/"dataset")
        report,predictions=train_and_evaluate(frame,cfg,output/"models")
        report["archives_unchanged"]=all(artifact_hash(Path(item["path"]))==item["sha256"] for item in manifest["source_archives"])
        report["source_unchanged"]=source_version(ROOT)==source
        report["dataset_sha256"]=manifest["dataset_sha256"]
        (output/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
        card=f"# Risk model: shadow only\n\nSelected: {report['selected_model']}. Train/validation/test grouped by environment seed.\nFuture executed-trajectory exposure, not candidate route risk or accident probability.\nTest metrics and missing class support: ../report.json. Model probabilities uncalibrated.\nNo M4 control, internal faults, autopilot SITL or hardware validation.\n"
        (output/"models"/"model_card.md").write_text(card,encoding="utf-8")
        print(json.dumps({"output":str(output),"rows":len(frame),"missions":manifest["mission_count"],"selected":report["selected_model"],"test":report["test"],"archives_unchanged":report["archives_unchanged"]},ensure_ascii=True),flush=True)
        return int(not report["archives_unchanged"] or not report["source_unchanged"])
    except Exception as exc:
        (output/"error.json").write_text(json.dumps({"error":f"{type(exc).__name__}: {exc}"}),encoding="utf-8")
        raise


if __name__=="__main__":raise SystemExit(main())
