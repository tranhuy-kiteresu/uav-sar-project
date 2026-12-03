"""Read saved experiment results without running the simulator."""
from __future__ import annotations

import argparse
import json
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from uav_sar.experiments.run_store import read_run
from uav_sar.experiments.metrics import audit_saved_run


def main() -> int:
    """Print the recorded summary and artifact counts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--export-dir",type=Path,help="New directory for offline trajectory, battery and audit")
    args = parser.parse_args()
    saved = read_run(args.run_dir)
    audit=audit_saved_run(saved) if args.export_dir is not None else None
    if args.export_dir is not None:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from uav_sar.visualization.replay import plot_replay,plot_battery
        artifacts=[args.run_dir/name for name in ("metadata.json","environment.json","telemetry.csv","summary.json") if (args.run_dir/name).exists()]
        before={path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in artifacts}
        args.export_dir.mkdir(parents=True,exist_ok=False)
        for name,figure in (("trajectory.png",plot_replay(saved,len(saved["telemetry"])-1)),("battery.png",plot_battery(saved))):
            try:figure.savefig(args.export_dir/name)
            finally:plt.close(figure)
        audit["source_artifact_hashes"]=before
        audit["source_artifacts_unchanged"]=all(hashlib.sha256(path.read_bytes()).hexdigest()==before[path.name] for path in artifacts)
        (args.export_dir/"audit.json").write_text(json.dumps(audit,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps({
        "run_id": saved["metadata"]["run_id"],
        "status": saved["metadata"]["status"],
        "telemetry_rows": len(saved["telemetry"]),
        "map_shape": [len(saved["environment"]["grid"]),
                      len(saved["environment"]["grid"][0])],
        "summary": saved["summary"],
        "offline_audit":audit,
    }, ensure_ascii=True, indent=2))
    return int(audit is not None and not (audit["consistent"] and audit["source_artifacts_unchanged"]))


if __name__ == "__main__":
    raise SystemExit(main())
