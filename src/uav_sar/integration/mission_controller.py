"""Shared execution, budget checks and artifact collection for UAV baselines."""
from __future__ import annotations

import json
import hashlib
from copy import deepcopy

import numpy as np
import math
import platform
import time
from collections import deque
from dataclasses import asdict
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PROTOCOL = "current-state-internal-fault-rule-replan-v6"
METHODS = ("greedy", "m1", "m2", "m3", "row_order", "row_random", "row_rule", "ga_rule", "belief_search")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.experiments.run_store import RunStore, read_run, source_version
from uav_sar.planning.coverage import SearchArea, lawnmower_order, row_endpoints
from uav_sar.planning.belief_search import BeliefSearch
from uav_sar.experiments.search_metrics import list_scan_events
from uav_sar.planning.astar import astar, dijkstra_from, reconstruct_path
from uav_sar.planning.random_planner import random_waypoints
from uav_sar.planning.ga.ga_planner import GAPlanner
from uav_sar.planning.ga.fitness import score_components
from uav_sar.uav.uav_model import UAV
from uav_sar.uav.sensors import InternalFaults
from uav_sar.risk.observations import RouteObservation
from uav_sar.uav.mission_budget import WindBudget, budget_reason, preflight_reason, runtime_wind_reason
from uav_sar.integration.trigger import RuleTrigger
from uav_sar.planning.replanner import repair_segment
from uav_sar.utils.config import load_config, load_yaml
from uav_sar.visualization.plot_map import plot_environment


def bfs_tree(gmap, start: tuple, diagonal: bool, cut: bool) -> tuple[dict, dict]:
    """Return hop distances and parents for the existing greedy policy."""
    dist, parent = {start: 0}, {start: None}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        for neighbor in gmap.neighbors(*cell, diagonal=diagonal, corner_cutting=cut):
            if neighbor not in dist:
                dist[neighbor] = dist[cell] + 1
                parent[neighbor] = cell
                queue.append(neighbor)
    return dist, parent


def path_to(parent: dict, goal: tuple) -> list:
    """Return the path excluding the current cell; unreachable goals raise."""
    path = []
    while goal is not None:
        path.append(goal)
        goal = parent[goal]
    return path[::-1][1:]


def _telemetry(env, uav, area, scenario: dict, previous_time: float | None,
               phase: str, action: str, success: bool) -> dict:
    state = uav.state
    now = env.t
    events = scenario.get("dynamic_events", [])
    active, started, ended = [], [], []
    for index, event in enumerate(events):
        start, end = event.get("start", 0.0), event.get("end")
        if start <= now and (end is None or now < end):
            active.append(index)
        if start <= now and (previous_time is None or previous_time < start):
            started.append(index)
        if end is not None and end <= now and (
            previous_time is None or previous_time < end
        ):
            ended.append(index)
    zones = area.coverage_by_zone(uav.scanned)
    return {
        "time_s": state.time_s, "environment_time_s": now,
        "phase": phase, "action": action, "action_success": success,
        "x": state.x, "y": state.y, "battery_wh": state.battery_wh,
        "battery_ratio": state.battery_ratio,
        "energy_used_wh": state.energy_used_wh, "distance_m": state.distance_m,
        "coverage": area.coverage(uav.scanned),
        "weighted_coverage": area.weighted_coverage(uav.scanned),
        "coverage_p1": zones["P1"], "coverage_p2": zones["P2"],
        "coverage_p3": zones["P3"], "victims_found": len(uav.found_ids),
        "found_victim_ids": sorted(uav.found_ids),
        "wind_speed_m_s": env.weather.wind_speed,
        "wind_dir_deg": env.weather.wind_dir,
        "temperature_c": env.weather.temperature,
        "environment_risk_at_uav": env.risk_at(*state.pos),
        "environment_risk_max": float(env.risk_map.max()),
        "risk_prediction_score": None, "risk_prediction_level": None,
        "active_event_ids": active, "started_event_ids": started,
        "ended_event_ids": ended,
    }


def _fingerprint(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def budget_stop_reason(uav: UAV, next_cell: tuple[int, int], home_path: list,
                       wind_bound: float, time_limit_s: float | None = None,
                       wind_dir_deg: float | None = None) -> str | None:
    """Check the next whole action plus home route and reserve, before moving."""
    if not home_path:
        return "return_path_missing"
    policy=WindBudget(wind_bound,wind_dir_deg)
    outbound=policy.path_cost(uav.energy,[uav.state.pos,next_cell])
    home=policy.path_cost(uav.energy,home_path)
    reserve=uav.reserve_ratio*uav.state.battery_capacity_wh
    return budget_reason(outbound,home,uav.state.battery_wh,reserve,
                         uav.state.time_s,time_limit_s)


def _make_plan(env, uav, area, cfg: dict, method: str, planner_seed: int) -> tuple[list, dict]:
    cells = area.remaining_cells(uav.scanned)
    def order_info(order, strategy):
        return {"waypoint_strategy":strategy,"waypoints":[list(cell) for cell in order],
                "effective_waypoint_count":len(order),"skip_scanned_targets":True}
    if method == "m1":
        order=random_waypoints(cells,np.random.default_rng(planner_seed))
        return order,order_info(order,"random_all_remaining_cells")
    if method == "m2":
        order=[cell for cell in lawnmower_order(env.map) if area.target_mask[cell[1], cell[0]]]
        return order,order_info(order,"lawnmower_all_free_cells")
    allowed = set(cells)
    pool = [cell for cell in row_endpoints(env.map, area.target_mask) if cell in allowed]
    def waypoint_info(order):
        return {"waypoint_pool": [list(c) for c in sorted(pool)],
                "waypoint_pool_sha256": _fingerprint({"cells": sorted(pool)}),
                "waypoints": [list(c) for c in order],
                "effective_waypoint_count": len(order), "waypoint_strategy": "row_endpoints"}
    if method in {"row_order", "row_random", "row_rule"}:
        order = (random_waypoints(pool,np.random.default_rng(planner_seed))
                 if method == "row_random" else pool)
        return order, waypoint_info(order)
    if method in {"m3","ga_rule"} and cells:
        result = GAPlanner(cfg, env, seed=planner_seed).plan(
            candidate_cells=cells, risk_map=env.risk_map.copy() if env.risk_map.any() else None)
        return list(result.best_chromosome.waypoints), {
            **(waypoint_info(result.best_chromosome.waypoints)
               if cfg["chromosome"].get("waypoint_strategy") == "row_endpoints" else {}),
            "best_fitness": result.best_fitness,
            "fitness_history": result.fitness_history,
            "generations_run": result.generations_run,
            "predicted_components": result.fitness_components,
            "effective_waypoint_count": len(result.best_chromosome.waypoints),
            "waypoint_strategy": cfg["chromosome"].get("waypoint_strategy","random"),
            "routing_cache_entries": result.routing_cache_entries,
            "planned_path": [list(cell) for cell in result.best_path],
        }
    return [], {}


def run_experiment(cfg: dict, scenario: dict, seed: int, runs_dir: Path,
                   extra_image_dir: Path | None = None, method: str = "greedy",
                   planner_seed: int | None = None) -> Path:
    """Execute one supported baseline through the shared budget and recording policy."""
    if method not in METHODS:
        raise ValueError("Unknown method: " + method)
    InternalFaults(scenario.get("faults"))  # Validate before opening a run.
    observed_cfg=cfg.get("risk_observation")
    if observed_cfg and method not in {"row_order","row_rule"}:
        raise ValueError("Observed-risk v2 currently supports row_order/row_rule only")
    if any(event.get("type", "danger_zone") != "danger_zone"
           for event in scenario.get("dynamic_events", [])):
        raise ValueError("Obstacle/no-fly dynamics are not implemented")
    cfg = deepcopy(cfg)
    cfg.setdefault("experiments",{})["method"]=method
    # Existing greedy callers may only load environment/UAV settings.
    for key,value in load_yaml("fitness_weights.yaml").items():
        cfg.setdefault(key,deepcopy(value))
    cfg["seed"] = seed
    planner_seed = seed if planner_seed is None else planner_seed
    time_limit = cfg.get("experiments", {}).get("time_budget_s")
    if time_limit is not None and (not math.isfinite(time_limit) or time_limit <= 0):
        raise ValueError("time_budget_s must be positive or null")
    if not 0 <= cfg["battery"]["reserve_ratio"] < 1:
        raise ValueError("reserve_ratio must be in [0, 1)")
    weather = scenario.get("weather", {})
    budget=WindBudget.from_weather(weather)
    search_cfg = cfg.get("search_study")
    if method == "belief_search" and not search_cfg:
        raise ValueError("belief_search requires experiments_search.yaml")
    if search_cfg:
        if (method not in {"m2", "belief_search"} or scenario.get("scenario_id") != "S01"
                or scenario.get("dynamic_events") or scenario.get("faults")
                or budget.wind_speed != 0 or budget.wind_dir_deg is None or observed_cfg):
            raise ValueError("Victim search study is S01 constant-zero-wind m2/belief_search only")
        if time_limit is None or not 0 < cfg["uav"]["detection_prob"] <= 1:
            raise ValueError("Search study needs a finite deadline and valid detection probability")
        if (search_cfg["minimum_expected_gain"] <= 0 or
                not math.isfinite(search_cfg["minimum_expected_gain"]) or
                not isinstance(search_cfg["max_decisions"], int) or search_cfg["max_decisions"] <= 0 or
                not isinstance(search_cfg["sensor_seed_offset"], int) or search_cfg["sensor_seed_offset"] < 0):
            raise ValueError("Invalid search contract")
    sensor_seed = seed + search_cfg["sensor_seed_offset"] if search_cfg else seed
    cfg["mission_budget"]=budget.as_dict()
    wind_bound=budget.wind_speed
    not_launched_reason=preflight_reason(cfg,budget)
    rule_mode=method in {"row_rule","ga_rule"}
    rule=cfg.get("rule_replan")
    if rule_mode and rule is None:
        raise ValueError("Rule methods need configs/experiments_dynamic.yaml")
    trigger=RuleTrigger(rule) if rule_mode else None
    if rule_mode and (not math.isfinite(rule["planning_delay_s"]) or rule["planning_delay_s"]<0):
        raise ValueError("planning_delay_s must be finite and nonnegative")
    started_wall = time.perf_counter()
    env = SAREnvironment.from_config(cfg, seed=seed, scenario_cfg=scenario)
    env.step(0.0)
    constant_direction = budget.wind_dir_deg
    initial = {
        "grid": env.map.grid.tolist(), "priority": env.zones.priority.tolist(),
        "map_generation":getattr(env.map,"generation_info",None),
        "priority_weights": env.zones.weights,
        "assignment_contract": cfg.get("assignment"),
        "p1_region_ids": env.zones.region_ids(env.map).tolist() if cfg.get("assignment") else None,
        "search_target_mask": SearchArea(env).target_mask.tolist() if cfg.get("assignment") else None,
        "base_station": list(env.map.base_station),
        "cell_size_m": cfg["uav"]["cell_size"],
        "victims": [asdict(victim) for victim in env.victims],
        "weather": env.weather.as_dict(),
        "dynamic_events": scenario.get("dynamic_events", []),
        "faults_requested": scenario.get("faults", {}),
        "coordinate_convention": "(x,y); grid[y][x]; y increases downwards",
    }
    packages = {}
    for name in ("numpy", "PyYAML", "matplotlib"):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    metadata = {
        "method": method, "simulator_version": "grid2d-action-boundary-v2",
        "protocol": cfg.get("assignment", {}).get("version", "victim-belief-search-s01-v1" if search_cfg else PROTOCOL),
        "profile": cfg.get("experiments", {}).get("profile", "research"),
        "map_generator_version":cfg["map"].get("generator_version","legacy-connected-v1"),
        "research_manifest": cfg.get("research",{}).get("manifest_path"),
        "execution_workers": cfg.get("research",{}).get("workers_effective",1),
        "wind_bound_m_s": wind_bound,
        "return_cost_policy": ("exact_constant_wind" if constant_direction is not None
                               else "wind_envelope_headwind_bound"),
        "planning_clock_policy": "offline compute; wall latency reported separately",
        "risk_geometry_version": "free-cells-disk-v2",
        "planner_observation_policy": ("current risk snapshots for rule repair; no future events" if rule_mode
                                       else "initial current snapshot; no future events; no replanning"),
        "planning_estimate_kind": budget.as_dict()["estimate_kind"],
        "flight_limits": cfg.get("flight_limits"),
        "flight_limits_calibrated": False,
        "replan_delay_policy": ("configured deterministic hover; CPU latency separate" if rule_mode else None),
        "wind_direction_convention": "FROM angle: 0=+x, 90=+y, grid y increases downwards",
        "scenario_id": scenario.get("scenario_id", "custom"),
        "seeds": {"environment": seed, "uav_detection": sensor_seed,
                  "planner": planner_seed if method in {"m1", "m3", "row_random", "ga_rule"} else None,
                  "planner_requested":planner_seed},
        "planner_rng_used":method in {"m1", "m3", "row_random", "ga_rule"},
        "config": cfg, "scenario": scenario, "code_version": source_version(ROOT),
        "runtime": {"python": platform.python_version(), "packages": packages},
        "model_version": None,
        "operational_observations_file": "operational_observations.jsonl" if cfg.get("operational_sensors") else None,
        "operational_sensor_contract": cfg.get("operational_sensors"),
        "search_contract": search_cfg,
        "sensor_contract": "keyed-position-visit-v1" if search_cfg else "legacy-sequential-v1",
        "scan_events_file": "scan_events.jsonl" if search_cfg else None,
        "features": {"risk_ai": False, "internal_fault_injection": bool(scenario.get("faults")),
                     "dynamic_replanning": rule_mode},
        "telemetry_sampling": "initial, after each move+scan, observed fault, decision, final",
        "internal_fault_policy": "observed after atomic actions; current factor prices flight, scan and hover; no future fault oracle",
        "navigation_failure_policy": "stop at current cell; no emergency-landing or dead-reckoning dynamics",
        "decision_trace_file": "decision_trace.json",
        "risk_observation_contract":observed_cfg,
        "observations_file":"observations.jsonl" if observed_cfg else None,
        "scenario_family":scenario.get("scenario_family",scenario.get("scenario_id")),
        "preview_contains_victim_ground_truth": True,
        "limitations": ["return assurance limited to declared wind envelope and static obstacles",
                        "M3 optimizes a finite waypoint tour; full coverage not guaranteed",
                        "no continuous dynamics or real-flight calibration"],
    }
    metadata["search_policy"]={
        "m1":"shuffle_initial_unscanned_cells_then_skip_covered",
        "m2":"all_free_cells_even_rows_left_to_right_odd_rows_right_to_left_then_skip_covered",
        "m3":"GA_waypoint_tour_with_configured_strategy_then_skip_covered",
        "greedy":"minimum_BFS_hops_divided_by_priority_weight_then_Astar_connector",
    }.get(method,method)
    planner_config = {name: cfg[name] for name in (
        "ga", "chromosome", "early_stop", "fitness", "weights", "normalization", "penalty", "path_planning"
    ) if name in cfg} if method in {"m3","ga_rule"} else {"policy": method, **({"waypoint_strategy": "row_endpoints"}
                                       if method.startswith("row_") else {})}
    if rule_mode:
        planner_config={**planner_config,"rule_replan":rule}
    planner_config={**planner_config,"path_planning":deepcopy(cfg["path_planning"])}
    metadata["planner_config"] = planner_config
    metadata["planner_signature"] = _fingerprint(planner_config)
    study = {"protocol": metadata["protocol"], "search_contract": search_cfg, "source": metadata["code_version"],
             "profile": metadata["profile"], "runtime": metadata["runtime"],
             "risk_observation_contract":observed_cfg,
             "execution_workers": metadata["execution_workers"],
             "fitness_definition": {key:cfg[key] for key in ("fitness","weights","normalization","penalty")},
             "scenario": scenario,
             "physics": {key: cfg[key] for key in ("uav", "battery", "map", "zones", "victims")},
             "time_budget_s": time_limit,"mission_budget":budget.as_dict(),
             "flight_limits":cfg.get("flight_limits")}
    if not search_cfg:
        study.pop("search_contract")
    metadata["study_group"] = _fingerprint(study)
    metadata["pair_key"] = _fingerprint({"study": study, "initial": initial,
                                        "environment_seed": seed, "detection_seed": sensor_seed})
    with RunStore(runs_dir, metadata, initial) as store:
        uav = (UAV(env,cfg,seed=seed,initial_scan=False) if not_launched_reason
               else UAV(env,cfg,seed=seed,faults=scenario.get("faults")))
        area = SearchArea(env)
        belief = BeliefSearch(env.map, env.zones.priority, cfg) if method == "belief_search" else None
        logged_scan = -1
        last_action_prediction = None
        previous_record = None
        search_decisions = 0
        previous_time = None
        peak_sampled_risk = 0.0
        risk_samples = []
        replan_events=[]
        needs_replan=False
        return_risk_fallback=False
        initial_risk=env.risk_map.copy()
        observed_fault_count=0
        pending_battery_return=False
        return_replan_requested=False
        priced_return_factor=uav.energy.drain_factor
        replan_attempts=[]
        observer=RouteObservation(observed_cfg,seed,initial) if observed_cfg else None
        observation_times=set()

        def planning_risk():
            return observer.current_map() if observer else env.risk_map

        def observe_route(route,phase):
            packet=observer.query(route,phase,store.rows-1)
            if packet["time_s"] not in observation_times:
                with (store.path/"observations.jsonl").open("a",encoding="utf-8") as stream:
                    stream.write(json.dumps(packet,allow_nan=False)+"\n")
                    stream.flush()
                observation_times.add(packet["time_s"])
            return packet

        def mission_snapshot() -> dict:
            return {"time_s":env.t,"position":list(uav.state.pos),
                    "battery_wh":uav.state.battery_wh,
                    "battery_capacity_wh":uav.state.battery_capacity_wh,
                    "drain_factor":uav.state.battery_drain_factor,
                    "motor_ok":uav.state.motor_ok,"gps_quality":uav.state.gps_quality,
                    "coverage":area.coverage(uav.scanned),
                    "covered_cells":int(uav.scanned.sum()),
                    "scanned_sha256":hashlib.sha256(uav.scanned.tobytes()).hexdigest()}

        def trace(kind: str, **details) -> None:
            store.trace({"kind":kind,"state":mission_snapshot(),
                         "telemetry_step":store.rows-1,**details})

        def record(phase: str, action: str, success: bool = True) -> None:
            nonlocal previous_time, peak_sampled_risk, observed_fault_count, pending_battery_return
            nonlocal logged_scan, previous_record
            snapshot = _telemetry(
                env, uav, area, scenario, previous_time, phase, action, success
            )
            store.append(snapshot)
            if cfg.get("operational_sensors"):
                sensor = cfg["operational_sensors"]
                altitude = sensor["altitude_m"]
                dx = (uav.state.x - env.map.base_station[0]) * cfg["uav"]["cell_size"]
                dy = (uav.state.y - env.map.base_station[1]) * cfg["uav"]["cell_size"]
                dt = env.t - previous_record["time_s"] if previous_record else 0.
                packet = {"time_s": env.t, "telemetry_step": store.rows-1,
                          "altitude_m": altitude, "distance_controller_m": math.sqrt(dx*dx+dy*dy+altitude*altitude),
                          "pressure_pa": sensor["sea_level_pressure_pa"]*math.exp(-altitude/sensor["scale_height_m"]),
                          "temperature_c": env.weather.temperature, "wind_m_s": env.weather.wind_speed,
                          "battery_ratio": uav.state.battery_wh/uav.state.battery_capacity_wh,
                          "drain_wh_s": (uav.state.energy_used_wh-previous_record["energy_used_wh"])/dt if dt > 0 else None,
                          "motor_health": float(uav.state.motor_ok), "gps_quality": uav.state.gps_quality,
                          "observation_age_s": 0., "sensor_version": sensor["version"],
                          "pressure_source": sensor["pressure_source"], "initial_drain_unavailable": dt <= 0}
                with (store.path / "operational_observations.jsonl").open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(packet, allow_nan=False) + "\n")
            if search_cfg and success and action in {"initialize", "move_scan", "scan"} and uav.last_scan and uav.last_scan["scan_index"] > logged_scan:
                packet = deepcopy(uav.last_scan)
                packet.update(phase=phase, telemetry_step=store.rows-1,
                              action_prediction=last_action_prediction,
                              battery_wh=uav.state.battery_wh,
                              energy_used_wh=uav.state.energy_used_wh,
                              distance_m=uav.state.distance_m,
                              coverage=snapshot["coverage"],
                              environment_risk=snapshot["environment_risk_at_uav"],
                              reserve_wh=uav.reserve_ratio*uav.state.battery_capacity_wh)
                packet["actual_increment"] = {key: snapshot[key] - previous_record[key]
                    for key in ("time_s", "distance_m", "energy_used_wh")} if previous_record else None
                with (store.path / "scan_events.jsonl").open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(packet, allow_nan=False) + "\n")
                    stream.flush()
                if belief:
                    belief.observe(packet)
                logged_scan = packet["scan_index"]
            previous_record = snapshot
            if observer:
                observer.capture(snapshot,env.risk_map)
            if success and action in {"initialize","move_scan"}:
                risk_samples.append(snapshot["environment_risk_at_uav"])
            if snapshot["started_event_ids"] or snapshot["ended_event_ids"]:
                trace("environment_event_observed",started_event_ids=snapshot["started_event_ids"],
                      ended_event_ids=snapshot["ended_event_ids"],
                      active_event_ids=snapshot["active_event_ids"])
            for event in uav.faults.events[observed_fault_count:]:
                fault_action="fault_"+event["fault"]+"_observed"
                store.append(_telemetry(env,uav,area,scenario,env.t,"fault",fault_action,True))
                trace("fault_observed",**event)
                if event["fault"]=="battery" and uav.state.battery_drain_factor>1:
                    pending_battery_return=True
            observed_fault_count=len(uav.faults.events)
            previous_time = env.t
            peak_sampled_risk = max(
                peak_sampled_risk, snapshot["environment_risk_at_uav"]
            )

        def fly(path: list, phase: str) -> bool:
            nonlocal search_stop,needs_replan,return_replan_requested,last_action_prediction
            for index,(x,y) in enumerate(path):
                navigation_stop=uav.navigation_stop_reason()
                if navigation_stop:
                    search_stop=navigation_stop
                    record(phase,navigation_stop,False)
                    trace("navigation_stopped",reason=navigation_stop,phase=phase)
                    return False
                if phase=="return" and rule_mode and uav.energy.drain_factor!=priced_return_factor:
                    search_stop="battery_fault_during_return"
                    return_replan_requested=True
                    record(phase,search_stop,False)
                    trace("return_requested",reason=search_stop)
                    return False
                if phase=="search" and rule_mode and pending_battery_return:
                    search_stop="battery_fault_return"
                    record(phase,search_stop,False)
                    trace("return_requested",reason=search_stop)
                    return False
                breach=runtime_wind_reason(cfg,budget,env.weather.wind_speed)
                if breach:
                    search_stop=breach
                    record(phase,breach,False)
                    return False
                packet=observe_route([uav.state.pos,*path[index:]],phase) if observer else None
                if phase=="search" and packet and not packet["fresh"]:
                    search_stop="observation_stale_or_missing_return"
                    record(phase,search_stop,False)
                    trace("return_requested",reason=search_stop)
                    return False
                if phase=="search" and trigger:
                    path_risk=(packet["features"]["route_risk_max"] if packet else
                               max((env.risk_at(*p) for p in path[index:]),default=0.))
                    current_risk=packet["features"]["local_risk"] if packet else env.risk_at(*uav.state.pos)
                    decision=trigger.decision(env.t,current_risk,path_risk)
                    if decision:
                        search_stop=decision
                        needs_replan=decision=="risk_on_remaining_path"
                        record(phase,decision,False)
                        trace("replan_requested" if needs_replan else "return_requested",
                              reason=decision,current_risk=current_risk,
                              remaining_path_risk=path_risk,
                              remaining_route=[list(c) for c in path[index:]])
                        return False
                if phase=="search":
                    stop=budget_stop_reason(uav,(x,y),home_route((x,y)),wind_bound,time_limit,
                                            wind_dir_deg=constant_direction)
                    if stop:
                        search_stop=stop
                        record(phase,stop,False)
                        return False
                if search_cfg:
                    last_action_prediction = dict(zip(("distance_m", "time_s", "energy_used_wh"),
                        budget.action_cost(uav.energy, x-uav.state.x, y-uav.state.y)))
                    last_action_prediction["return_wh_after_action"] = budget.path_cost(uav.energy, home_route((x,y)))[2]
                moved=uav.move_to(x,y)
                record(phase,"move_scan" if moved else "action_rejected",moved)
                if not moved:
                    if uav.can_move_to(x,y):
                        _,_,fly_wh=uav.energy.move_cost(x-uav.state.x,y-uav.state.y,
                            env.weather.wind_speed,env.weather.wind_dir)
                        _,scan_wh=uav.energy.scan_cost()
                        if fly_wh+scan_wh>uav.state.battery_wh:
                            search_stop=phase+"_insufficient_energy"
                    return False
            return True

        record("initial","initialize",not bool(not_launched_reason))
        if observer and not not_launched_reason:
            if not uav.hover(observed_cfg["warmup_s"]):
                raise ValueError("Cannot afford observation warmup")
            record("observation","planning_hover")
        params=cfg["uav"]
        planning_start=time.perf_counter()
        _,home_parent=dijkstra_from(env.map,env.map.base_station,
            diagonal=params["allow_diagonal"],corner_cutting=params["allow_corner_cutting"])
        targets,planner_info=([],{}) if not_launched_reason or uav.navigation_stop_reason() else _make_plan(
            env,uav,area,cfg,method,planner_seed)
        planning_latency=time.perf_counter()-planning_start
        initial_planning_latency=planning_latency
        target_iter=iter(targets)

        def home_route(position: tuple[int, int]) -> list:
            return reconstruct_path(home_parent, position)[::-1]

        search_stop=not_launched_reason or "coverage_complete"
        while not not_launched_reason and (belief is not None or area.remaining_cells(uav.scanned)):
            if uav.navigation_stop_reason():
                search_stop=uav.navigation_stop_reason()
                record("search",search_stop,False)
                trace("navigation_stopped",reason=search_stop,phase="search")
                break
            if rule_mode and pending_battery_return:
                search_stop="battery_fault_return"
                record("search",search_stop,False)
                trace("return_requested",reason=search_stop)
                break
            planning_start=time.perf_counter()
            if belief is not None:
                if search_decisions >= search_cfg["max_decisions"]:
                    search_stop = "belief_decision_limit"
                    break
                route, decision = belief.choose(uav.state.pos, uav.energy, budget,
                    uav.state.battery_wh, env.t, home_parent)
                search_decisions += 1
                planning_latency += time.perf_counter() - planning_start
                trace("belief_target_selected", **decision)
                if not route:
                    search_stop = "belief_no_affordable_gain"
                    break
                if len(route) == 1:
                    seconds, wh = uav.energy.scan_cost()
                    stop = budget_reason((0., seconds, wh), budget.path_cost(uav.energy, home_route(uav.state.pos)),
                        uav.state.battery_wh, uav.reserve_ratio*uav.state.battery_capacity_wh, env.t, time_limit)
                    if stop:
                        search_stop = stop
                        break
                    last_action_prediction = {"distance_m": 0., "time_s": seconds, "energy_used_wh": wh,
                        "return_wh_after_action": budget.path_cost(uav.energy, home_route(uav.state.pos))[2]}
                    uav.scan()
                    record("search", "scan")
                elif not fly(route[1:], "search"):
                    break
                continue
            if needs_replan:
                before=mission_snapshot()
                delay=rule["planning_delay_s"]
                home_cost=budget.path_cost(uav.energy,home_route(uav.state.pos))
                hold=(0.,delay,uav.energy.hover_w*delay*uav.energy.drain_factor/3600.)
                stop=budget_reason(hold,home_cost,uav.state.battery_wh,
                    uav.reserve_ratio*uav.state.battery_capacity_wh,env.t,time_limit)
                if stop:
                    search_stop="replan_delay_"+stop
                    record("replan",search_stop,False)
                    attempt={"trigger":"risk_on_remaining_path","before":before,
                             "cpu_latency_s":time.perf_counter()-planning_start,
                             "outcome":"rejected","reason":search_stop}
                    replan_attempts.append(attempt)
                    trace("replan_rejected",**attempt)
                    break
                frozen_risk=planning_risk().copy()
                route,goal=repair_segment(env.map,uav.state.pos,targets,uav.scanned,frozen_risk,cfg)
                repair_cpu=time.perf_counter()-planning_start
                if not uav.hover(delay):
                    search_stop=uav.navigation_stop_reason() or "replan_hover_rejected"
                    record("replan",search_stop,False)
                    trace("replan_rejected",reason=search_stop,
                          cpu_latency_s=repair_cpu)
                    break
                record("replan","planning_hover")
                trigger.mark_replan(env.t)
                after=mission_snapshot()
                replan_events.append({"trigger":"risk_on_remaining_path","before":before,"after":after,
                    "completed_at_s":env.t,"simulated_delay_s":delay,"cpu_latency_s":repair_cpu,"cpu_exceeded_simulated_delay":repair_cpu>delay,
                    "goal":None if goal is None else list(goal),"route":[list(c) for c in route],
                    "remaining_waypoints":sum(not uav.scanned[y,x] for x,y in targets)})
                replan_events[-1]["action"]="continue_search"
                replan_attempts.append({**replan_events[-1],"outcome":"planned"})
                trace("replan_planned",**replan_events[-1])
                needs_replan=False
                if pending_battery_return or uav.navigation_stop_reason():
                    continue
            elif rule_mode:
                goal=next((c for c in targets if not uav.scanned[c[1],c[0]]
                           and planning_risk()[c[1],c[0]]<rule["risk_threshold"]),None)
                route=astar(env.map,uav.state.pos,goal,risk_map=planning_risk(),
                    risk_weight=rule["risk_weight"],diagonal=params["allow_diagonal"],
                    corner_cutting=params["allow_corner_cutting"]) if goal is not None else []
            else:
                if method=="greedy":
                    dist,parent=bfs_tree(env.map,uav.state.pos,params["allow_diagonal"],
                                         params["allow_corner_cutting"])
                    candidates=[cell for cell in area.remaining_cells(uav.scanned)
                                if cell in dist and dist[cell]>0]
                    goal=min(candidates,key=lambda c:dist[c]/(area.weights[c[1],c[0]]+1e-9)) if candidates else None
                else:
                    goal=next((cell for cell in target_iter if not uav.scanned[cell[1],cell[0]]),None)
                route=astar(env.map,uav.state.pos,goal,risk_map=initial_risk,
                    risk_weight=cfg["path_planning"]["risk_weight"],diagonal=params["allow_diagonal"],
                    corner_cutting=params["allow_corner_cutting"]) if goal is not None else []
            planning_latency+=time.perf_counter()-planning_start
            if goal is None:
                search_stop="no_safe_remaining_waypoint" if rule_mode else "plan_exhausted"
                break
            if not route:
                search_stop="target_unreachable"
                break
            if not fly(route[1:],"search"):
                if needs_replan:continue
                if search_stop=="coverage_complete":search_stop="search_action_rejected"
                break

        def plan_return(cause: str, count_replan: bool = False) -> list:
            """Price and record a concrete route from current observed mission state."""
            nonlocal planning_latency,search_stop,return_risk_fallback
            route_home=home_route(uav.state.pos)
            decision_start=time.perf_counter()
            before=mission_snapshot()
            delay=rule["planning_delay_s"] if count_replan else 0.
            reserve=uav.reserve_ratio*uav.state.battery_capacity_wh
            home_cost=budget.path_cost(uav.energy,route_home)
            hold=(0.,delay,uav.energy.hover_w*delay*uav.energy.drain_factor/3600.)
            delay_reason=budget_reason(hold,home_cost,uav.state.battery_wh,reserve,env.t,time_limit)
            waited=0.
            if delay and delay_reason is None:
                if uav.hover(delay):
                    waited=delay
                    record("replan","planning_hover")
            navigation_stop=uav.navigation_stop_reason()
            preferred=(astar(env.map,uav.state.pos,env.map.base_station,risk_map=planning_risk(),
                risk_weight=rule["risk_weight"],diagonal=params["allow_diagonal"],
                corner_cutting=params["allow_corner_cutting"])
                if any(planning_risk()[cell[1],cell[0]]>0 for cell in route_home) else route_home)
            # shortcut: test two declared routes; validate energy-optimal routing before global reachability claims.
            candidates=[p for p in (preferred,route_home) if p]
            affordable=[p for p in candidates if budget_reason((0.,0.,0.),budget.path_cost(uav.energy,p),
                        uav.state.battery_wh,reserve,env.t,time_limit) is None]
            if affordable:
                route_home=affordable[0]
            else:
                # Emergency return may spend reserve; it must still be physically affordable.
                energy_only=[p for p in candidates if budget.path_cost(uav.energy,p)[2]<=uav.state.battery_wh]
                route_home=min(energy_only,key=lambda p:budget.path_cost(uav.energy,p)[2]) if energy_only else []
            if navigation_stop:
                route_home=[]
                cause=navigation_stop
            planned_cost=budget.path_cost(uav.energy,route_home) if route_home else None
            cpu=time.perf_counter()-decision_start
            decision={"trigger":cause,"action":"return_to_base","before":before,
                "after":mission_snapshot(),"completed_at_s":env.t,
                "simulated_delay_s":waited,"configured_delay_s":delay,
                "delay_rejection_reason":delay_reason if delay and not waited else None,
                "cpu_latency_s":cpu,"cpu_exceeded_simulated_delay":cpu>waited,
                "goal":list(env.map.base_station),"route":[list(c) for c in route_home],
                "estimated_return_wh":None if planned_cost is None else planned_cost[2],
                "candidate_costs":[{"route":[list(c) for c in p],
                    "energy_wh":budget.path_cost(uav.energy,p)[2],
                    "budget_reason":budget_reason((0.,0.,0.),budget.path_cost(uav.energy,p),
                        uav.state.battery_wh,reserve,env.t,time_limit)} for p in candidates],
                "reserve_wh":reserve,"reserve_feasible":bool(route_home and budget_reason(
                    (0.,0.,0.),planned_cost,uav.state.battery_wh,reserve,env.t,time_limit) is None),
                "energy_feasible":bool(route_home),
                "remaining_waypoints":sum(not uav.scanned[y,x] for x,y in targets)}
            trace("return_planned" if route_home else "return_unavailable",**decision)
            if count_replan:
                replan_attempts.append({**decision,"outcome":"planned" if route_home else "unreachable"})
                if route_home:
                    replan_events.append(decision)
                search_stop=cause if route_home else (navigation_stop or "return_energy_unreachable_after_fault")
            if preferred and route_home and route_home!=preferred:
                return_risk_fallback=True
                record("return","risk_route_budget_fallback",False)
            planning_latency+=cpu
            return route_home

        route_home=home_route(uav.state.pos) if not not_launched_reason else []
        navigation_stop=uav.navigation_stop_reason()
        if navigation_stop:
            search_stop=navigation_stop
            route_home=[]
            trace("return_unavailable",reason=navigation_stop,route=[])
        elif rule_mode and route_home and not not_launched_reason:
            route_home=plan_return("battery_fault_return" if pending_battery_return else search_stop,
                                   count_replan=pending_battery_return)
        priced_return_factor=uav.energy.drain_factor
        returned=False
        return_reason=(search_stop if uav.navigation_stop_reason() or search_stop=="return_energy_unreachable_after_fault" else "return_path_missing")
        while route_home:
            return_replan_requested=False
            returned=fly(route_home[1:],"return") and uav.state.pos==env.map.base_station
            if return_replan_requested:
                route_home=plan_return("battery_fault_during_return",count_replan=True)
                priced_return_factor=uav.energy.drain_factor
                if not route_home:
                    return_reason=search_stop
                continue
            return_reason=(search_stop if search_stop=="return_insufficient_energy" or uav.navigation_stop_reason() else "return_action_rejected")
            break
        complete = not area.remaining_cells(uav.scanned)
        status = "not_launched" if not_launched_reason else "completed" if returned and complete else (
            "returned_early" if returned else "failed"
        )
        reason = not_launched_reason or ("coverage_complete_and_returned" if status == "completed" else (
            search_stop if returned else (search_stop if search_stop=="flight_wind_envelope_breached" else return_reason)
        ))
        record("final", "mission_end", returned)
        if not math.isclose(env.t, uav.state.time_s, abs_tol=1e-8):
            raise ValueError("Environment and UAV clocks disagree")
        if uav.state.battery_wh < 0:
            raise ValueError("Negative battery after mission")

        figure, axis = plt.subplots(figsize=(10, 7))
        try:
            plot_environment(
                env, uav, ax=axis,
                title=f"{method.upper()} | {metadata['scenario_id']} | {status} (simulation ground truth)",
            )
            figure.tight_layout()
            figure.savefig(store.path / "trajectory.png")
            if extra_image_dir is not None:
                image_dir = Path(extra_image_dir) / store.run_id
                image_dir.mkdir(parents=True, exist_ok=False)
                figure.savefig(image_dir / "trajectory.png")
        finally:
            plt.close(figure)

        summary = {
            "status": status, "termination_reason": reason, "partial": False,
            "search_stop_reason": search_stop, "returned_to_base": bool(returned),
            "returned_with_reserve":bool(returned and uav.state.battery_wh>=
                uav.reserve_ratio*uav.state.battery_capacity_wh-1e-9),
            "return_reserve_shortfall_wh":max(0.,uav.reserve_ratio*uav.state.battery_capacity_wh-uav.state.battery_wh) if returned else None,
            "coverage_complete": complete, "final_position": list(uav.state.pos),
            "distance_m": uav.state.distance_m, "time_s": uav.state.time_s,
            "environment_time_s": env.t, "energy_used_wh": uav.state.energy_used_wh,
            "battery_wh": uav.state.battery_wh,
            "coverage": area.coverage(uav.scanned),
            "weighted_coverage": area.weighted_coverage(uav.scanned),
            "coverage_by_zone": area.coverage_by_zone(uav.scanned),
            "victims_found": len(uav.found_ids), "victims_total": len(env.victims),
            "found_victim_ids": sorted(uav.found_ids),
            "covered_cells": [[int(x), int(y)] for y, x in zip(*uav.scanned.nonzero())],
            "environment_risk_peak_sampled_at_uav": peak_sampled_risk,
            "risk_prediction_score": None, "risk_prediction_level": None,
            "replan_count": len(replan_events), "replan_events":replan_events,
            "replan_attempts":replan_attempts,"fault_events":uav.faults.events,
            "final_internal_state":{"motor_ok":uav.state.motor_ok,"gps_quality":uav.state.gps_quality,
                                    "battery_drain_factor":uav.state.battery_drain_factor},
            "decision_trace_file":"decision_trace.json",
            "return_risk_fallback":return_risk_fallback,
            "planning_latency_s": planning_latency,
            "initial_offline_planning_latency_s":initial_planning_latency,
            "online_repair_latency_s":sum(event["cpu_latency_s"] for event in replan_events),
            "online_repair_max_latency_s":max((event["cpu_latency_s"] for event in replan_events),default=0.),
            "planner_info": planner_info, "protocol": PROTOCOL,
            "elapsed_wall_s": time.perf_counter() - started_wall,
            "trajectory_image": "trajectory.png",
        }
        if search_cfg:
            from uav_sar.experiments.search_metrics import discovery_metrics
            summary["search_metrics"] = discovery_metrics(initial, list_scan_events(store.path), cfg)
            summary["search_decisions"] = search_decisions
            summary["search_objective"] = "expected-victim-detection-gain-per-priced-Wh-v1"
            summary["legacy_fitness_reporting_only"] = True
            summary["scan_events_sha256"] = hashlib.sha256((store.path / "scan_events.jsonl").read_bytes()).hexdigest()
        if method in {"m3","ga_rule"}:
            planner_info["prediction_scope"] = budget.as_dict()["estimate_kind"]+"; initial risk snapshot; not a dynamic forecast"
        summary["objective_components"] = score_components(
            cfg,uav.state.distance_m,uav.state.time_s,uav.state.energy_used_wh,
            math.fsum(risk_samples)/len(risk_samples) if risk_samples else 0.,summary["weighted_coverage"],
            penalty=0.0 if returned else cfg["penalty"]["no_return"],
        )
        if not_launched_reason:
            summary["objective_components"]=None
        if method in {"m3","ga_rule"} and planner_info.get("predicted_components"):
            actual = summary["objective_components"]
            summary["initial_snapshot_prediction_error"] = {
                key: actual[key]-planner_info["predicted_components"][key]
                for key in ("distance_m","time_s","energy_wh","R_n","C_n","fitness")}
        if method == "m3" and not not_launched_reason and not scenario.get("dynamic_events") and not scenario.get("faults") and weather.get(
                "wind_speed_profile","constant") == "constant":
            predicted = planner_info.get("predicted_components",{})
            for key,actual in (("distance_m",summary["distance_m"]),
                               ("energy_wh",summary["energy_used_wh"]),
                               ("C_n",summary["weighted_coverage"]),
                               ("fitness",summary["objective_components"]["fitness"])):
                if key in predicted and not math.isclose(predicted[key],actual,rel_tol=1e-9,abs_tol=1e-9):
                    raise ValueError("Predicted/executed M3 mismatch: " + key)
        trace("mission_outcome",status=status,reason=reason,returned_to_base=returned,
              replan_count=len(replan_events))
        store.finish(summary)
    return store.path

