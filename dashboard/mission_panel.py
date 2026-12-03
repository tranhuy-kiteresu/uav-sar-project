"""Mission setup, simulation playback and log exports for the corpus dashboard."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
import numpy as np
import pandas as pd
import streamlit as st
import yaml

from uav_sar.experiments.corpus_analysis import STRATEGIES
from uav_sar.experiments.mission_conditions import DEFAULT_CONDITIONS, mitigation
from uav_sar.experiments.mission_io import load_advice_model, mission_defaults
from uav_sar.experiments.mission_runtime import INJECTABLE, run_mission

from replay_controls import playback_position, show_playback, start_playback

STATUSES = {"preflight_rejected":"Chặn cất cánh","completed":"Quét đủ và về trạm",
            "returned_incomplete":"Về trạm, vùng quét còn thiếu",
            "returned_after_incident":"Về trạm sau sự cố","aborted_in_place":"Dừng mô phỏng tại vị trí hiện tại"}
PHASES = {"preflight":"Trước khi bay","search":"Tìm kiếm","return":"Quay về","landed":"Đã về trạm","abort":"Dừng"}
SEVERITIES = {"info":"Thông tin","medium":"Trung bình","high":"Cao","critical":"Nguy cấp"}
RISK = {"Low":"Thấp","Medium":"Trung bình","High":"Cao","Critical":"Nguy cấp"}
PRESETS = {
    "Điều kiện bản đồ": ({},100),
    "Pin không đủ để cất cánh": ({},15),
    "Pin hạn chế, phải quay về sớm": ({},34),
    "Động cơ nóng dần": ({"motor_start_c":68.,"motor_load":2.2},100),
    "Gió giật giữa chuyến": ({"gust_at_s":60.,"gust_m_s":5.,"gust_duration_s":80.},100),
    "Khả năng phát hiện thấp": ({"detection_probability":.25},100),
}



@st.cache_resource(show_spinner=False)
def advice_model(root):
    return load_advice_model(root)


def read_yaml(upload, fallback):
    if upload is None:
        return fallback
    if upload.size > 65536:
        raise ValueError("Tệp YAML vượt 64 KiB.")
    data = yaml.safe_load(upload.getvalue())
    if not isinstance(data,dict):
        raise ValueError("Tệp YAML cần chứa một đối tượng.")
    if "missions" in data:
        raise ValueError("Đây là danh mục nhiều mẫu. Chọn Mẫu có sẵn hoặc tải lên một YAML nhiệm vụ.")
    return data


@st.cache_data(show_spinner=False)
def read_mission_catalog(path: Path, modified_ns: int):
    data = yaml.safe_load(path.read_bytes())
    rows = data["missions"]
    entries = {row["mission"]["mission_id"]:row for row in rows}
    if len(entries)!=len(rows) or len(entries)!=data["count"] or not entries:
        raise ValueError("Số lượng mẫu hoặc mã nhiệm vụ trong danh mục không hợp lệ.")
    return entries


def select_catalog_mission(entries, catalog_path):
    left,right = st.columns([1,2])
    groups = list(dict.fromkeys(row["scenario"] for row in entries.values()))
    group = left.selectbox("Nhóm kịch bản",["Tất cả",*groups])
    choices = [key for key,row in entries.items() if group=="Tất cả" or row["scenario"]==group]
    selected = right.selectbox("Mẫu nhiệm vụ",choices,
                               format_func=lambda key:entries[key].get("title",entries[key]["scenario"]),
                               help="Tìm theo tình huống như pin, gió hoặc lỗi cảm biến.")
    sample = entries[selected]
    directory = catalog_path.parent.resolve()
    battery_path = (directory/sample["battery_file"]).resolve()
    if not battery_path.is_relative_to(directory):
        raise ValueError("Đường dẫn hồ sơ pin nằm ngoài thư mục danh mục.")
    mission = sample["mission"]
    battery = yaml.safe_load(battery_path.read_bytes())
    if not isinstance(battery,dict):
        raise ValueError("Hồ sơ pin mẫu phải chứa một đối tượng YAML.")
    with st.expander("Xem thông số và tải YAML của mẫu"):
        st.caption(f"Pin đi kèm {battery['remaining_percent']:g}% · Dung lượng thiết kế "
                   f"{battery['design_capacity_wh']:g} Wh · Dự trữ {mission['reserve_percent']:g}% · "
                   f"Thời hạn {mission['max_duration_s']:g} giây · Cao {mission['altitude_m']:g} m · "
                   f"Tốc độ {mission['speed_m_s']:g} m/s")
        mission_yaml = yaml.safe_dump(mission,allow_unicode=True,sort_keys=False)
        if sample.get("title"):
            mission_yaml = f"# {sample['title']}\n{mission_yaml}"
        st.code(mission_yaml,language="yaml")
        a,b = st.columns(2)
        a.download_button("Tải YAML nhiệm vụ",mission_yaml,Path(sample["mission_file"]).name,
                          mime="text/yaml",on_click="ignore")
        b.download_button("Tải YAML hồ sơ pin",yaml.safe_dump(battery,allow_unicode=True,sort_keys=False),
                          battery_path.name,mime="text/yaml",on_click="ignore")
    return mission,battery


def show_runtime(root, scenario, layers, labels, mission_catalog):
    st.subheader("Thiết lập nhiệm vụ")
    st.caption("UAV bắt đầu khi chưa biết tổng số nạn nhân. Quyết định dừng tìm kiếm dựa trên vùng quét, giới hạn thời gian và khả năng quay về.")
    cfg,catalog,mission,battery = mission_defaults(root)
    map_id = scenario["map_id"]
    mission.update(mission_id=f"MISSION-{map_id}",
                   search_area_xyxy=[0,0,scenario["width"]-1,scenario["height"]-1])
    entries = {}
    if mission_catalog is not None:
        try:
            entries = read_mission_catalog(mission_catalog,mission_catalog.stat().st_mtime_ns)
        except (OSError,ValueError,TypeError,KeyError,yaml.YAMLError):
            st.warning("Chưa đọc được thư viện mẫu. Bạn vẫn có thể thiết lập nhanh hoặc tải YAML riêng.")
    sources = ["Mẫu có sẵn","Thiết lập nhanh","Tải YAML riêng"] if entries else ["Thiết lập nhanh","Tải YAML riêng"]
    source = st.radio("Nguồn cấu hình",sources,horizontal=True)
    mission_file = battery_file = None
    fixed_battery = source=="Mẫu có sẵn"
    manual = source=="Thiết lập nhanh"

    if source=="Mẫu có sẵn":
        try:
            mission,battery = select_catalog_mission(entries,mission_catalog)
        except (OSError,ValueError,TypeError,KeyError,yaml.YAMLError) as exc:
            st.error(f"Không mở được mẫu đã chọn. {exc}")
            return
        preset,overrides,initial_charge = mission["mission_id"],{},battery["remaining_percent"]
    elif source=="Tải YAML riêng":
        with st.expander("Nhập hoặc tải cấu hình YAML",expanded=True):
            left,right = st.columns(2)
            mission_file=left.file_uploader("Cấu hình nhiệm vụ YAML",type=["yaml","yml"],
                                            help="Cấu hình được áp dụng cho bản đồ đang chọn. Tệp có thể bỏ map_id.")
            battery_file=right.file_uploader("Hồ sơ pin YAML",type=["yaml","yml"])
            for col,label,name,content in [(left,"Tải cấu hình mẫu","mission.yaml",mission),
                                            (right,"Tải hồ sơ pin mẫu","battery.yaml",battery)]:
                col.download_button(label,yaml.safe_dump(content,allow_unicode=True,sort_keys=False),
                                    name,mime="text/yaml",on_click="ignore")
        if mission_file is None:
            st.info("Chọn một tệp YAML nhiệm vụ để bắt đầu.")
            return
        st.info(f"YAML sẽ chạy trên bản đồ đang chọn: {map_id}.")
        preset,overrides,initial_charge = "yaml",{},int(battery["remaining_percent"])
    else:
        preset = st.selectbox("Kịch bản thử nhanh",list(PRESETS),key=f"preset_{map_id}",
                              help="Chọn điều kiện có sẵn. Có thể chỉnh từng thông số bên dưới trước khi chạy.")
        overrides,initial_charge = PRESETS[preset]
    conditions = dict(DEFAULT_CONDITIONS,**mission.get("conditions",{}))
    conditions.update(overrides)
    form_key = f"{map_id}_{preset}"
    with st.form(f"mission_form_{form_key}"):
        if manual:
            a,b,c=st.columns(3)
            mode=a.selectbox("Chiến lược",["auto",*STRATEGIES],format_func=lambda item:
                             "Tự chọn theo độ khó" if item=="auto" else STRATEGIES[item])
            max_duration=b.number_input("Thời lượng tối đa (giây)",min_value=30,max_value=1800,value=900,step=30)
            reserve=c.number_input("Dự trữ pin (%)",min_value=1,max_value=90,value=20)
            st.caption("Vùng tìm kiếm · Toàn bản đồ (P1/P2).")
        if battery_file is None and not fixed_battery:
            available=st.slider("Mức pin lúc bắt đầu (%)",0,100,initial_charge,key=f"charge_{form_key}")
        if manual:
            with st.expander("Tinh chỉnh gió, động cơ và cảm biến",expanded=False):
                a,b,c=st.columns(3)
                conditions["wind_scale"]=a.number_input("Hệ số gió bản đồ",0.,3.,conditions["wind_scale"],.1,key=f"wind_{form_key}")
                conditions["gust_m_s"]=b.number_input("Gió giật tăng thêm (m/s)",0.,12.,conditions["gust_m_s"],.5,key=f"gust_{form_key}")
                conditions["gust_at_s"]=c.number_input("Gió giật bắt đầu (giây)",0.,3600.,conditions["gust_at_s"],5.,key=f"gust_at_{form_key}")
                a,b,c=st.columns(3)
                conditions["gust_duration_s"]=a.number_input("Gió giật kéo dài (giây)",0.,3600.,conditions["gust_duration_s"],5.,key=f"gust_duration_{form_key}")
                max_wind=b.number_input("Giới hạn gió (m/s)",0.,10.,float(mission["weather"]["max_wind_m_s"]),.1,key=f"wind_limit_{form_key}")
                conditions["max_instability"]=c.number_input("Ngưỡng mất ổn định",.15,2.,conditions["max_instability"],.05,key=f"instability_{form_key}")
                a,b,c=st.columns(3)
                conditions["motor_start_c"]=a.number_input("Nhiệt động cơ ban đầu (°C)",-20.,130.,conditions["motor_start_c"],1.,key=f"motor_{form_key}")
                conditions["motor_limit_c"]=b.number_input("Ngưỡng nhiệt động cơ (°C)",40.,110.,conditions["motor_limit_c"],1.,key=f"motor_limit_{form_key}")
                conditions["motor_load"]=c.number_input("Hệ số tải nhiệt động cơ",.25,3.,conditions["motor_load"],.1,key=f"motor_load_{form_key}")
                a,b=st.columns(2)
                conditions["detection_probability"]=a.slider("Xác suất phát hiện cơ sở",0.,1.,conditions["detection_probability"],.05,key=f"detection_{form_key}")
                conditions["seed"]=b.number_input("Seed thử nghiệm",0,2**31-1,conditions["seed"],key=f"seed_{form_key}")
            with st.expander("Chèn sự cố tại một mốc"):
                a,b=st.columns(2)
                fault=a.selectbox("Sự cố giả lập",["Không có",*sorted(INJECTABLE-{"NO_FLY"})],
                                  format_func=lambda code:code if code=="Không có" else f"{code} · {catalog[code]['cause']}")
                fault_at=b.number_input("Mốc kích hoạt sự cố (giây)",min_value=0,max_value=1800,value=45)
        submit=st.form_submit_button("Chạy nhiệm vụ mô phỏng",type="primary")
    if submit:
        st.session_state.pop("mission_result_v3",None)
        st.session_state.pop("mitigation_result",None)
        try:
            if manual:
                mission.update(search_mode=mode,max_duration_s=max_duration,reserve_percent=reserve,
                               conditions=conditions,
                               faults=[] if fault=="Không có" else [{"at_s":fault_at,"code":fault}])
                mission["weather"]["max_wind_m_s"]=max_wind
            if battery_file is None and not fixed_battery:
                battery["remaining_percent"]=available
            effective_mission=read_yaml(mission_file,mission)
            effective_battery=read_yaml(battery_file,battery)
            try:
                model=advice_model(root)
            except (OSError,ValueError,KeyError):
                model=None
            progress = st.empty()
            frames = 0
            def monitor(state):
                nonlocal frames
                frames += 1
                if frames == 1 or frames % 8 == 0 or state["phase"] in {"landed","abort"}:
                    progress.info(f"{PHASES[state['phase']]} · {state['time_s']:.1f} giây · pin {state['battery_wh']:.1f} Wh · {state['found_count']} nạn nhân phát hiện")
            with st.spinner("Đang kiểm tra trước bay và mô phỏng từng bước…"):
                try:
                    result=run_mission(effective_mission,effective_battery,scenario,layers,labels,cfg,catalog,model,
                                       on_observation=monitor)
                finally:
                    progress.empty()
            st.session_state["mission_result_v3"]=(map_id,result,effective_mission,effective_battery)
            start_playback(f"mission_{map_id}",autoplay=len(result["stages"])>1)
            st.toast("Đã tạo báo cáo nhiệm vụ.")
        except (ValueError,TypeError,KeyError,OSError,yaml.YAMLError) as exc:
            st.error(f"Không chạy được cấu hình. {exc}")
    active=st.session_state.get("mission_result_v3")
    if not active or active[0]!=map_id:
        return
    report=active[1]
    st.divider()
    st.subheader("Tổng quan nhiệm vụ")
    columns=st.columns(4)
    columns[0].metric("Trạng thái",STATUSES[report["status"]])
    columns[1].metric("Độ khó nhiệm vụ ước tính",report["difficulty"]["level"],
                      f"{report['difficulty']['score']:.0%}",delta_color="off",
                      help="Điểm trước chuyến bay dựa trên diện tích, địa hình, môi trường, vật cản, pin khả dụng và số UAV.")
    columns[2].metric("Nạn nhân phát hiện",f"{len(report['found'])}/{report['victim_count']}",
                      help="Tổng số nạn nhân dùng để chấm sau chuyến bay.")
    columns[3].metric("Pin còn lại",f"{report['energy_left_wh']:.1f} Wh")
    title=entries.get(report["mission_id"],{}).get("title","Cấu hình đã chạy")
    st.caption(f"{title} · {STRATEGIES[report['strategy']]} · {report['elapsed_s']:.1f} giây · Bao phủ {report['coverage']:.1%}")
    if report.get("search_stop_rule")=="unknown-victim-count":
        st.caption("Hoàn thành nhiệm vụ khi quét đủ P1/P2 và về trạm không có sự cố.")
    if report["incident"]:
        st.warning(f"Sự kiện chi phối kết quả: {report['incident']}.")
    if report.get("plan"):
        plan=report["plan"]
        st.caption(f"Dự kiến từ kế hoạch · {plan['projected_elapsed_s']:.0f} giây · {plan['projected_energy_wh']:.1f} Wh · Bao phủ {plan['projected_coverage']:.0%}")
    if report["pending_faults"]:
        st.caption(f"{len(report['pending_faults'])} sự cố theo lịch chưa xảy ra khi nhiệm vụ kết thúc.")

    x0,y0,x1,y1=report["search_area_xyxy"]
    st.caption(f"Vùng đã chạy ({x0}, {y0})–({x1}, {y1}) · Pin lúc bắt đầu {report['starting_battery_percent']:.0f}% · Seed {report['conditions']['seed']}")
    timing = report["timing"]
    st.caption(f"Tìm kiếm {timing['search_s']:.1f} giây · Quay về {timing['return_s']:.1f} giây · {report['detection_attempts']} cơ hội phát hiện")
    marks = st.columns(3)
    for col,label,key in zip(marks,("Phát hiện đầu tiên","Phát hiện cuối","Phát hiện đủ"),
                             ("first_detection_s","last_detection_s","all_detected_s")):
        value=timing[key]
        col.metric(label,"Chưa đạt" if value is None else f"{value:.1f} giây")
    show_operator_advice(report)
    show_playback(show_mission_replay,f"mission_{map_id}",report,layers,labels)
    show_event_log(report)

    alternate=mitigation(active[2],active[3],report)
    if alternate is not None:
        alt_mission,alt_battery,changes=alternate
        st.caption("Phương án thử · "+" · ".join(changes))
        if st.button("Thử phương án đề xuất",key=f"mitigation_{map_id}"):
            try:
                with st.spinner("Đang thử phương án trên cùng bản đồ và seed…"):
                    alternative=run_mission(alt_mission,alt_battery,scenario,layers,labels,cfg,catalog,advice_model(root))
                st.session_state["mitigation_result"]=(map_id,alternative)
            except (ValueError,OSError,KeyError) as exc:
                st.error(f"Không chạy được phương án. {exc}")
        compared=st.session_state.get("mitigation_result")
        if compared and compared[0]==map_id:
            st.dataframe([{"Lượt chạy":name,"Trạng thái":STATUSES[r["status"]],
                           "Nạn nhân":f"{len(r['found'])}/{r['victim_count']}",
                           "Thời lượng (giây)":r["elapsed_s"],"Pin còn lại (Wh)":r["energy_left_wh"]}
                          for name,r in (("Đã chạy",report),("Phương án thử",compared[1]))],
                         hide_index=True,row_height=44)
    a,b=st.columns(2)
    a.download_button("Tải báo cáo JSON",json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),
                      f"{map_id}_mission.json",mime="application/json",on_click="ignore")
    b.download_button("Tải nhật ký JSONL","".join(json.dumps(e,ensure_ascii=False,allow_nan=False)+"\n" for e in report["events"]),
                      f"{map_id}_events.jsonl",mime="application/x-ndjson",on_click="ignore")

def show_operator_advice(report: dict) -> None:
    """Present the decision, actual outcome and next operator actions."""
    review=report["postflight_review"]
    st.subheader("Gợi ý AI và bước xử lý tiếp theo")
    with st.container(border=True):
        st.markdown(f"**Đề xuất · {review['decision']}**")
        st.write(f"**UAV đã làm gì?** {STATUSES[report['status']]}. Phát hiện "
                 f"{len(report['found'])}/{report['victim_count']} nạn nhân sau {report['elapsed_s']:.1f} giây.")
        peak=review["ai_peak_level"]
        if peak:
            peak_time=review.get("ai_peak_time_s")
            time_text=f" ở mốc {peak_time:.1f} giây" if peak_time is not None else ""
            st.caption(f"AI phân hạng trạng thái cao nhất là {RISK[peak].lower()}{time_text}. "
                       "Lý do và hành động dưới đây dựa trên số đo và nhật ký.")
        else:
            st.caption("Lượt này không có phân hạng AI. Hướng xử lý dựa trên số đo và nhật ký mô phỏng.")
        for item in review["items"]:
            if item.get("title"):
                st.markdown(f"**{item['title']}**")
            st.write(f"**Vì sao?** {item['condition']}")
            st.write(f"**Nên làm gì?** {item['action']}")


def mission_route_figure(report, layers, labels, index, *, show_coverage=False):
    """Draw the executed path, optionally with the final P1/P2 sweep."""
    stages=report["stages"][:index+1]
    state=stages[-1]
    points=np.asarray([step["position_xy"] for step in stages])
    segments=np.stack((points[:-1],points[1:]),axis=1)
    moved=np.any(points[:-1]!=points[1:],axis=1)
    phases=np.asarray([step["phase"] for step in stages[1:]],dtype=str)[moved]
    segments=segments[moved]
    fig,ax=plt.subplots(figsize=(7,5.7),layout="constrained")
    terrain_colors=["#f4b6b6","#f9d8a7","#d9ead3","#293a40"]
    background=np.where(layers["blocked"],4,layers["priority"])
    ax.imshow(background,cmap=ListedColormap(terrain_colors),vmin=1,vmax=4,interpolation="nearest")
    handles=[Patch(facecolor=color,label=name) for color,name in zip(terrain_colors,("P1","P2","P3","Vật cản"))]
    scanned_cells=report.get("scanned_cells_xy",())
    if show_coverage and scanned_cells:
        x,y=np.asarray(scanned_cells).T
        covered=np.zeros_like(background,dtype=bool)
        covered[y,x]=True
        ax.imshow(np.ma.masked_where(~covered,covered),cmap=ListedColormap(["#50a99a"]),
                  vmin=0,vmax=1,alpha=.5,interpolation="nearest")
        handles.append(Patch(facecolor="#50a99a",label="Vùng P1/P2 đã quét"))
    x0,y0,x1,y1=report["search_area_xyxy"]
    ax.add_patch(Rectangle((x0-.5,y0-.5),x1-x0+1,y1-y0+1,
                           fill=False,edgecolor="#43566e",lw=1.4,ls=":"))
    handles.append(Line2D([],[],color="#43566e",ls=":",label="Vùng nhiệm vụ"))
    for phase,color,style,label in (
        ("search","#1b409c","solid","Đã bay tìm kiếm"),
        ("return","#7c2589","dashed","Đã bay về"),
    ):
        path=segments[phases==phase]
        if not len(path):
            continue
        ax.add_collection(LineCollection(path,colors=color,linestyles=style,linewidths=2,zorder=3))
        arrows=path[::max(1,len(path)//9)]
        starts=arrows[:,0]
        delta=arrows[:,1]-starts
        ax.quiver(*starts.T,*delta.T,color=color,angles="xy",scale_units="xy",scale=.85,
                  width=.008,zorder=4)
        handles.append(Line2D([],[],color=color,ls=style,label=label))
    handles.append(ax.scatter(*points[0],marker="s",c="#ffd34f",edgecolors="#253a4a",s=135,
                              label="Trạm xuất phát",zorder=5))
    found_ids={victim_id for hit in report["detections"] if hit["total"]<=state["found_count"]
               for victim_id in hit["victim_ids"]}
    detected=[(v["x"],v["y"]) for v in labels["victims"] if v["id"] in found_ids]
    if detected:
        handles.append(ax.scatter(*np.asarray(detected).T,marker="*",s=120,c="#c43225",
                                  edgecolors="white",label="Nạn nhân đã phát hiện",zorder=6))
    handles.append(ax.scatter(*points[-1],marker="^",c="#087e73",edgecolors="white",s=70,
                              label="Vị trí UAV",zorder=7))
    ax.set(xlabel="x (ô lưới)",ylabel="y (ô lưới)")
    ax.legend(handles=handles,loc="upper center",bbox_to_anchor=(.5,-.10),ncol=3,
              fontsize=8,frameon=False)
    return fig


def show_mission_replay(replay_key: str, report: dict, layers: dict, labels: dict) -> None:
    """Render the observed mission path and telemetry for a replay frame."""
    timeline=report["stages"]
    end=len(timeline)-1
    st.subheader("Đường bay thực tế trong mô phỏng")
    i,previous_step=playback_position(replay_key,end)
    if not end:
        st.info("UAV chưa di chuyển trong lượt mô phỏng này.")
    state=timeline[i]
    x,y=state["position_xy"]
    chart,details=st.columns([3,2])
    fig=mission_route_figure(report,layers,labels,i)
    try:
        chart.pyplot(fig,width="stretch")
    finally:
        plt.close(fig)
    with details:
        st.markdown(f"**Bước {i+1}/{len(timeline)} · {PHASES[state['phase']]}**")
        st.caption(f"{state['time_s']:.3f} giây · Ô ({x}, {y}) · Đã bay {state['distance_m']:.1f} m")
        c=st.columns(2)
        c[0].metric("Pin còn lại",f"{state['battery_wh']:.1f} Wh")
        c[1].metric("Đã phát hiện",f"{state['found_count']}/{report['victim_count']}")
        st.caption(f"GPS {state['packet']['gps_quality']:.0%} · Liên lạc {state['link_quality']:.0%} · "
                   f"Gió {state['packet']['wind_m_s']:.2f} m/s · Mất ổn định {state['wind_instability']:.2f}")
        st.caption(f"Nhiệt động cơ {state['motor_temperature_c']:.1f} °C · Nhiệt pin {state['battery_temperature_c']:.1f} °C")
        events=report["events"]
        def event_count(step):
            return step.get("event_count",sum(event["at_s"]<=step["time_s"] for event in events))

        recent=[e for e in events[event_count(timeline[previous_step]) if previous_step>=0 else 0:event_count(state)]
                if e["event_code"] not in {"RECOMMENDATION","MISSION_END"}]
        for event in recent:
            st.markdown(f"**{event['event_code']}** · {event['description']}")
    st.subheader("Khuyến nghị tại mốc đang xem")
    if state["alert_level"]:
        st.caption(f"AI {RISK[state['ai_level']]} · Theo ngưỡng {RISK[state['rule_level']]} · Mức cảnh báo {RISK[state['alert_level']]}")
    elif not report["model_used"]:
        st.info("Chưa nạp được mô hình AI. Mốc này dùng quy tắc nhiệm vụ.")
    if state["recommendations"]:
        for item in state["recommendations"]:
            st.markdown(f"**{item['condition']}**")
            st.write(f"**Nên làm gì?** {item['action']}")
    else:
        st.caption("Chưa có khuyến nghị mới tại mốc này.")


def show_event_log(report):
    st.subheader("Nhật ký sự kiện")
    filters=st.columns(2)
    keyword=filters[0].text_input("Tìm theo mã hoặc nội dung sự kiện").strip().casefold()
    severity=filters[1].selectbox("Mức độ sự kiện",["Tất cả",*SEVERITIES.values()])
    rows=[{"Giây":event["at_s"],"Mã":event["event_code"],"Mức độ":SEVERITIES[event["severity"]],
           "Mô tả":event["description"],"Xử lý":event["action"],"Kết quả":event["result"]} for event in report["events"]
          if (severity=="Tất cả" or severity==SEVERITIES[event["severity"]])
          and keyword in (event["event_code"]+" "+event["description"]).casefold()]
    if rows:
        st.caption(f"{len(rows)} / {len(report['events'])} sự kiện. Bấm tiêu đề cột để sắp xếp.")
        st.dataframe(rows,hide_index=True,width="stretch",row_height=52,
                     column_config={"Giây":st.column_config.NumberColumn(pinned=True,format="%.1f"),
                                    "Mã":st.column_config.TextColumn(pinned=True,width="medium"),
                                    "Mức độ":st.column_config.TextColumn(width="small"),
                                    "Mô tả":st.column_config.TextColumn(width="large")})
    else:
        st.info("Không có sự kiện khớp bộ lọc.")
