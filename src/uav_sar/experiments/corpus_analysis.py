"""Replay and compare simulated SAR routes on a selected corpus map."""
from __future__ import annotations

import math

import numpy as np

from ..environment.grid_map import GridMap
from ..planning.astar import astar, dijkstra_from, reconstruct_path
from ..planning.coverage import lawnmower_order
from ..uav.energy_model import EnergyModel
from ..uav.mission_budget import budget_reason


STRATEGIES = {
    "sweep": "Quét zíc-zắc + A*",
    "priority": "Ưu tiên P1/P2 theo khoảng cách + A*",
    "risk": "Ưu tiên P1/P2 theo rủi ro + A*",
}


def scan_offsets(radius):
    return [(dx,dy) for dx in range(-radius,radius+1) for dy in range(-radius,radius+1)
            if dx*dx+dy*dy <= radius*radius]


def scan_cells(grid, point, offsets):
    x,y = point
    return [(x+dx,y+dy) for dx,dy in offsets if grid.is_free(x+dx,y+dy)]



def segment_cost(model, layers, a, b, scan=False):
    """Price one segment with mean wind at both ends, in grid coordinates."""
    x, y = a
    nx, ny = b
    u = (float(layers["wind_x_m_s"][y, x]) + float(layers["wind_x_m_s"][ny, nx])) / 2
    v = (float(layers["wind_y_m_s"][y, x]) + float(layers["wind_y_m_s"][ny, nx])) / 2
    distance, time, energy = model.move_cost(nx-x, ny-y, math.hypot(u, v),
                                             math.degrees(math.atan2(-v, -u)))
    dwell_s, dwell_wh = model.scan_cost() if scan else (0., 0.)
    return np.array([distance, time+dwell_s, energy+dwell_wh])


def operational_packets(scenario, route, layers, cfg):
    """Derive sensor observations from the reference trajectory and raster layers."""
    model = EnergyModel(cfg)
    capacity = cfg["battery"]["capacity_wh"]
    visited = {item["point_index"] for item in route["waypoint_visits"]}
    altitude = scenario["cruise_altitude_m_reference"]
    atmosphere = cfg["operational_sensors"]
    pressure = atmosphere["sea_level_pressure_pa"] * math.exp(-altitude / atmosphere["scale_height_m"])
    bx, by = scenario["base_xy"]
    used = 0.
    packets = []
    for i, (x, y) in enumerate(route["points_xy"]):
        if i:
            _, dt, wh = segment_cost(model, layers, route["points_xy"][i-1], (x,y), i in visited)
            used += wh
        packets.append(dict(time_s=route["elapsed_s"][i], altitude_m=altitude,
                            distance_controller_m=math.hypot((x-bx)*model.cell,(y-by)*model.cell,altitude),
                            pressure_pa=pressure, temperature_c=float(layers["temperature_c"][y,x]),
                            wind_m_s=float(layers["wind_speed_m_s"][y,x]), battery_ratio=1-used/capacity,
                            drain_wh_s=wh/dt if i else None, motor_health=1.,
                            gps_quality=float(layers["gps_quality"][y,x]), observation_age_s=0.,
                            initial_drain_unavailable=(i==0)))
    return packets


def trial(scenario, layers, cfg, strategy, *, waypoints=None):
    """Fly a deterministic search and reserve a return leg before each waypoint."""
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown SAR strategy: {strategy}")
    grid = GridMap(layers["blocked"], scenario["base_xy"])
    model = EnergyModel(cfg)
    targets = grid.free_mask & np.isin(layers["priority"], (1,2))
    remaining = ([p for p in lawnmower_order(grid) if targets[p[1],p[0]]]
                 if waypoints is None else list(waypoints))
    risk = layers["traversal_risk"] if strategy == "risk" else None
    risk_weight = 2.4 if risk is not None else 0.
    _, parents = dijkstra_from(grid, grid.base_station, risk_map=risk, risk_weight=risk_weight)
    budget_s = cfg["experiments"]["time_budget_s"]
    battery = cfg["battery"]
    reserve_wh = battery["capacity_wh"]*battery["reserve_ratio"]
    offsets = scan_offsets(cfg["uav"]["scan_radius"])
    scanned = np.zeros_like(targets)
    path = [grid.base_station]
    return_path = path
    search_cost = np.zeros(3)
    return_cost = np.zeros(3)
    stop_reason = "targets_exhausted"

    def path_cost(points, scan):
        return sum((segment_cost(model, layers, a, b, scan) for a,b in zip(points,points[1:])),
                   np.zeros(3))

    while remaining:
        x,y = path[-1]
        if waypoints is None:
            remaining = [p for p in remaining if not scanned[p[1],p[0]] and p != (x,y)]
        if not remaining:
            break
        goal = remaining[0]
        if strategy != "sweep" and waypoints is None:
            def waypoint_rank(point):
                px,py = point
                penalty = 1+float(risk[py,px]) if risk is not None else 1.
                return layers["priority"][py,px], math.hypot(px-x,py-y)*penalty
            goal = min(remaining, key=waypoint_rank)
        leg = astar(grid, (x,y), goal, risk_map=risk, risk_weight=risk_weight)
        # Routing costs are symmetric. Price this path in the actual return
        # direction afterward, since wind makes flight costs directional.
        home = reconstruct_path(parents, goal)[::-1]
        if not leg or not home:
            stop_reason = "route_unreachable"
            break
        leg_cost, home_cost = path_cost(leg, True), path_cost(home, False)
        reason = budget_reason(leg_cost, home_cost, battery["capacity_wh"]-search_cost[2],
                               reserve_wh, search_cost[1], budget_s)
        if reason:
            stop_reason = reason
            break
        for point in leg[1:]:
            for nx,ny in scan_cells(grid, point, offsets):
                scanned[ny,nx] = True
        if waypoints is not None:
            remaining.pop(0)
        path.extend(leg[1:])
        search_cost += leg_cost
        return_path, return_cost = home, home_cost

    distance, elapsed, used = search_cost+return_cost
    return dict(points_xy=path+return_path[1:], search_end_index=len(path)-1,
                scanned=scanned, distance=distance, elapsed=elapsed, energy=used,
                coverage=float((scanned & targets).sum()/targets.sum()) if targets.any() else 0.,
                stop_reason=stop_reason)


def route_trace(scenario, route, layers, cfg):
    """Build replay measurements and the first scan step of each covered cell."""
    grid = GridMap(layers["blocked"], scenario["base_xy"])
    model = EnergyModel(cfg)
    points = route["points_xy"]
    boundary = route["search_end_index"]
    offsets = scan_offsets(cfg["uav"]["scan_radius"])
    reference_steps = (None if "waypoint_visits" not in route else
                       {v["point_index"] for v in route["waypoint_visits"]})
    accumulated = np.zeros((len(points),3))
    first_scan = np.full_like(layers["priority"], -1, dtype=int)
    for i,(a,b) in enumerate(zip(points,points[1:]), 1):
        scan = (i <= boundary if reference_steps is None else i in reference_steps)
        accumulated[i] = accumulated[i-1]+segment_cost(model,layers,a,b,scan)
        if scan:
            for x,y in scan_cells(grid,b,offsets):
                if first_scan[y,x] < 0:
                    first_scan[y,x] = i
    if "elapsed_s" in route:
        accumulated[:,1] = route["elapsed_s"]
    return accumulated, first_scan
