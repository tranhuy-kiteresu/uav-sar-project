"""Check the provenance and readiness of the synthetic operational-risk dataset."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))

import pandas as pd
from uav_sar.risk.operational import FEATURES, LEVELS, envelope
from uav_sar.utils.config import load_yaml


def audit(path):
    raw = path.read_bytes()
    frame = pd.read_csv(path)
    required = [*FEATURES,"mission_id","split","family","step","time_s","target_class","generator_version"]
    absent = sorted(set(required)-set(frame))
    if absent or frame.empty:
        raise ValueError(f"Dataset empty or required columns absent: {absent}")
    cfg = load_yaml("risk_operational.yaml")
    missing = int(frame[required].isna().sum().sum())
    wrong_label, invalid = 0, 0
    for row in frame[required].to_dict("records"):
        try:
            severity,_ = envelope(row,cfg)
        except (TypeError,ValueError):
            invalid += 1
        else:
            wrong_label += int(row["target_class"]!=severity)
    one_split = frame.groupby("mission_id")["split"].nunique()
    split_counts = {}
    for split,part in frame.groupby("split"):
        split_counts[split] = dict(rows=len(part),missions=int(part["mission_id"].nunique()),
                                  families=int(part["family"].nunique()),
                                  labels={name:int((part["target_class"]==i).sum())
                                          for i,name in enumerate(LEVELS)})
    duplicate_keys = int(frame.duplicated(["mission_id","step"]).sum())
    coverage = set(split_counts)=={"train","validation","test"} and all(
        all(stats["labels"].values()) and stats["families"]==len(cfg["generation_ranges"])
        for stats in split_counts.values())
    normal = int((frame["target_class"]==0).sum())
    abnormal = int(frame["target_class"].isin((1,2,3)).sum())
    rare = min(int((frame["target_class"]==i).sum()) for i in range(len(LEVELS)))
    frequent = max(int((frame["target_class"]==i).sum()) for i in range(len(LEVELS)))
    report_path = path.with_name("report.json")
    expected = json.loads(report_path.read_text(encoding="utf8")).get("dataset_sha256") if report_path.is_file() else None
    actual = hashlib.sha256(raw).hexdigest()
    return dict(dataset=path.name,sha256=actual,rows=len(frame),missions=int(frame["mission_id"].nunique()),
                splits=split_counts,normal=normal,abnormal=abnormal,
                max_min_class_ratio=frequent/max(1,rare),
                duplicate_observations=int(frame.duplicated(list(FEATURES)).sum()),
                checklist=[
                    dict(item="required_values",status="pass" if missing==0 else "fail",issues=missing),
                    dict(item="observable_ranges",status="pass" if invalid==0 else "fail",issues=invalid),
                    dict(item="duplicate_mission_step",status="pass" if duplicate_keys==0 else "fail",issues=duplicate_keys),
                    dict(item="mission_isolation",status="pass" if (one_split==1).all() else "fail"),
                    dict(item="label_rule_agreement",status="pass" if wrong_label==0 else "fail",issues=wrong_label),
                    dict(item="class_and_scenario_coverage",status="pass" if coverage else "fail"),
                    dict(item="class_balance",status="review" if frequent>3*rare else "pass",
                         note="Review per-class metrics and weighting on train only if counts differ."),
                    dict(item="registered_file_hash",status="review" if expected is None else "pass" if actual==expected else "fail"),
                    dict(item="independent_real_world_labels",status="review",
                         note="Labels originate from assumed rules. GPS/link/collision runtime incidents are separate simulation cases.")],
                provenance="synthetic operational telemetry; rule-defined severity; no deployment validation")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    report=audit(args.dataset)
    with args.output.open("x",encoding="utf8") as output:
        json.dump(report,output,indent=2,ensure_ascii=False,allow_nan=False)
    counts=Counter(row["status"] for row in report["checklist"])
    print(json.dumps({"rows":report["rows"],"checks":counts},ensure_ascii=True))
    return int(bool(counts["fail"]))


if __name__=="__main__":
    raise SystemExit(main())
