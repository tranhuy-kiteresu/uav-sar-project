"""Run a corpus SAR mission from YAML and save its report and event log."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))

import yaml
from uav_sar.experiments.mission_io import load_scene, load_advice_model, mission_defaults
from uav_sar.experiments.mission_runtime import run_mission
from uav_sar.utils.config import load_yaml


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default_mission = ROOT/"configs/sar_mission.yaml"
    parser.add_argument("--mission",type=Path,default=default_mission)
    parser.add_argument("--map-id",help="Target SAR map; overrides a legacy YAML map_id")
    parser.add_argument("--battery",type=Path,default=ROOT/"data/maps/sar_battery_sample.yaml")
    parser.add_argument("--corpus",type=Path,default=ROOT/load_yaml("experiments.yaml")["experiments"]["map_corpus"])
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    cfg,catalog,_,_ = mission_defaults(ROOT)
    try:
        mission = yaml.safe_load(args.mission.read_bytes())
        battery = yaml.safe_load(args.battery.read_bytes())
        if not isinstance(mission,dict):
            raise ValueError("Cấu hình nhiệm vụ phải là một đối tượng YAML.")
        map_id = args.map_id or mission.get("map_id")
        if map_id is None and args.mission.resolve()==default_mission:
            map_id = "SAR-0003"
        if not isinstance(map_id,str) or not map_id.strip():
            raise ValueError("Chỉ định bản đồ bằng --map-id, ví dụ --map-id SAR-0378.")
        scenario,layers,labels = load_scene(args.corpus,map_id)
        result = run_mission(mission,battery,scenario,layers,labels,cfg,catalog,load_advice_model(ROOT))
    except (ValueError,TypeError,KeyError,OSError,yaml.YAMLError) as exc:
        parser.error(str(exc))
    args.output.mkdir(parents=True,exist_ok=False)
    (args.output/"mission_report.json").write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf8")
    (args.output/"events.jsonl").write_text("".join(json.dumps(event,ensure_ascii=False,allow_nan=False)+"\n" for event in result["events"]),
                                           encoding="utf8")
    print(json.dumps({"mission":result["mission_id"],"status":result["status"],"events":len(result["events"]),
                      "output":str(args.output)},ensure_ascii=True))


if __name__=="__main__":
    main()
