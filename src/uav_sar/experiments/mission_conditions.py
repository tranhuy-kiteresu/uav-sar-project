"""Per-sortie conditions and reproducible, imperfect SAR observations."""
from copy import deepcopy
import hashlib
import math

import numpy as np

DEFAULT_CONDITIONS = {
    "seed": 42,
    "wind_scale": 1.,
    "gust_at_s": 90.,
    "gust_duration_s": 60.,
    "gust_m_s": 0.,
    "max_instability": .9,
    "motor_start_c": 32.,
    "motor_limit_c": 80.,
    "motor_load": 1.,
    "detection_probability": .85,
}


def weather_layers(layers, settings, gust_active):
    """Scale the map wind and add a co-directional gust without changing the corpus."""
    speed = layers["wind_speed_m_s"]
    gust = settings["gust_m_s"] if gust_active else 0.
    scale = settings["wind_scale"] + gust / np.maximum(speed, .001)
    return dict(layers,wind_speed_m_s=speed*settings["wind_scale"]+gust,
                wind_x_m_s=np.where(speed>.001,layers["wind_x_m_s"]*scale,gust),
                wind_y_m_s=np.where(speed>.001,layers["wind_y_m_s"]*scale,0.),
                turbulence=np.clip(layers["turbulence"]+gust/8,0,1))


def instability(layers, wind_limit):
    return .55*layers["wind_speed_m_s"]/max(.1,wind_limit)+.45*layers["turbulence"]


def motor_temperature(previous, seconds, ambient, wind, turbulence, speed, load):
    """First-order thermal response with modeled motor load, not device calibration."""
    equilibrium = ambient+load*(18+3*speed+2.5*wind+12*turbulence)
    return equilibrium+(previous-equilibrium)*math.exp(-seconds/120)


def detect(scene_id, seed, victim, scan_position, probability):
    """One reproducible opportunity per victim and sensor position."""
    key = f"{scene_id}:{seed}:{victim}:{scan_position[0]}:{scan_position[1]}"
    draw = int.from_bytes(hashlib.blake2b(key.encode(),digest_size=8).digest(),"big")/2**64
    return draw<probability


# Category, title, and the operator's next action for each reported incident.
INCIDENT_ADVICE = {
    "HIGH_WIND": ("WAIT_WEATHER","Gió vượt giới hạn","Dời lượt bay đến thời điểm ít gió hơn. Kiểm tra hướng và tốc độ gió trên cả đường đi lẫn đường về."),
    "WIND_GUST_LIMIT": ("WAIT_WEATHER","Gió giật vượt giới hạn","Thử lại ở thời điểm ít gió hơn. So sánh trên cùng bản đồ để kiểm tra UAV còn đường về hay không."),
    "WIND_INSTABILITY": ("WAIT_WEATHER","UAV mất ổn định do gió và nhiễu động","Dời lượt bay và kiểm tra lại các đoạn đi qua vùng nhiễu động."),
    "MOTOR_OVERHEAT": ("COOL_MOTOR","Động cơ quá nóng","Để nguội động cơ và kiểm tra tải. Trong mô phỏng, thử nhiệt độ khởi động thấp hơn và chạy lại cùng bản đồ."),
    "MOTOR_THERMAL_LIMIT": ("COOL_MOTOR","Động cơ vượt ngưỡng dừng","Kiểm tra hệ thống làm mát và tải động cơ trước khi chạy lại."),
    "BATTERY_INSUFFICIENT": ("CHECK_BATTERY","Pin không đủ cho nhiệm vụ","Dùng pin đã sạc đầy và kiểm tra lại phần năng lượng dự trữ cho đường về trước cất cánh."),
    "LOW_BATTERY": ("CHECK_BATTERY","Pin chạm giới hạn tìm kiếm","Thử pin đầy trên cùng bản đồ. Kiểm tra phần dự trữ khi về trạm trước khi tăng phạm vi bay."),
    "BATTERY_OVERHEAT": ("CHECK_BATTERY","Pin quá nhiệt","Chờ pin nguội hoặc thay pin trước lượt sau. Kiểm tra nhiệt độ trong hồ sơ pin trước khi chạy."),
    "GPS_PREFLIGHT": ("CHECK_GPS","GPS ở trạm dưới ngưỡng","Chờ tín hiệu định vị phục hồi và kiểm tra lại tọa độ trạm trước khi cất cánh."),
    "GPS_LOSS": ("CHECK_GPS","Mất GPS giữa chuyến","Khôi phục định vị và xác minh lại vị trí UAV cùng tọa độ trạm trước khi chạy lại."),
    "LINK_LOSS": ("CHECK_LINK","Mất liên lạc với trạm","Kiểm tra liên kết điều khiển và vùng phủ tín hiệu trên đường đi lẫn đường về."),
    "MOTOR_FAULT": ("CHECK_MOTOR","Lỗi động cơ","Kiểm tra động cơ và bộ điều tốc trước lượt tiếp theo. Chỉ chạy lại sau khi kiểm tra trước bay đạt."),
    "SENSOR_FAULT": ("CHECK_SENSOR","Camera hoặc cảm biến tìm kiếm bị lỗi","Kiểm tra camera hoặc cảm biến và xác nhận có ảnh quan sát trước khi chạy lại."),
    "COLLISION": ("CHECK_COLLISION","Va chạm giả lập","Kiểm tra vị trí va chạm trong nhật ký rồi lập lại đường tránh vật cản trước lượt thử tiếp theo."),
    "NO_FLY": ("CHECK_ROUTE","Đường bay gặp ô cấm","Cập nhật ô bị cấm và kiểm tra lại đường tìm kiếm lẫn đường về."),
    "WAYPOINT_UNAVAILABLE": ("CHECK_ROUTE","Điểm bay không thể tiếp cận","Bỏ điểm bay bị chặn khỏi YAML hoặc chọn lại chiến lược tự lập đường trên toàn bản đồ."),
    "RETURN_UNAVAILABLE": ("CHECK_ROUTE","Không còn đường về khả thi","Kiểm tra lộ trình về và phần thời gian, pin dành cho chặng này trước khi mở rộng tìm kiếm."),
    "NO_TARGET": ("REVIEW_OBSERVATION","Chưa có phát hiện mới","Kiểm tra ảnh và tầm nhìn. So sánh vùng P1/P2 còn bỏ sót trước khi điều chỉnh thứ tự quét."),
    "TIME_BUDGET": ("ALLOW_TIME","Chạm giới hạn thời gian","Tăng thời lượng cho phép trong mô phỏng và kiểm tra lại phần thời gian cần để về trạm."),
}


def postflight_review(report):
    """Tie operator actions to observed events and the actual sortie outcome."""
    items = []
    reviewed = set()
    for event in reversed(report["events"]):
        advice = INCIDENT_ADVICE.get(event["event_code"])
        if advice is None or advice[0] in reviewed:
            continue
        code,title,action = advice
        reviewed.add(code)
        state = next((step for step in report["stages"] if step["time_s"]>=event["at_s"]),None)
        measures = []
        if "motor_temperature_c" in event and code=="COOL_MOTOR":
            measures.append(f"động cơ {event['motor_temperature_c']:.1f} °C")
        if "wind_m_s" in event and code=="WAIT_WEATHER":
            measures.append(f"gió {event['wind_m_s']:.1f} m/s")
        if state and code=="CHECK_BATTERY":
            measures.append(f"pin {state['battery_temperature_c']:.1f} °C" if event["event_code"]=="BATTERY_OVERHEAT"
                            else f"pin còn {state['battery_wh']:.1f} Wh")
        details = f" ({', '.join(measures)})" if measures else ""
        items.append(dict(code=code,priority=2 if code in {"ALLOW_TIME","REVIEW_OBSERVATION"} else 3,title=title,
                          condition=f"{event['description']} Mốc {event['at_s']:.1f} giây{details}.",action=action))
    found,total = len(report["found"]),report["victim_count"]
    if found<total and report["timing"]["search_s"]>0:
        strategy = "ưu tiên P1/P2 theo khoảng cách" if report["strategy"]=="risk" else "ưu tiên P1/P2 có xét rủi ro"
        condition=f"Chấm sau chuyến bay: phát hiện {found}/{total} nạn nhân, quét {report['coverage']:.1%} vùng P1/P2."
        if report["coverage"]<1:
            items.append(dict(code="REPLAN_SEARCH",priority=2,title="Xem lại các ô ưu tiên chưa quét",
                              condition=condition,
                              action=f"Thử {strategy} với cùng bản đồ và seed. So sánh số phát hiện và thời gian về trạm."))
        else:
            items.append(dict(code="REVIEW_SENSOR",priority=2,title="Kiểm tra chất lượng quan sát",
                              condition=condition,
                              action="Đối chiếu các vùng tầm nhìn thấp và che khuất. Chạy lại với điều kiện quan sát tốt hơn để so sánh."))
    if report["status"] in {"preflight_rejected","aborted_in_place","returned_after_incident"}:
        decision="Tạm hoãn với cấu hình hiện tại"
    elif report["status"]=="returned_incomplete":
        decision="Điều chỉnh kế hoạch trước khi lặp lại"
    else:
        decision="Đã quét đủ P1/P2 và quay về trạm"
        items.append(dict(code="REPEAT_VALIDATION",priority=1,condition="UAV đã hoàn thành vùng quét P1/P2 và về trạm.",
                          action="Kiểm thử thêm với một số seed và điều kiện môi trường khác."))
    ai_states = [stage for stage in report["stages"] if stage["ai_level"]]
    peak = max(ai_states,key=lambda stage:("Low","Medium","High","Critical").index(stage["ai_level"]),default=None)
    if peak and peak["ai_level"] in {"High","Critical"}:
        if report["status"]=="completed":
            decision="Kiểm tra cảnh báo trước khi lặp lại"
    return dict(decision=decision,items=sorted(items,key=lambda item:-item["priority"]),
                ai_peak_level=peak["ai_level"] if peak else None,
                ai_peak_time_s=peak["time_s"] if peak else None)

def mitigation(mission, battery, report):
    """Return an explicit counterfactual to run on the same map and seed."""
    cfg, pack = deepcopy(mission), dict(battery)
    settings = dict(DEFAULT_CONDITIONS,**cfg.get("conditions",{}))
    codes = {item["code"] for item in report["postflight_review"]["items"]}
    changes = []
    if "WAIT_WEATHER" in codes:
        settings.update(gust_m_s=0.,wind_scale=min(.7,settings["wind_scale"]))
        changes.append("Thử cửa sổ thời tiết ít gió hơn")
    if "COOL_MOTOR" in codes:
        settings.update(motor_start_c=min(32.,settings["motor_start_c"]),motor_load=min(1.,settings["motor_load"]))
        changes.append("Giả lập động cơ đã nguội và giảm tải nhiệt")
    if "CHECK_BATTERY" in codes:
        pack.update(remaining_percent=100.,temperature_c=min(pack["temperature_c"],29.))
        changes.append("Thử pin đã sạc đầy và ở nhiệt độ thấp hơn")
        fixed_faults = {"LOW_BATTERY","BATTERY_OVERHEAT"}
        if any(fault["code"] in fixed_faults for fault in cfg["faults"]):
            cfg["faults"] = [fault for fault in cfg["faults"] if fault["code"] not in fixed_faults]
            changes.append("Tắt sự cố pin giả lập để tạo lượt đối chứng")
    if "CHECK_SENSOR" in codes:
        cfg["sensor_ready"] = True
        cfg["faults"] = [fault for fault in cfg["faults"] if fault["code"]!="SENSOR_FAULT"]
        changes.append("Giả lập camera đã hoạt động và tắt sự cố cảm biến để đối chứng")
    if "ALLOW_TIME" in codes and cfg["max_duration_s"]<3600:
        cfg["max_duration_s"]=min(3600,2*cfg["max_duration_s"])
        changes.append(f"Tăng giới hạn thời gian lên {cfg['max_duration_s']:g} giây")
    if "REPLAN_SEARCH" in codes and not cfg.get("waypoints_xy") and not changes and report["status"]=="returned_incomplete":
        cfg["search_mode"]="risk" if report["strategy"]=="sweep" else "priority" if report["strategy"]=="risk" else "risk"
        changes.append("Đổi chiến lược quét P1/P2")
    if not changes:
        return None
    cfg["conditions"]=settings
    return cfg,pack,changes
