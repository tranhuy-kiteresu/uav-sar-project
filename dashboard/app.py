"""Explore the selected SAR corpus map and its simulated operations."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "dashboard"))

import altair as alt
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
import numpy as np
import streamlit as st

from mission_panel import STATUSES, mission_route_figure, show_runtime
from replay_controls import show_playback, playback_position
from uav_sar.experiments.corpus_analysis import STRATEGIES, route_trace, trial
from uav_sar.experiments.mission_io import mission_defaults
from uav_sar.experiments.mission_runtime import run_mission
from uav_sar.utils.config import load_config


SECTIONS = {
    "overview": ("Tổng quan", "Xem bản đồ SAR, điểm xuất phát, phân vùng ưu tiên và dữ liệu gốc."),
    "mission": ("Nhiệm vụ tự động", "Thiết lập điều kiện bay, theo dõi kết quả và xem nhật ký."),
    "flight": ("Khám phá chuyến bay", "Phát lại quỹ đạo để xem vị trí UAV, vùng quét và pin theo từng bước."),
    "compare": ("Đối chiếu chiến lược", "So sánh ba cách tìm kiếm trên cùng bản đồ và ngân sách."),
}
DEFAULT_SECTION = "mission"
DIFFICULTIES = {"easy": "Dễ", "medium": "Trung bình", "hard": "Khó"}
SPLITS = {"train": "Huấn luyện", "validation": "Xác thực", "test": "Kiểm thử"}


@st.cache_data(show_spinner=False)
def read_overview_benchmark(
    summary_path: Path, modified_ns: int, manifest_path: Path, manifest_modified_ns: int,
) -> dict:
    """Read the completed benchmark and verify it matches the current corpus."""
    report=json.loads(summary_path.read_text(encoding="utf-8"))
    fingerprint=hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    if report["corpus_manifest_sha256"]!=fingerprint:
        raise ValueError("The benchmark belongs to another corpus.")
    return report


def show_overview_benchmark(outputs: dict[str, Path], manifest: Path, expected_count: int) -> dict | None:
    """Show fixed-configuration results across all difficulty groups."""
    st.subheader("Kết quả tìm kiếm theo độ khó")
    profiles={label:path for label,path in outputs.items() if (path/"summary.json").is_file()}
    if not profiles:
        st.info("Chưa có kết quả thống kê cho toàn bộ bộ bản đồ.")
        return
    label=st.radio("Cấu hình thống kê",list(profiles),horizontal=True) if len(profiles)>1 else next(iter(profiles))
    output=profiles[label]
    summary_path=output/"summary.json"
    try:
        report=read_overview_benchmark(summary_path,summary_path.stat().st_mtime_ns,
                                       manifest,manifest.stat().st_mtime_ns)
        if report.get("search_stop_rule")!="unknown-victim-count":
            raise ValueError("The benchmark used a different stop rule.")
        groups=report["by_difficulty"]
        if report["maps"]!=expected_count or sum(groups[key]["maps"] for key in DIFFICULTIES)!=expected_count:
            raise ValueError("The benchmark is incomplete.")
    except FileNotFoundError:
        st.info("Chưa có kết quả thống kê cho toàn bộ bộ bản đồ.")
        return
    except (OSError,ValueError,KeyError,TypeError):
        st.warning("Kết quả thống kê chưa khớp với bộ bản đồ đang dùng.")
        return

    def minutes(value):
        if value is None:
            return "Chưa đạt"
        return f"{value/60:.2f}".replace(".",",")+" phút"

    st.caption(f"Phạm vi · Toàn bộ {expected_count:,} bản đồ · Một lượt mỗi bản đồ · "
               f"Mẫu {report['mission_title']}")
    st.caption("Mô phỏng chưa biết tổng số nạn nhân. Các cột tìm đủ dùng số nạn nhân thật để chấm sau chuyến bay.")
    rows=[]
    for key,label in DIFFICULTIES.items():
        row=groups[key]
        detected=f"{row['mean_detected']:.2f}".replace(".",",")
        rows.append({
            "Độ khó":label,
            "Số bản đồ":row["maps"],
            "Nạn nhân tìm thấy TB":f"{detected} / {row['mean_targets']:g}",
            "Tìm đủ":row["all_detected"],
            "Tìm đủ và về trạm":f"{row['completed']}/{row['maps']} ({row['completed']/row['maps']:.1%})",
            "TB đến khi tìm đủ":minutes(row["mean_all_detected_s"]),
            "TB đến khi tìm đủ và về trạm":minutes(row["mean_completed_s"]),
        })
    st.dataframe(rows,hide_index=True,width="stretch",row_height=46,
                 column_config={"Độ khó":st.column_config.TextColumn(pinned=True)})
    st.caption("Số nạn nhân trung bình tính trên mọi lượt. Thời gian tìm đủ chỉ tính trên các lượt đã phát hiện đủ. "
               "Thời gian về trạm trong bảng chỉ tính trên các lượt tìm đủ rồi về trạm.")
    with st.expander("Cách chạy và dữ liệu từng bản đồ"):
        mission,battery=report["mission"],report["battery"]
        st.write(f"Mọi lượt dùng cùng giới hạn {mission['max_duration_s']:g} giây, "
                 f"pin thiết kế {battery['design_capacity_wh']:g} Wh, pin ban đầu {battery['remaining_percent']:g}% "
                 f"và mức dự trữ {mission['reserve_percent']:g}%. "
                 "Bộ lọc bên dưới chỉ áp dụng cho bản đồ đang xem.")
        st.caption("Kết quả lấy từ một lần mô phỏng cho mỗi bản đồ với cùng cấu hình và seed. "
                   "Mô hình khuyến nghị AI không tham gia điều khiển chuyến bay trong phép đo này.")
        details=output/"runs.csv"
        if details.is_file():
            st.download_button("Tải kết quả từng bản đồ (CSV)",details.read_bytes(),
                               "ket_qua_mo_phong_sar.csv",mime="text/csv",on_click="ignore")
    return report


def show_target_benchmark(output: Path, corpus_manifest: Path, target: int) -> None:
    """Display the test-set milestone benchmark and the matched time comparisons."""
    with st.expander(f"Benchmark mục 24 · Mốc {target} nạn nhân"):
        try:
            protocol_path=output/"manifest.json"
            protocol=read_overview_benchmark(protocol_path,protocol_path.stat().st_mtime_ns,
                                             corpus_manifest,corpus_manifest.stat().st_mtime_ns)
            summary=json.loads((output/"summary.json").read_bytes())
            if (protocol["target"]!=target or summary["target"]!=target
                    or protocol["search_stop_rule"]!="unknown-victim-count"
                    or summary["runs"]!=protocol["expected_runs"]):
                raise ValueError("Invalid benchmark protocol or incomplete results.")
        except FileNotFoundError:
            st.info("Chưa có kết quả cho benchmark mốc phát hiện.")
            return
        except (OSError,ValueError,KeyError,TypeError):
            st.warning("Kết quả benchmark chưa khớp với cấu hình hoặc bộ bản đồ.")
            return
        st.caption(f"{summary['maps']} bản đồ kiểm thử · {summary['runs']} lượt mô phỏng · "
                   f"Pin {protocol['battery']['design_capacity_wh']:g} Wh · "
                   f"Giới hạn {protocol['mission']['max_duration_s']/60:g} phút · "
                   f"Seed {protocol['sensor_seed']}. Mốc phát hiện chỉ dùng để chấm.")
        def time_text(value):
            return "Chưa đạt" if value is None else f"{value/60:.2f}".replace(".",",")+" phút"

        rows=[]
        for key,group in summary["by_strategy"].items():
            total=group["maps"]
            rows.append({
                "Chiến lược":STRATEGIES[key],
                f"Đạt mốc {target}":f"{group['reached']}/{total} ({group['reached']/total:.1%})",
                "TB đến mốc":time_text(group["mean_time_at_target_s"]),
                "Tìm đủ và về trạm":f"{group['all_found_and_returned']}/{total}",
                "TB tìm đủ và về trạm":time_text(group["mean_full_return_s"]),
            })
        st.dataframe(rows,hide_index=True,width="stretch")
        st.caption("Thời gian trung bình chỉ tính trên các lượt đạt chỉ tiêu tương ứng.")
        st.markdown("**So thời gian trên cùng bản đồ**")
        pairs=[]
        for item in summary["paired"]:
            difference=item["mean_delta_s"]
            interval=item.get("interval_95_s")
            pairs.append({
                "Chiến lược thử":STRATEGIES[item["challenger"]],
                "Đối chứng":STRATEGIES[item["baseline"]],
                "Cả hai đạt mốc":item["both"],
                "Chênh lệch TB (giây)":f"{difference:+.1f}" if difference is not None else "Chưa có cặp",
                "Khoảng 95% (giây)":f"{interval[0]:+.1f} đến {interval[1]:+.1f}" if interval else "—",
            })
        st.dataframe(pairs,hide_index=True,width="stretch")
        st.caption("Chênh lệch âm nghĩa là chiến lược thử đạt mốc sớm hơn. "
                   "So sánh chỉ dùng các bản đồ mà cả hai chiến lược đều đạt mốc.")
        details=output/"runs.csv"
        if details.is_file():
            st.download_button("Tải kết quả benchmark mục 24 (CSV)",details.read_bytes(),
                               f"benchmark_moc_{target}.csv",mime="text/csv",on_click="ignore")


@st.cache_data(show_spinner=False,max_entries=24)
def simulate_overview_routes(
    scenario: dict, layers: dict, labels: dict, cfg: dict, failures: dict, mission: dict, battery: dict,
) -> dict:
    """Run each planning strategy under the same sensor and operating conditions."""
    return {strategy:run_mission(dict(mission,search_mode=strategy),battery,scenario,layers,labels,cfg,failures)
            for strategy in STRATEGIES}


def show_environment_layers(layers: dict) -> None:
    """Render environment layers from the selected map without target annotations."""
    fields=(
        ("wind_speed_m_s","Gió (m/s)","YlGnBu"),
        ("turbulence","Nhiễu động","Purples"),
        ("temperature_c","Nhiệt độ (°C)","coolwarm"),
        ("visibility","Tầm nhìn","Greys_r"),
        ("occlusion","Che khuất","Oranges"),
        ("gps_quality","Chất lượng GPS","cividis"),
        ("link_quality","Chất lượng liên lạc","cividis"),
        ("elevation_m","Độ cao địa hình (m)","terrain"),
        ("slope_deg","Độ dốc (°)","magma"),
    )
    fig,axes=plt.subplots(3,3,figsize=(8,7),layout="constrained")
    try:
        for ax,(field,label,cmap) in zip(axes.flat,fields):
            im=ax.imshow(layers[field],cmap=cmap,interpolation="nearest")
            ax.set_title(label,fontsize=9)
            ax.set_axis_off()
            fig.colorbar(im,ax=ax,shrink=.8)
        st.pyplot(fig,width="stretch")
    finally:
        plt.close(fig)


def show_overview(
    entry: dict, folder: Path, scenario: dict, layers: dict, labels: dict, benchmark_report: dict | None,
) -> None:
    """Display actual simulated routes and environmental data for the selected map."""
    cols=st.columns(3)
    cols[0].metric("Độ khó môi trường",DIFFICULTIES[entry["difficulty"]])
    cols[1].metric("Số vật cản",entry["obstacles"])
    x,y=entry["base_xy"]
    cols[2].metric("Trạm xuất phát (x, y)",f"({x}, {y})")
    st.subheader("Bản đồ quét theo chiến lược")
    cfg,failures,mission,battery=mission_defaults(ROOT)
    if benchmark_report:
        mission,battery=benchmark_report["mission"],benchmark_report["battery"]
    else:
        st.caption("Dùng cấu hình mô phỏng mặc định dự án.")
    st.caption(f"Cùng bản đồ, pin {battery['design_capacity_wh']:g} Wh, "
               f"giới hạn {mission['max_duration_s']/60:g} phút và dự trữ {mission['reserve_percent']:g}%. "
               "Dấu sao chỉ các nạn nhân mà cảm biến mô phỏng đã phát hiện.")
    with st.spinner("Đang mô phỏng ba chiến lược trên bản đồ đã chọn…"):
        routes=simulate_overview_routes(scenario,layers,labels,cfg,failures,mission,battery)
    st.dataframe([
        {"Chiến lược":STRATEGIES[key],"Phát hiện":f"{len(run['found'])}/{run['victim_count']}",
         "Vùng P1/P2 đã quét":f"{run['coverage']:.1%}","Thời gian (giây)":round(run["elapsed_s"],1),
         "Kết quả":STATUSES[run["status"]]}
        for key,run in routes.items()
    ],hide_index=True,width="stretch",row_height=42)

    strategy=st.radio("Xem đường bay của chiến lược",list(STRATEGIES),format_func=STRATEGIES.__getitem__,
                      horizontal=True,key="sar_overview_route")
    run=routes[strategy]
    map_col,flight=st.columns([3,2])
    fig=mission_route_figure(run,layers,labels,len(run["stages"])-1,show_coverage=True)
    try:
        map_col.pyplot(fig,width="stretch")
    finally:
        plt.close(fig)
    with flight:
        heading=STRATEGIES[strategy].replace("*",r"\*")
        st.markdown(f"**{heading}**")
        st.write(f"**{STATUSES[run['status']]}**")
        st.metric("Nạn nhân phát hiện",f"{len(run['found'])}/{run['victim_count']}")
        st.metric("Quãng đường đã bay",f"{run['distance_m']:.0f} m")
        st.metric("Pin còn lại",f"{run['energy_left_wh']:.1f} Wh")
        if run["incident"]:
            incident=next((e for e in reversed(run["events"]) if e["event_code"]==run["incident"]),None)
            if incident:
                st.caption(f"{incident['description']} · Mốc {incident['at_s']:.1f} giây")
    if st.toggle("Hiện lớp môi trường",key="sar_overview_environment"):
        show_environment_layers(layers)
    with st.expander("Tải dữ liệu của bản đồ"):
        files = (
            ("map.png","Tải ảnh gốc có nhãn và đường tham chiếu","image/png"),
            ("scenario.json","Tải thông tin bản đồ","application/json"),
            ("layers.npz","Tải các lớp môi trường","application/octet-stream"),
            ("labels.json","Tải nhãn và quỹ đạo","application/json"),
        )
        columns = st.columns(2)
        for i,(name,label,mime) in enumerate(files):
            path=folder/name
            if path.is_file():
                columns[i%2].download_button(label,path.read_bytes(),f"{entry['map_id']}_{name}",
                                             mime=mime,on_click="ignore",width="stretch")


def route_plot(scenario, route, layers, index, covered, scanned_victims):
    points = np.asarray(route["points_xy"])
    boundary = route["search_end_index"]
    fig, ax = plt.subplots(figsize=(6.6,5.3),layout="constrained")
    colors = ["#f4b6b6","#f9d8a7","#d9ead3","#293a40"]
    background = np.where(layers["blocked"],4,layers["priority"])
    ax.imshow(background,cmap=ListedColormap(colors),vmin=1,vmax=4,interpolation="nearest")
    ax.imshow(np.ma.masked_where(~covered,covered),cmap=ListedColormap(["#50a99a"]),
              vmin=0,vmax=1,alpha=.58,interpolation="nearest")
    ax.plot(*points[index:].T,color="#485f68",alpha=.55,lw=1,label="Đường còn lại")
    segments = (
        (points[:min(index,boundary)+1],"#142c85","-","Đường tìm kiếm đã bay"),
        (points[boundary:index+1],"#802a87","--","Đường về đã bay"),
    )
    for segment,color,style,label in segments:
        if len(segment)<2:
            continue
        ax.plot(*segment.T,color=color,ls=style,lw=1.8,label=label)
        spacing = max(5,len(segment)//14)
        a,b = segment[:-1:spacing],segment[1::spacing]
        delta = b-a
        ax.quiver(*a.T,*delta.T,color=color,angles="xy",scale_units="xy",scale=.7,width=.008,zorder=4)
    ax.scatter(*scenario["base_xy"],marker="s",c="#ffd700",edgecolors="#253a4a",label="Trạm",zorder=5)
    if scanned_victims:
        ax.scatter(*np.asarray(scanned_victims).T,marker="*",s=87,c="#ec381e",
                   edgecolors="white",label="Nạn nhân trong vùng quét",zorder=6)
    ax.scatter(*points[index],marker="^",c="#118577",edgecolors="white",s=84,label="UAV",zorder=7)
    ax.set(xlabel="x (ô lưới)",ylabel="y (ô lưới)")
    handles,_ = ax.get_legend_handles_labels()
    region_legend = [Patch(facecolor=c,label=label) for c,label in zip(colors,("P1","P2","P3","Vật cản"))]
    region_legend.append(Patch(facecolor="#50a99a",label="Đã quét"))
    ax.legend(handles=region_legend+handles,loc="upper center",bbox_to_anchor=(.5,-.12),ncol=3,
              fontsize=8,frameon=False)
    return fig


def replay(scenario, labels, layers, cfg, trials):
    routes = {"Quỹ đạo tham chiếu":labels["reference_route"]}
    routes.update({STRATEGIES[key]:route for key,route in trials.items()})
    route_name = st.selectbox("Quỹ đạo để phát lại",list(routes),key=f"route_{scenario['map_id']}")
    route = routes[route_name]
    if route_name == "Quỹ đạo tham chiếu":
        st.caption("Quỹ đạo tham chiếu dùng tọa độ thật của nạn nhân. UAV quét ở các điểm dừng đã ghi.")
    if not trials:
        st.caption("Chạy đối chiếu để mở thêm quỹ đạo của từng chiến lược.")
    trace, first_scan = route_trace(scenario,route,layers,cfg)
    replay_key=f"flight_{scenario['map_id']}_{route_name}"
    show_playback(show_flight_frame,replay_key,scenario,labels,layers,cfg,route,trace,first_scan)


def show_flight_frame(
    replay_key: str, scenario: dict, labels: dict, layers: dict, cfg: dict,
    route: dict, trace: np.ndarray, first_scan: np.ndarray,
) -> None:
    """Render the flight map and telemetry for the current replay frame."""
    boundary=route["search_end_index"]
    end=len(route["points_xy"])-1
    capacity = cfg["battery"]["capacity_wh"]
    targets = (~layers["blocked"]) & np.isin(layers["priority"],(1,2))
    index,_=playback_position(replay_key,end,return_index=boundary)
    if not end:
        st.info("UAV ở trạm xuất phát.")
    x,y = route["points_xy"][index]
    covered = (first_scan >= 0) & (first_scan <= index)
    hits = [(v["x"],v["y"]) for v in labels["victims"] if covered[v["y"],v["x"]]]
    pct = int((covered&targets).sum()) / max(1,int(targets.sum()))
    distance,time,energy = trace[index]
    phase = ("Ở trạm" if end==0 else "Đã về trạm" if index==end else
             "Quay về" if index>=boundary else "Tìm kiếm")
    cols = st.columns(4)
    cols[0].metric("Giai đoạn",phase)
    cols[1].metric("Thời gian",f"{time:.1f} / {trace[-1,1]:.1f} giây")
    cols[2].metric("Pin còn lại",f"{capacity-energy:.1f} Wh")
    cols[3].metric("Nạn nhân trong vùng quét",f"{len(hits)}/{len(labels['victims'])}")
    map_col,measurements = st.columns([3,2])
    with map_col:
        fig = route_plot(scenario,route,layers,index,covered,hits)
        st.pyplot(fig,width="stretch")
        plt.close(fig)
    with measurements:
        st.markdown("**Tiến độ tìm kiếm**")
        st.progress(pct,text=f"Độ bao phủ P1/P2 · {pct:.1%}")
        st.caption(f"Vị trí ({x}, {y}) · Đã bay {distance:.1f} m")
        st.markdown("**Môi trường tại UAV**")
        st.caption(f"Gió {layers['wind_speed_m_s'][y,x]:.2f} m/s · Nhiệt độ {layers['temperature_c'][y,x]:.1f} °C")
        st.caption(f"Tầm nhìn {layers['visibility'][y,x]:.0%} · GPS {layers['gps_quality'][y,x]:.0%} · Liên lạc {layers['link_quality'][y,x]:.0%}")
        st.line_chart(pd.DataFrame({"Thời gian (giây)":trace[:index+1,1],"Pin (Wh)":capacity-trace[:index+1,2]}),
                      x="Thời gian (giây)",y="Pin (Wh)",height=180)


STOP_REASONS = {
    "targets_exhausted": "Hết điểm quét",
    "return_reserve_triggered": "Giữ dự trữ pin",
    "return_time_budget_triggered": "Chạm giới hạn thời gian",
    "route_unreachable": "Không nối được điểm quét",
}


def comparison(scenario, labels, layers, cfg, trials):
    battery = cfg["battery"]
    reserve = battery["capacity_wh"]*battery["reserve_ratio"]
    limit = cfg["experiments"]["time_budget_s"]
    st.caption(f"Ba chiến lược dùng chung bản đồ, bán kính quét, giới hạn {limit:g} giây và {reserve:g} Wh pin dự trữ.")
    st.caption("Quét zíc-zắc đi theo hàng. Hai chiến lược còn lại quét P1 trước P2, rồi chọn theo khoảng cách hoặc khoảng cách có xét rủi ro.")
    if not trials:
        st.info("Bấm Chạy đối chiếu để tạo và phát lại ba đường bay trên bản đồ đang chọn.")
        return

    victims = labels["victims"]
    target = ~layers["blocked"] & np.isin(layers["priority"],(1,2))
    zones = [target & (layers["priority"]==i) for i in (1,2)]
    rows, curve = [], []
    for key,result in trials.items():
        name = STRATEGIES[key]
        covered = result["scanned"]
        trace, first = route_trace(scenario,result,layers,cfg)
        hits = [int(first[v["y"],v["x"]]) for v in victims if covered[v["y"],v["x"]]]
        landed_steps = result["points_xy"][1:]
        mean_risk = (float(np.mean([layers["traversal_risk"][y,x] for x,y in landed_steps]))
                     if landed_steps else None)
        rows.append({"Chiến lược":name,"Nạn nhân trong vùng quét":len(hits),
                     "Bao phủ P1/P2 (%)":100*result["coverage"],
                     **{f"Bao phủ P{i} (%)":100*int((covered&mask).sum())/max(1,int(mask.sum()))
                        for i,mask in enumerate(zones,1)},
                     "Thời gian (giây)":result["elapsed"],"Quãng đường (m)":result["distance"],
                     "Tiêu hao (Wh)":result["energy"],"Pin về trạm (Wh)":battery["capacity_wh"]-result["energy"],
                     "Rủi ro trung bình":mean_risk,"Lý do dừng quét":STOP_REASONS[result["stop_reason"]]})
        curve.extend({"Chiến lược":name,"Thời gian (giây)":float(trace[step,1]),
                      "Nạn nhân trong vùng quét":sum(hit<=step for hit in hits)}
                     for step in [0,*sorted(set(hits)),len(trace)-1])
    table = pd.DataFrame(rows).round(2)
    with st.expander("Lọc bảng và biểu đồ"):
        chosen = st.multiselect("Chiến lược hiển thị",list(STRATEGIES.values()),
                                 default=list(STRATEGIES.values()),key="compare_methods")
    table = table[table["Chiến lược"].isin(chosen)]
    if table.empty:
        st.info("Chọn ít nhất một chiến lược để xem kết quả.")
        return
    st.dataframe(table,hide_index=True,width="stretch",row_height=46,
                 column_config={"Chiến lược":st.column_config.TextColumn(pinned=True,width="large")})
    selected = st.selectbox("Chỉ số để so sánh",["Tiến độ tìm nạn nhân","Bao phủ P1/P2 (%)",
                                                "Thời gian (giây)","Tiêu hao (Wh)","Rủi ro trung bình"])
    if selected == "Tiến độ tìm nạn nhân":
        progress = pd.DataFrame(curve)
        chart = alt.Chart(progress[progress["Chiến lược"].isin(chosen)]).mark_line(interpolate="step-after",point=True).encode(
            x="Thời gian (giây):Q",y=alt.Y("Nạn nhân trong vùng quét:Q",scale=alt.Scale(domain=[0,len(victims)])),
            color="Chiến lược:N",tooltip=["Chiến lược","Thời gian (giây)","Nạn nhân trong vùng quét"])
    else:
        chart = alt.Chart(table).mark_bar().encode(
            x=alt.X(field=selected,type="quantitative"),y=alt.Y("Chiến lược:N",sort=list(STRATEGIES.values())),
            color=alt.Color("Chiến lược:N",legend=None),tooltip=["Chiến lược",selected])
    st.altair_chart(chart.properties(height=235),width="stretch")
    st.download_button("Tải kết quả đang hiển thị (CSV)",table.to_csv(index=False).encode("utf-8-sig"),
                       f"{scenario['map_id']}_doi_chieu.csv",mime="text/csv",on_click="ignore")
    st.caption("Các số liệu gồm đường quay về trạm. Nạn nhân được chấm theo vùng quét hình học. Rủi ro là chỉ số trung bình tại các ô đã bay. Mở Khám phá chuyến bay để phát lại từng đường.")


@st.cache_data(show_spinner=False)
def map_index(path: Path, modified_ns: int):
    """Read the manifest again after it changes on disk."""
    return json.loads(path.read_text(encoding="utf8"))["maps"]


def show_map_corpus(
    corpus: Path, section: str, mission_catalog: Path | None,
    benchmark: dict[str, Path] | None = None, target_benchmark: dict | None = None,
):
    manifest = corpus/"manifest.json"
    try:
        maps = map_index(manifest,manifest.stat().st_mtime_ns)
    except (OSError,ValueError,KeyError):
        st.info("Chưa mở được bộ bản đồ SAR. Kiểm tra thư mục bản đồ trong cấu hình.")
        return
    title, description = SECTIONS[section]
    st.title(title)
    st.caption(description)
    benchmark_report=None
    if section=="overview":
        if benchmark is not None:
            benchmark_report=show_overview_benchmark(benchmark,manifest,len(maps))
        if target_benchmark:
            show_target_benchmark(ROOT/target_benchmark["output"],manifest,target_benchmark["target"])
    with st.container(key="sar_workspace",border=True):
        selection = st.container()
        with st.expander("Bộ lọc nâng cao"):
            col_a,col_b = st.columns(2)
            difficulty = col_a.selectbox("Độ khó môi trường",["Tất cả",*DIFFICULTIES.values()])
            split = col_b.selectbox("Tập dữ liệu",["Tất cả",*SPLITS.values()],
                                    help="Vai trò của bản đồ trong nghiên cứu. Mọi tập đều chạy được mô phỏng.")
        choices = {m["map_id"]:m for m in maps
                   if difficulty in ("Tất cả",DIFFICULTIES[m["difficulty"]])
                   and split in ("Tất cả",SPLITS[m["split"]])}
        with selection:
            if not choices:
                st.info("Không có bản đồ phù hợp. Hãy đổi lựa chọn trong Bộ lọc nâng cao.")
                return
            map_id = st.selectbox("Mã bản đồ SAR",list(choices),key="sar_map_id",
                                  help="Nhập mã, chẳng hạn SAR-0003, để tìm nhanh.")
            entry = choices[map_id]
            st.caption(f"{DIFFICULTIES[entry['difficulty']]} · {entry['obstacles']} vật cản · "
                       f"{len(choices):,} / {len(maps):,} bản đồ trong bộ lọc")

    folder = (corpus/entry["path"]).resolve()
    if not folder.is_relative_to(corpus.resolve()):
        st.error("Đường dẫn bản đồ trong danh mục không hợp lệ.")
        return
    try:
        scenario = json.loads((folder/"scenario.json").read_text(encoding="utf8"))
        labels = json.loads((folder/"labels.json").read_text(encoding="utf8"))
        with np.load(folder/"layers.npz",allow_pickle=False) as arrays:
            layers = dict(arrays)
    except (OSError,ValueError):
        st.error(f"Bản đồ {map_id} thiếu tệp hoặc không đọc được.")
        return

    if section=="overview":
        show_overview(entry,folder,scenario,layers,labels,benchmark_report)
        return
    cfg = load_config("uav_params.yaml","assignment.yaml")
    if section=="mission":
        show_runtime(ROOT,scenario,layers,labels,mission_catalog)
        return
    if section=="compare" and st.button("Chạy đối chiếu",type="primary",key="sar_run_comparison"):
        with st.spinner("Đang mô phỏng ba đường bay và kiểm tra đường về…"):
            results = {key:trial(scenario,layers,cfg,key) for key in STRATEGIES}
            st.session_state["sar_trials_v2"] = (map_id,results)
        st.toast("Đã tạo kết quả đối chiếu.")
    current = st.session_state.get("sar_trials_v2")
    trials = current[1] if current and current[0]==map_id else {}
    if section=="compare":
        comparison(scenario,labels,layers,cfg,trials)
    else:
        replay(scenario,labels,layers,cfg,trials)


def set_section() -> None:
    """Synchronize the URL with the dashboard navigation."""
    st.query_params["section"] = st.session_state["section"]


def main():
    st.set_page_config(page_title="Bộ bản đồ UAV SAR",layout="wide")
    style = (ROOT/"dashboard/sar_dashboard.css").read_text(encoding="utf8")
    st.html(f"<style>{style}</style>")
    requested = st.query_params.get("section")
    if requested is not None and requested not in SECTIONS:
        st.query_params["section"] = DEFAULT_SECTION
        st.session_state["section"] = DEFAULT_SECTION
    elif st.session_state.get("section") not in SECTIONS:
        st.session_state["section"] = requested or DEFAULT_SECTION
    with st.container(key="sar_menu"):
        section = st.radio("Điều hướng",list(SECTIONS),format_func=lambda key:SECTIONS[key][0],
                           key="section",on_change=set_section,horizontal=True,
                           label_visibility="collapsed",width="stretch")
    cfg = load_config("experiments.yaml")
    experiments = cfg["experiments"]
    catalog_path = experiments.get("mission_catalog")
    benchmark = experiments.get("overview_benchmark")
    outputs = {}
    if benchmark:
        if extended := benchmark.get("extended"):
            outputs["Pin và thời gian mở rộng"] = ROOT/extended["output"]
        outputs["Cấu hình chuẩn"] = ROOT/benchmark["output"]
    show_map_corpus(ROOT/experiments["map_corpus"],section,ROOT/catalog_path if catalog_path else None,
                    outputs,experiments.get("target_benchmark"))


if __name__ == "__main__":
    main()

