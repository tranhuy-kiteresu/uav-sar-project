"""Reconstruct saved action-boundary frames without creating a UAV or rerunning a mission."""
from __future__ import annotations

import json
import math

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.patches import Circle

from uav_sar.environment.dynamic_events import DynamicEvents
from uav_sar.environment.grid_map import GridMap


def replay_frame(saved: dict, index: int) -> dict:
    """Rebuild coverage and version-correct risk at one recorded telemetry row."""
    rows = saved["telemetry"]
    if not isinstance(index,int) or not 0 <= index < len(rows):
        raise ValueError("Replay index is outside recorded telemetry")
    grid = np.asarray(saved["environment"]["grid"],dtype=np.int8)
    radius = saved["metadata"]["config"]["uav"]["scan_radius"]
    covered = np.zeros_like(grid,dtype=bool)
    for row in rows[:index+1]:
        if row["action"] not in {"initialize","move_scan","scan"} or str(
                row["action_success"]).lower() not in {"true","1"}:
            continue
        x,y = int(row["x"]),int(row["y"])
        for dy in range(-radius,radius+1):
            for dx in range(-radius,radius+1):
                nx,ny = x+dx,y+dy
                if (dx*dx+dy*dy <= radius*radius and 0 <= ny < grid.shape[0]
                        and 0 <= nx < grid.shape[1] and grid[ny,nx] == 0):
                    covered[ny,nx] = True
    row = rows[index]
    now = float(row["time_s"])
    events = DynamicEvents(saved["environment"].get("dynamic_events",[]))
    risk = np.zeros_like(grid,dtype=np.float32)
    base = tuple(saved["environment"]["base_station"])
    geometry = saved["metadata"].get("risk_geometry_version","legacy-obstacles-included")
    risk_grid = grid if geometry == "free-cells-disk-v2" else np.zeros_like(grid)
    events.update_risk_map(risk,GridMap(risk_grid,base),now)
    return {"grid":grid,"covered":covered,"risk":risk,"row":row,"time_s":now,
            "position":(int(row["x"]),int(row["y"])),"active_events":events.active_at(now),
            "risk_geometry_version":geometry}


def event_timeline(saved: dict) -> list[dict]:
    """Show scheduled boundaries separately from first observation after an action."""
    result = []
    for index,event in enumerate(saved["environment"].get("dynamic_events",[])):
        observed = next((float(row["time_s"]) for row in saved["telemetry"]
                         if index in json.loads(row.get("started_event_ids") or "[]")),None)
        ended = next((float(row["time_s"]) for row in saved["telemetry"]
                      if index in json.loads(row.get("ended_event_ids") or "[]")),None)
        result.append({"event_id":index,"start_s":event.get("start",0),"end_s":event.get("end"),
                       "first_observed_s":observed,"end_observed_s":ended,
                       "observation_delay_s":None if observed is None else observed-event.get("start",0)})
    return result


def plot_replay(saved: dict, index: int):
    """Plot a saved frame with risk, footprint, searched cells and flown route."""
    frame = replay_frame(saved,index)
    env,row = saved["environment"],frame["row"]
    grid,covered,risk = frame["grid"],frame["covered"],frame["risk"]
    figure,axis = plt.subplots(figsize=(10,7))
    priority = np.asarray(env.get("priority",np.full_like(grid,3)))
    axis.imshow(priority,origin="upper",vmin=1,vmax=3,
                cmap=ListedColormap(["#f0c35a","#e8dfae","#e8ecef"]),alpha=0.6)
    axis.imshow(np.ma.masked_where(~covered,covered),origin="upper",
                vmin=0,vmax=1,cmap=ListedColormap(["#9bd6b0","#9bd6b0"]),alpha=0.55)
    heat=axis.imshow(np.ma.masked_where(risk<=0,risk),origin="upper",
                     cmap="Reds",vmin=0,vmax=1,alpha=0.75)
    figure.colorbar(heat,ax=axis,label="Environment risk (0-1)")
    axis.imshow(np.ma.masked_where(grid==0,grid),origin="upper",vmin=0,vmax=1,
                cmap=ListedColormap(["#242a30","#242a30"]))
    prefix=saved["telemetry"][:index+1]
    for phase,color in (("search","#2166ac"),("return","#29834a")):
        segments=[]
        for previous,current in zip(prefix,prefix[1:]):
            if current["action"]=="move_scan" and current["phase"]==phase:
                segments.append(((int(previous["x"]),int(previous["y"])),
                                 (int(current["x"]),int(current["y"]))))
        for j,(a,b) in enumerate(segments):
            axis.plot([a[0],b[0]],[a[1],b[1]],color=color,lw=1.2,
                      label=phase+" path" if j==0 else None)
    repairs=[event for event in (saved.get("summary") or {}).get("replan_events",[])
             if event["completed_at_s"]<=frame["time_s"] and event.get("route")]
    if repairs:
        route=repairs[-1]["route"]
        axis.plot([c[0] for c in route],[c[1] for c in route],"--",color="#b06114",lw=1.2,
                  label="Last rule repair (planned)")
    bx,by=env["base_station"];x,y=frame["position"]
    axis.scatter([bx],[by],marker="s",color="black",label="Base",s=70)
    axis.scatter([x],[y],marker="o",color="#2166ac",edgecolors="white",label="UAV",s=90)
    axis.add_patch(Circle((x,y),saved["metadata"]["config"]["uav"]["scan_radius"],
                          fill=False,color="#2166ac",ls="--"))
    found=set(json.loads(row.get("found_victim_ids") or "[]"))
    for victim in env.get("victims",[]):
        if victim["id"] in found:
            axis.scatter([victim["x"]],[victim["y"]],marker="*",color="black",s=90)
    direction=float(row["wind_dir_deg"])
    wind=float(row["wind_speed_m_s"])
    if wind>0:
        origin=(grid.shape[1]-4,grid.shape[0]-4)
        axis.annotate("",xy=(origin[0]-2*math.cos(math.radians(direction)),
                              origin[1]-2*math.sin(math.radians(direction))),xytext=origin,
                      arrowprops={"arrowstyle":"->","color":"black","lw":2})
    axis.set(xlabel="x (grid cells)",ylabel="y (grid cells, increases downwards)",
             title=f"{saved['metadata'].get('method','?')} | t={frame['time_s']:.2f} s | "
                   f"wind {wind:.2f} m/s, FROM {direction:.1f} deg")
    axis.legend(loc="upper left",fontsize=8)
    figure.tight_layout()
    return figure


def plot_battery(saved: dict):
    """Plot recorded battery versus mission time; do not advance or construct a UAV."""
    rows=saved["telemetry"]
    if not rows:raise ValueError("No telemetry for battery plot")
    times=np.asarray([float(row["time_s"]) for row in rows])
    battery=np.asarray([float(row["battery_wh"]) for row in rows])
    if not np.isfinite(times).all() or not np.isfinite(battery).all():
        raise ValueError("Nonfinite battery telemetry")
    figure,axis=plt.subplots(figsize=(10,4))
    axis.plot(times,battery,label="Recorded battery",color="#2166ac")
    params=saved["metadata"].get("config",{}).get("battery",{})
    if "capacity_wh" in params and "reserve_ratio" in params:
        axis.axhline(params["capacity_wh"]*params["reserve_ratio"],color="#b06114",ls="--",label="Configured reserve")
    axis.set(xlabel="Mission time (s)",ylabel="Battery (Wh)",
             title=f"{saved['metadata'].get('method','?')} | {saved['metadata']['status']} | offline telemetry")
    axis.grid(alpha=.25);axis.legend();figure.tight_layout()
    return figure


def overlay_incompatibility(run_a: dict, run_b: dict) -> str | None:
    """Require the same saved geometry and units before putting paths on one map."""
    try:
        a,b=run_a["environment"],run_b["environment"]
        grids=[np.asarray(env["grid"]) for env in (a,b)]
        if any(grid.ndim!=2 or grid.size==0 for grid in grids):
            return "Bản đồ đã lưu không hợp lệ."
        if not np.array_equal(*grids):return "Hai run khác bản đồ; không chồng đường bay."
        if tuple(a["base_station"])!=tuple(b["base_station"]):
            return "Hai run khác trạm gốc; không chồng đường bay."
        sizes=[float(env["cell_size_m"]) for env in (a,b)]
        if any(not math.isfinite(size) or size<=0 for size in sizes) or sizes[0]!=sizes[1]:
            return "Hai run khác kích thước ô hoặc thiếu đơn vị hợp lệ."
    except (KeyError,TypeError,ValueError):
        return "Archive thiếu thông tin bản đồ/trạm/kích thước ô để chồng đường bay."
    return None


def plot_run_overlay(run_a: dict, run_b: dict):
    """Draw only successful recorded movements, with separate return styles."""
    from matplotlib.collections import LineCollection
    reason=overlay_incompatibility(run_a,run_b)
    if reason:raise ValueError(reason)
    grid=np.asarray(run_a["environment"]["grid"])
    figure,axis=plt.subplots(figsize=(9,6))
    axis.imshow(grid,origin="upper",vmin=0,vmax=1,cmap=ListedColormap(["#f4f6f7","#242a30"]))
    for label,saved,color in (("A",run_a,"#2166ac"),("B",run_b,"#d67b1a")):
        rows=saved["telemetry"];method=saved["metadata"].get("method","?")
        for phase,style in (("search","solid"),("return","dashed")):
            segments=[]
            for previous,current in zip(rows,rows[1:]):
                if (current["action"]=="move_scan" and current["phase"]==phase
                        and str(current["action_success"]).lower() in {"true","1"}):
                    segments.append([(float(previous["x"]),float(previous["y"])),
                                     (float(current["x"]),float(current["y"]))])
            if segments:
                axis.add_collection(LineCollection(segments,colors=color,linestyles=style,
                    linewidths=1.6,label=f"{label} {method}: {phase}"))
        if rows:
            axis.scatter([float(rows[-1]["x"])],[float(rows[-1]["y"])],color=color,
                         marker="o" if label=="A" else "x",s=50,label=f"{label}: last recorded")
    bx,by=run_a["environment"]["base_station"]
    axis.scatter([bx],[by],marker="s",color="black",s=65,label="Base")
    axis.set(xlabel="x (grid cells)",ylabel="y (grid cells, increases downwards)",
             title="Saved flown paths | solid: search, dashed: return")
    axis.legend(loc="upper left",bbox_to_anchor=(1.02,1),fontsize=8);figure.tight_layout()
    return figure
