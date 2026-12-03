"""Check saved mission quantities without importing or running the simulator."""
from __future__ import annotations
import math
from typing import Any


def audit_saved_run(saved: dict[str, Any], tolerance: float = 1e-7) -> dict:
    """Reconcile final quantities and phase increments, including the complete return."""
    rows=saved["telemetry"];meta=saved["metadata"];summary=saved.get("summary")
    issues=[];phases={}
    keys=("time_s","distance_m","energy_used_wh","battery_wh","coverage","weighted_coverage")
    if not rows:
        return {"run_id":meta["run_id"],"consistent":False,"issues":["No telemetry"],"phases":{},"partial":True}
    previous=None
    capacity=meta.get("config",{}).get("battery",{}).get("capacity_wh")
    cell_size=saved["environment"].get("cell_size_m")
    for row in rows:
        values={key:float(row[key]) for key in keys}
        if not all(math.isfinite(value) for value in values.values()):
            raise ValueError("Nonfinite recorded mission quantity")
        if min(values.values()) < -tolerance:issues.append("Negative quantity at step "+row["step"])
        if not math.isclose(values["time_s"],float(row["environment_time_s"]),abs_tol=tolerance,rel_tol=0):
            issues.append("Clock mismatch at step "+row["step"])
        if capacity is not None and not math.isclose(values["battery_wh"]+values["energy_used_wh"],capacity,abs_tol=tolerance,rel_tol=0):
            issues.append("Battery accounting mismatch at step "+row["step"])
        if previous is not None:
            phase=phases.setdefault(row["phase"],{"distance_m":0.,"energy_wh":0.,"time_s":0.,"move_actions":0})
            for field,total in (("distance_m","distance_m"),("energy_used_wh","energy_wh"),("time_s","time_s")):
                delta=values[field]-float(previous[field]);phase[total]+=delta
                if delta < -tolerance:issues.append(field+" decreased at step "+row["step"])
            moved=row["action"]=="move_scan" and str(row["action_success"]).lower() in {"true","1"}
            if moved:
                phase["move_actions"]+=1
                if cell_size is not None:
                    distance=math.hypot(int(row["x"])-int(previous["x"]),int(row["y"])-int(previous["y"]))*cell_size
                    if not math.isclose(values["distance_m"]-float(previous["distance_m"]),distance,abs_tol=tolerance,rel_tol=0):
                        issues.append("Movement distance mismatch at step "+row["step"])
        previous=row
    final=rows[-1];partial=summary is None or bool(summary.get("partial",True))
    if summary is not None and not partial:
        for key in keys:
            if not math.isclose(float(summary[key]),float(final[key]),abs_tol=tolerance,rel_tol=0):issues.append("Summary mismatch: "+key)
        position=[int(final["x"]),int(final["y"])]
        if summary["final_position"]!=position:issues.append("Summary position mismatch")
        if meta["status"]!=summary["status"]:issues.append("Status mismatch")
        if meta["termination_reason"]!=summary["termination_reason"]:issues.append("Termination reason mismatch")
        at_base=position==saved["environment"]["base_station"]
        if summary["returned_to_base"] and not at_base:issues.append("Return claimed away from base")
        if summary["status"]=="completed" and not (at_base and summary["returned_to_base"] and summary["coverage_complete"]):
            issues.append("Completion claimed without coverage and return")
        if summary["status"]=="returned_early" and not (at_base and summary["returned_to_base"] and not summary["coverage_complete"]):
            issues.append("Invalid early-return status")
    return {"run_id":meta["run_id"],"method":meta.get("method"),"status":meta["status"],
            "termination_reason":meta.get("termination_reason"),"consistent":not issues,
            "issues":issues,"partial":partial,"telemetry_rows":len(rows),"phases":phases,
            "final":{key:float(final[key]) for key in keys},
            "note":"Consistency is not mission success; partial/running/error data are not completed missions."}
