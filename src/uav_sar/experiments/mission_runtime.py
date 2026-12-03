"""Single-UAV SAR autonomy experiment on the fixed corpus. Simulation only."""
from __future__ import annotations

import math
from datetime import datetime, timezone

import numpy as np

from ..environment.grid_map import GridMap
from ..planning.astar import astar
from ..risk.operational import LEVELS, predict_advice
from ..uav.energy_model import EnergyModel
from ..uav.mission_budget import budget_reason
from .corpus_analysis import STRATEGIES, scan_cells, scan_offsets, segment_cost, trial
from .mission_conditions import (DEFAULT_CONDITIONS, detect, instability, motor_temperature,
                                 postflight_review, weather_layers)

INJECTABLE = {"GPS_LOSS","LINK_LOSS","LOW_BATTERY","HIGH_WIND","SENSOR_FAULT",
              "COLLISION","BATTERY_OVERHEAT","NO_FLY","MOTOR_FAULT"}


def number(value, lower, upper, name):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not lower<=value<=upper:
        raise ValueError(f"{name} phải nằm trong [{lower}, {upper}].")
    return float(value)


def xy(value, shape, name):
    if (not isinstance(value,(tuple,list)) or len(value)!=2 or any(type(x) is not int for x in value)
            or not (0<=value[0]<shape[1] and 0<=value[1]<shape[0])):
        raise ValueError(f"{name} nằm ngoài lưới hoặc thiếu tọa độ nguyên.")
    return tuple(value)


def validate_inputs(mission, battery, scenario, layers):
    if not isinstance(mission,dict) or not isinstance(battery,dict):
        raise ValueError("Cấu hình nhiệm vụ và hồ sơ pin phải là đối tượng YAML.")
    for value,name in [(mission.get("mission_id"),"mission_id"),(battery.get("battery_id"),"battery_id")]:
        if not isinstance(value,str) or not value.strip() or len(value)>80:
            raise ValueError(f"{name} phải có từ 1 đến 80 ký tự.")
    if mission.get("version")!="corpus-sar-autonomy-v1":
        raise ValueError("Phiên bản cấu hình nhiệm vụ không được hỗ trợ.")
    if type(mission.get("uav_count")) is not int or mission["uav_count"]!=1:
        raise ValueError("Runtime mô phỏng hỗ trợ một UAV.")
    if (not isinstance(mission.get("search_mode"),str) or mission["search_mode"] not in {"auto",*STRATEGIES}
            or type(mission.get("sensor_ready")) is not bool):
        raise ValueError("Chế độ tìm kiếm hoặc cờ kiểm tra cảm biến không hợp lệ.")
    for key,lo,hi in [("altitude_m",10,120),("speed_m_s",1,10),("max_duration_s",1,3600),
                      ("reserve_percent",1,90),("no_target_timeout_s",1,3600),
                      ("max_battery_temperature_c",20,80)]:
        number(mission.get(key),lo,hi,key)
    limits = mission.get("weather")
    if not isinstance(limits,dict):
        raise ValueError("Thiếu giới hạn môi trường weather.")
    for key,lo,hi in [("max_wind_m_s",0,10),("min_gps_quality",0,1),("min_link_quality",0,1)]:
        number(limits.get(key),lo,hi,key)
    for key,lo,hi in [("remaining_percent",0,100),("design_capacity_wh",1,1000),
                      ("temperature_c",-30,100),("charge_cycles",0,100000),
                      ("design_cycle_life",1,100000),("health_percent",1,100)]:
        number(battery.get(key),lo,hi,key)
    if any(type(battery[k]) is not int for k in ("charge_cycles","design_cycle_life")):
        raise ValueError("Số chu kỳ pin phải là số nguyên.")
    shape = layers["blocked"].shape
    area = mission.get("search_area_xyxy")
    if not isinstance(area,(list,tuple)) or len(area)!=4:
        raise ValueError("search_area_xyxy cần có bốn tọa độ.")
    x0,y0 = xy(area[:2],shape,"Góc đầu vùng tìm kiếm")
    x1,y1 = xy(area[2:],shape,"Góc cuối vùng tìm kiếm")
    if x0>x1 or y0>y1:
        raise ValueError("Hai góc vùng tìm kiếm bị đảo.")
    launch = mission.get("launch_xy")
    base = xy(scenario["base_xy"] if launch is None else launch,shape,"Điểm cất cánh")
    if layers["blocked"][base[1],base[0]]:
        raise ValueError("Điểm cất cánh trùng vật cản.")
    faults = mission.get("faults")
    if not isinstance(faults,list) or len(faults)>30:
        raise ValueError("faults phải là danh sách tối đa 30 sự cố.")
    for fault in faults:
        if not isinstance(fault,dict) or not isinstance(fault.get("code"),str) or fault["code"] not in INJECTABLE:
            raise ValueError("Mã sự cố giả lập không hợp lệ.")
        number(fault.get("at_s"),0,mission["max_duration_s"],"Thời điểm sự cố")
        if fault["code"]=="NO_FLY":
            xy(fault.get("cell_xy"),shape,"Ô cấm bay")
    area_mask = np.zeros(shape,dtype=bool)
    area_mask[y0:y1+1,x0:x1+1] = True
    requested = mission.get("waypoints_xy",[])
    if not isinstance(requested,list) or len(requested)>100:
        raise ValueError("waypoints_xy phải là danh sách tối đa 100 điểm.")
    waypoints = [xy(item,shape,"Điểm bay") for item in requested]
    if (len(waypoints)!=len(set(waypoints)) or base in waypoints
            or any(not area_mask[y,x] or layers["blocked"][y,x] for x,y in waypoints)):
        raise ValueError("Điểm bay cần duy nhất, nằm trong vùng tìm kiếm và tránh ô trạm hoặc vật cản.")
    settings = mission.get("conditions",{})
    if not isinstance(settings,dict) or settings.keys()-DEFAULT_CONDITIONS.keys():
        raise ValueError("conditions chứa trường không hợp lệ.")
    conditions = dict(DEFAULT_CONDITIONS,**settings)
    for name,lo,hi in [
        ("seed",0,2**31-1),("wind_scale",0,3),("gust_at_s",0,3600),("gust_duration_s",0,3600),
        ("gust_m_s",0,12),("max_instability",.15,2),("motor_start_c",-20,130),
        ("motor_limit_c",40,110),("motor_load",.25,3),("detection_probability",0,1),
    ]:
        number(conditions[name],lo,hi,name)
    if type(conditions["seed"]) is not int:
        raise ValueError("Seed phát hiện phải là số nguyên.")
    return base,area_mask,waypoints,conditions


def assess_difficulty(mission, battery, layers, mask, cell_size):
    """Transparent dimensionless rating, separate from the corpus difficulty."""
    weather = mission["weather"]
    area_m2 = int(mask.sum())*cell_size**2
    capacity = battery["remaining_percent"]*battery["health_percent"]/10000
    factors = {
        "area": min(1.,area_m2/160000),
        "terrain": min(1.,float(np.quantile(layers["slope_deg"][mask],.9))/25),
        "weather": float(np.clip(.55*np.mean(layers["wind_speed_m_s"][mask])/max(.1,weather["max_wind_m_s"])
                                  +.25*np.mean(layers["turbulence"][mask])
                                  +.20*np.mean(1-layers["visibility"][mask]),0,1)),
        "obstacles": min(1.,float(np.mean(layers["blocked"][mask]))/.35),
        "energy": 1-capacity,
        "fleet": 1/mission["uav_count"],
    }
    weights = dict(area=.15,terrain=.18,weather=.22,obstacles=.20,energy=.20,fleet=.05)
    score = sum(factors[k]*weights[k] for k in factors)
    level = "Dễ" if score<.38 else "Trung bình" if score<.58 else "Khó"
    return dict(level=level,score=score,area_m2=area_m2,factors=factors,weights=weights)


def recommendations(packet, model, *, difficulty, phase, stalled, reserve_margin, visibility, clearance):
    """Combine the operational classifier and explicit mission rules. No control output."""
    try:
        advice = predict_advice(packet,model) if model is not None else None
    except ValueError:
        advice = None
    route = "risk" if difficulty!="Dễ" else "priority"
    notices = []
    def add(code,priority,condition,action,benefit):
        notices.append(dict(code=code,priority=priority,condition=condition,action=action,expected_benefit=benefit))
    if advice:
        risk_fields = {
            "altitude_m": ("Độ cao", ".0f", " m"),
            "distance_controller_m": ("Khoảng cách đến trạm", ".0f", " m"),
            "pressure_deviation_pa": ("Độ lệch áp suất", ".0f", " Pa"),
            "temperature_c": ("Nhiệt độ không khí", ".1f", " °C"),
            "wind_m_s": ("Tốc độ gió", ".1f", " m/s"),
            "battery_ratio": ("Mức pin", ".0%", ""),
            "drain_wh_s": ("Mức tiêu hao", ".3f", " Wh/s"),
            "motor_health": ("Sức khỏe động cơ", ".0%", ""),
            "gps_quality": ("Chất lượng GPS", ".0%", ""),
        }
        for reason in advice["reasons"]:
            label,fmt,unit = risk_fields[reason["feature"]]
            add("AI_THRESHOLD",reason["severity"],f"{label} {reason['value']:{fmt}}{unit} đã chạm ngưỡng theo dõi.",
                reason["recommendation"],"Đối chiếu chỉ số này trước khi mở rộng tìm kiếm.")
        if advice["ai_level"]!=advice["rule_level"]:
            add("AI_RISK",LEVELS.index(advice["alert_level"]),"Phân hạng AI và mức theo ngưỡng khác nhau.",
                "Đọc các chỉ số tại mốc này và đối chiếu nhật ký trước khi đổi cấu hình.",
                "Tránh điều chỉnh nhiệm vụ chỉ dựa vào một mức phân hạng.")
    if reserve_margin<=5 and phase in {"search","return"}:
        add("RETURN",3,f"Pin dư sau khi trừ chặng về và dự trữ còn {reserve_margin:.1f} Wh.",
            "Ưu tiên quay về theo đường đã kiểm tra.","Duy trì dự trữ pin khi kết thúc.")
    elif phase=="search":
        add("ENERGY_ROUTE",1,"Đang tìm kiếm và còn pin dự trữ",
            "Ưu tiên điểm P1/P2 chưa quét ở gần và hạn chế quãng nối.","Giảm bay lặp và tiêu hao.")
        if stalled:
            add("REVIEW_SEARCH",2,"Quá thời gian mà chưa có phát hiện mới",
                f"Đánh giá lại các vùng P1 chưa quét và thử chiến lược {STRATEGIES[route]}.",
                "Tập trung thời gian còn lại vào khu vực có khả năng phát hiện cao hơn.")
        if visibility<.6 and clearance>=15:
            add("REVIEW_ALTITUDE",1,"Tầm nhìn thấp, còn khoảng cách với địa hình",
                "Kiểm tra tầm nhìn và vùng khuất trên bản đồ. Thử lại khi điều kiện quan sát tốt hơn.",
                "Tăng cơ hội phát hiện ở vùng đang bị che khuất.")
    return advice,sorted(notices,key=lambda item:-item["priority"])


def run_mission(mission, battery, scenario, layers, labels, cfg, catalog, model=None, *, on_observation=None):
    base,area,waypoints,conditions = validate_inputs(mission,battery,scenario,layers)
    original_layers = layers
    layers = weather_layers(original_layers,conditions,False)
    model_cfg = dict(cfg,uav=dict(cfg["uav"],speed=mission["speed_m_s"]),
                     experiments=dict(cfg["experiments"],time_budget_s=mission["max_duration_s"]))
    flight = EnergyModel(model_cfg)
    difficulty = assess_difficulty(mission,battery,layers,area,flight.cell)
    strategy = mission["search_mode"]
    if strategy=="auto":
        strategy = "priority" if difficulty["level"]=="Dễ" else "risk"
    reserve_fraction = mission["reserve_percent"]/100
    capacity = battery["design_capacity_wh"]*battery["health_percent"]/100
    initial_wh = capacity*battery["remaining_percent"]/100
    reserve = capacity*reserve_fraction
    limits = mission["weather"]
    max_wind = min(limits["max_wind_m_s"],mission["speed_m_s"]-.5)
    restricted = (layers["blocked"]|(layers["elevation_m"]>mission["altitude_m"]-10)
                  |(layers["gps_quality"]<limits["min_gps_quality"])
                  |(layers["link_quality"]<limits["min_link_quality"]))
    gust_active = False
    wind_index = instability(layers,max_wind)
    grid = GridMap(restricted | (layers["wind_speed_m_s"]>max_wind)
                   | (wind_index>conditions["max_instability"]),base)
    target_mask = area & ~layers["blocked"] & np.isin(layers["priority"], (1,2))
    target_cells = int(target_mask.sum())
    scan_grid = GridMap(layers["blocked"],base)
    offsets = scan_offsets(cfg["uav"]["scan_radius"])
    victims = {(v["x"],v["y"]):v["id"] for v in labels["victims"] if target_mask[v["y"],v["x"]]}
    found, scanned = set(), set()
    events, observations = [], []
    clock = distance = spent = 0.
    phase_time = {"search":0.,"return":0.}
    attempts, detection_times = set(), []
    motor_c = conditions["motor_start_c"]
    motor_alerted = False
    drain = 0.
    position = base
    phase = "preflight"
    status = "preflight_rejected"
    fault_queue = sorted(mission["faults"],key=lambda item:item["at_s"])
    last_find = 0.
    stalled = False
    link_override = False
    gps_override = False
    motor_ok = True
    sensor_ok = mission["sensor_ready"]
    temperature = battery["temperature_c"]
    wind_override = False
    recommendation_state = None
    emergency_code = None
    battery_loss = 0.
    plan_summary = None
    home_cache = {}

    def log(code,action,result,description=None,severity=None,**details):
        rule = catalog.get(code,{})
        events.append(dict(at_s=round(clock,3),event_code=code,severity=severity or rule.get("severity","info"),
                           description=description or rule.get("cause",code),action=action,result=result,
                           phase=phase,position_xy=position,**details))

    def cost(path, scan=False):
        return sum((segment_cost(flight,layers,a,b,scan) for a,b in zip(path,path[1:])),np.zeros(3))

    def home(at):
        if wind_override:
            return []
        if at not in home_cache:
            home_cache[at] = astar(grid,at,base,risk_map=layers["traversal_risk"],
                                    risk_weight=2.4 if strategy=="risk" else 0.)
        return home_cache[at]

    def observe(return_cost=0.):
        nonlocal recommendation_state
        x,y=position
        h=mission["altitude_m"]
        atm=cfg["operational_sensors"]
        packet = dict(altitude_m=h,distance_controller_m=math.hypot((x-base[0])*flight.cell,(y-base[1])*flight.cell,h),
                      pressure_pa=atm["sea_level_pressure_pa"]*math.exp(-h/atm["scale_height_m"]),
                      temperature_c=float(layers["temperature_c"][y,x]),
                      wind_m_s=max(float(layers["wind_speed_m_s"][y,x]),limits["max_wind_m_s"]+.1) if wind_override else float(layers["wind_speed_m_s"][y,x]),
                      battery_ratio=max(0.,(initial_wh-spent)/capacity),drain_wh_s=drain,
                      gps_quality=0. if gps_override else float(layers["gps_quality"][y,x]),
                      motor_health=float(motor_ok)*float(np.clip(
                          (conditions["motor_limit_c"]+8-motor_c)/18,0,1)),
                      observation_age_s=0.)
        visibility=float(layers["visibility"][y,x])
        ai,notices=recommendations(packet,model,difficulty=difficulty["level"],phase=phase,stalled=stalled,
                                   reserve_margin=initial_wh-spent-reserve-return_cost,visibility=visibility,
                                   clearance=h-float(layers["elevation_m"][y,x]))
        signature=(ai["alert_level"] if ai else None, tuple(item["code"] for item in notices))
        if model is not None and ai is None and signature!=recommendation_state:
            log("AI_UNAVAILABLE","fall_back_to_rules","observed",description="AI không đánh giá được gói quan sát.",severity="medium")
        if notices and signature!=recommendation_state:
            log("RECOMMENDATION","present_to_operator","shown",description="Đã cập nhật khuyến nghị.",
                severity="high" if notices[0]["priority"]>=2 else "info",recommendations=notices)
        recommendation_state=signature
        observations.append(dict(time_s=round(clock,3),phase=phase,position_xy=position,
                                 event_count=len(events),distance_m=round(distance,3),battery_wh=round(initial_wh-spent,4),
                                 battery_temperature_c=temperature,motor_temperature_c=motor_c,
                                 wind_instability=float(wind_index[y,x]),gust_active=gust_active,found_count=len(found),
                                 link_quality=0. if link_override else float(layers["link_quality"][y,x]),
                                 visibility=visibility,packet=packet,
                                 ai_level=ai["ai_level"] if ai else None,
                                 rule_level=ai["rule_level"] if ai else None,
                                 alert_level=ai["alert_level"] if ai else None,recommendations=notices))
        if on_observation is not None:
            on_observation(observations[-1])

    def execute(next_point, scan):
        nonlocal clock,distance,spent,position,drain,last_find,stalled,motor_c
        d,t,e=segment_cost(flight,layers,position,next_point,scan)
        distance += float(d)
        clock += float(t)
        spent += float(e)
        phase_time[phase] += float(t)
        x,y = next_point
        motor_c = motor_temperature(motor_c,float(t),float(layers["temperature_c"][y,x]),
                                    float(layers["wind_speed_m_s"][y,x]),float(layers["turbulence"][y,x]),
                                    mission["speed_m_s"],conditions["motor_load"])
        drain=float(e/t)
        position=next_point
        if scan and sensor_ok:
            cells=scan_cells(scan_grid,position,offsets)
            scanned.update(p for p in cells if target_mask[p[1],p[0]])
            newly = set()
            for px,py in cells:
                victim = victims.get((px,py))
                opportunity = (victim,position)
                if victim is None or victim in found or opportunity in attempts:
                    continue
                attempts.add(opportunity)
                occlusion = float(layers["occlusion"][py,px]) if "occlusion" in layers else 0.
                probability = conditions["detection_probability"]*float(layers["visibility"][y,x])*(1-occlusion)
                if detect(scenario["map_id"],conditions["seed"],victim,position,probability):
                    newly.add(victim)
            if newly:
                found.update(newly)
                last_find=clock
                stalled=False
                detection_times.append(dict(time_s=round(clock,3),victim_ids=sorted(newly),total=len(found)))
                log("TARGET_OBSERVED","record_scan","recorded",
                    description="Cảm biến mô phỏng đã phát hiện nạn nhân.",victim_ids=sorted(newly))
            elif not stalled and clock-last_find>=mission["no_target_timeout_s"]:
                stalled=True
                log("NO_TARGET",catalog["NO_TARGET"]["action"],"continue_with_review")
        observe(float(cost(home(position))[2]))

    def apply_fault(fault):
        nonlocal phase,status,emergency_code,link_override,gps_override,motor_ok,sensor_ok,temperature,wind_override
        nonlocal initial_wh,battery_loss
        code=fault["code"]
        if code=="GPS_LOSS":
            gps_override=True
        elif code=="LINK_LOSS":
            link_override=True
        elif code=="MOTOR_FAULT":
            motor_ok=False
        elif code=="SENSOR_FAULT":
            sensor_ok=False
        elif code=="LOW_BATTERY":
            drop=max(0.,initial_wh-spent-reserve-5.)
            initial_wh-=drop
            battery_loss+=drop
        elif code=="HIGH_WIND":
            wind_override=True
        elif code=="BATTERY_OVERHEAT":
            temperature=max(temperature,mission["max_battery_temperature_c"]+1)
        elif code=="NO_FLY":
            x,y=fault["cell_xy"]
            restricted[y,x]=True
            grid.grid[y,x]=1
            home_cache.clear()
        action=catalog[code]["action"]
        emergency_code=code
        if phase=="preflight":
            log(code,"reject","launch_blocked",scheduled_at_s=fault["at_s"])
            status,phase="preflight_rejected","abort"
        elif action=="stop" or not grid.is_free(*position):
            log(code,"stop","aborted_in_place",scheduled_at_s=fault["at_s"])
            phase,status="abort","aborted_in_place"
        else:
            log(code,action,"return_requested",scheduled_at_s=fault["at_s"])
            phase="return"
        observe()

    def due_faults():
        while fault_queue and fault_queue[0]["at_s"]<=clock+1e-9 and phase!="abort":
            apply_fault(fault_queue.pop(0))

    def refresh_weather():
        nonlocal gust_active,layers,wind_index
        active = (conditions["gust_m_s"]>0 and conditions["gust_at_s"]<=clock
                  <conditions["gust_at_s"]+conditions["gust_duration_s"])
        if active == gust_active:
            return
        gust_active = active
        layers = weather_layers(original_layers,conditions,active)
        wind_index = instability(layers,max_wind)
        grid.grid[:] = restricted | (layers["wind_speed_m_s"]>max_wind) | (wind_index>conditions["max_instability"])
        home_cache.clear()
        log("WIND_GUST","recheck_route","started" if active else "ended",
            description="Bắt đầu gió giật mô phỏng." if active else "Gió giật đã kết thúc.",
            gust_m_s=conditions["gust_m_s"])

    def environmental_limits():
        nonlocal motor_alerted,emergency_code,phase,status
        refresh_weather()
        if phase not in {"search","return"}:
            return
        if motor_c>=conditions["motor_limit_c"]+8:
            emergency_code="MOTOR_THERMAL_LIMIT"
            log(emergency_code,"stop","aborted_in_place",motor_temperature_c=motor_c)
            phase,status="abort","aborted_in_place"
            return
        if motor_c>=conditions["motor_limit_c"] and not motor_alerted:
            motor_alerted=True
            emergency_code="MOTOR_OVERHEAT"
            log(emergency_code,"return","return_requested",motor_temperature_c=motor_c)
            phase="return"
        x,y=position
        if not grid.is_free(x,y) and not restricted[y,x]:
            emergency_code="WIND_GUST_LIMIT" if layers["wind_speed_m_s"][y,x]>max_wind else "WIND_INSTABILITY"
            log(emergency_code,"stop","aborted_in_place",wind_m_s=float(layers["wind_speed_m_s"][y,x]),
                instability=float(wind_index[y,x]))
            phase,status="abort","aborted_in_place"

    log("MISSION_LOADED","validate","loaded",description="Đã nạp cấu hình, hồ sơ pin và bản đồ.")
    refresh_weather()
    log("DIFFICULTY","assess","classified",description=f"{difficulty['level']} · {STRATEGIES[strategy]}")
    bx,by=base
    preflight = ("MOTOR_OVERHEAT" if motor_c>=conditions["motor_limit_c"] else
                 "BATTERY_OVERHEAT" if temperature>=mission["max_battery_temperature_c"] else
                 "BATTERY_INSUFFICIENT" if initial_wh<=reserve else
                 "SENSOR_FAULT" if not sensor_ok else
                 "GPS_PREFLIGHT" if layers["gps_quality"][by,bx]<limits["min_gps_quality"] else
                 "LINK_LOSS" if layers["link_quality"][by,bx]<limits["min_link_quality"] else
                 "HIGH_WIND" if layers["wind_speed_m_s"][by,bx]>max_wind else
                 "WIND_INSTABILITY" if wind_index[by,bx]>conditions["max_instability"] else
                 "NO_FLY" if not grid.is_free(*base) else None)
    if preflight:
        log(preflight,"reject","launch_blocked",battery_wh=initial_wh,motor_temperature_c=motor_c,
            wind_m_s=float(layers["wind_speed_m_s"][by,bx]),instability=float(wind_index[by,bx]))
        emergency_code=preflight
    else:
        due_faults()
        if phase=="preflight":
            connected=np.zeros_like(restricted,dtype=bool)
            for x,y in grid.reachable_from(base):
                connected[y,x]=True
            plan_layers=dict(layers,blocked=~connected,priority=np.where(area,layers["priority"],3))
            plan_cfg=dict(model_cfg,battery=dict(cfg["battery"],capacity_wh=initial_wh,reserve_ratio=reserve/initial_wh))
            if any(not connected[y,x] for x,y in waypoints):
                emergency_code="WAYPOINT_UNAVAILABLE"
                log(emergency_code,"reject","launch_blocked")
            else:
                plan=trial(dict(scenario,base_xy=base),plan_layers,plan_cfg,strategy,waypoints=waypoints or None)
                search=plan["points_xy"][1:plan["search_end_index"]+1]
                plan_summary=dict(projected_elapsed_s=float(plan["elapsed"]),projected_energy_wh=float(plan["energy"]),
                                  projected_coverage=float(np.sum(plan["scanned"]&target_mask)/max(1,int(target_mask.sum()))),
                                  navigable_target_fraction=float(np.sum(connected&target_mask)/max(1,int(target_mask.sum()))))
                if not search:
                    emergency_code={"return_time_budget_triggered":"TIME_BUDGET",
                                    "return_reserve_triggered":"BATTERY_INSUFFICIENT"}.get(plan["stop_reason"],"RETURN_UNAVAILABLE")
                    log(emergency_code,"reject","launch_blocked")
                else:
                    phase="search"
                    log("TAKEOFF","simulate","started",description="Bắt đầu thực thi quỹ đạo tìm kiếm.")
                    observe(float(cost(home(position))[2]))
                    for step in search:
                        environmental_limits()
                        due_faults()
                        if phase!="search":
                            break
                        if target_cells and len(scanned)==target_cells:
                            break
                        if step not in grid.neighbors(*position):
                            sx,sy=step
                            emergency_code=("WIND_GUST_LIMIT" if layers["wind_speed_m_s"][sy,sx]>max_wind else
                                            "WIND_INSTABILITY" if wind_index[sy,sx]>conditions["max_instability"] else "NO_FLY")
                            log(emergency_code,"return","remaining_path_blocked",next_position_xy=step)
                            break
                        return_route=home(step)
                        failure=budget_reason(cost([position,step],True),cost(return_route),initial_wh-spent,
                                              reserve,clock,mission["max_duration_s"]) if return_route else "route_unreachable"
                        if failure:
                            emergency_code=("LOW_BATTERY" if failure=="return_reserve_triggered" else
                                            "TIME_BUDGET" if failure=="return_time_budget_triggered" else "RETURN_UNAVAILABLE")
                            log(emergency_code,"return","budget_guard")
                            break
                        execute(step,True)
                    else:
                        if len(scanned)<target_cells:
                            planned_stop={"return_time_budget_triggered":"TIME_BUDGET",
                                          "return_reserve_triggered":"LOW_BATTERY"}.get(plan["stop_reason"])
                            if planned_stop:
                                log(planned_stop,"return","planned_search_limit")
                    if phase=="search" and target_cells and len(scanned)==target_cells:
                        log("SEARCH_COVERAGE_MET","return","search_complete",
                            description="Đã quét hết các ô mục tiêu P1/P2 trong vùng tìm.")
                    environmental_limits()
                    due_faults()
                    if phase!="abort":
                        phase="return"
                        log("RETURN_STARTED","return","checking_route",description="Đã kết thúc tìm kiếm, kiểm tra đường về.")
                        while position!=base and phase=="return":
                            environmental_limits()
                            due_faults()
                            if phase!="return":
                                break
                            path=home(position)
                            _,dt,wh=cost(path)
                            if not path or clock+dt>mission["max_duration_s"]+1e-7 or spent+wh>initial_wh-reserve+1e-7:
                                emergency_code="RETURN_UNAVAILABLE"
                                log(emergency_code,"stop","aborted_in_place")
                                phase,status="abort","aborted_in_place"
                                break
                            execute(path[1],False)
                        if position!=base:
                            environmental_limits()
                        due_faults()
                        if phase=="return":
                            phase="landed"
                            status=("returned_after_incident" if emergency_code else
                                    "completed" if target_cells and len(scanned)==target_cells else "returned_incomplete")
                            log("LANDING","simulate","at_base",description="Đã về ô xuất phát trong mô phỏng.")
    observe()
    log("MISSION_END","export",status,description="Đã tổng hợp trạng thái kết thúc nhiệm vụ.")
    result = dict(version=mission["version"],created_at_utc=datetime.now(timezone.utc).isoformat(),
                mission_id=mission["mission_id"],battery_id=battery["battery_id"],map_id=scenario["map_id"],
                strategy=strategy,requested_waypoints=waypoints,difficulty=difficulty,status=status,incident=emergency_code,
                elapsed_s=round(clock,3),distance_m=round(distance,3),energy_used_wh=round(spent,4),
                energy_left_wh=round(initial_wh-spent,4),reserve_wh=reserve,position_xy=position,
                battery_loss_wh=round(battery_loss,4),plan=plan_summary,
                found=sorted(found),victim_count=len(victims),coverage=len(scanned)/max(1,target_cells),
                search_stop_rule="unknown-victim-count",
                scanned_cells_xy=sorted(scanned),
                stages=observations,events=events,pending_faults=fault_queue,model_used=model is not None,
                conditions=conditions,search_area_xyxy=mission["search_area_xyxy"],
                starting_battery_percent=battery["remaining_percent"],initial_usable_wh=capacity*battery["remaining_percent"]/100,
                detection_attempts=len(attempts),detections=detection_times,
                timing=dict(search_s=round(phase_time["search"],3),return_s=round(phase_time["return"],3),
                            first_detection_s=detection_times[0]["time_s"] if detection_times else None,
                            last_detection_s=detection_times[-1]["time_s"] if detection_times else None,
                            all_detected_s=detection_times[-1]["time_s"] if victims and len(found)==len(victims) else None),
                scope="fixed-altitude grid simulation; seeded detections; no physical control")
    result["postflight_review"] = postflight_review(result)
    return result
