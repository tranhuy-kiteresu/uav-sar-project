"""Browse the SAR map corpus and saved flights."""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "dashboard"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import altair as alt
import pandas as pd
import streamlit as st
from uav_sar.experiments.compare import catalog_runs, compare_two_runs
from uav_sar.experiments.run_store import read_run
from uav_sar.utils.config import load_config
from uav_sar.visualization.replay import overlay_incompatibility
from operator_panel import show_operator
from presentation import (METHODS, STATUSES, REASONS, METRICS, MODEL_NAMES,
                          friendly, scenario_name, number, display, cohort_key, cohort_name,
                          archive_values, comparison_is_paired, friendly_history,
                          flight_series, bars, route_figure, read_ai_study)

STYLE = """<style>
:root{color-scheme:light}
.stApp{background:#f5f7fa;color:#203747;font-family:'Segoe UI',sans-serif}
header[data-testid="stHeader"]{background:transparent}
.block-container{max-width:1440px;padding-top:2rem;padding-bottom:3rem}
[data-testid="stSidebar"]{background:#fff;border-right:1px solid #e3e9ee}
h1,h2,h3{color:#193747;letter-spacing:-.025em}
[data-testid="stMetric"]{background:#fff;border:1px solid #e3e9ee;border-radius:14px;padding:18px}
[data-testid="stMetricValue"]{font-weight:650;color:#147f73}
.stTabs [data-baseweb="tab-list"]{gap:20px;border-bottom:1px solid #dae3e9}
.stTabs [data-baseweb="tab"]{font-size:16px;padding:14px 6px}
.stTabs [aria-selected="true"]{color:#118577}
.stTabs [data-baseweb="tab-highlight"]{background:#118577}
[data-testid="stElementToolbar"],[data-testid="stAppDeployButton"],[data-testid="stMainMenu"]{display:none!important}
.stTabs [role="tab"][aria-selected="true"]{border-bottom:2px solid #118577}
.hero{background:linear-gradient(110deg,#153d4b,#167c76);border-radius:20px;padding:32px 36px;color:white;margin-bottom:22px}
.hero h1{color:white;font-size:2.15rem;margin:.25rem 0 .6rem}
.hero p{max-width:820px;color:#dfefee;font-size:1.05rem;line-height:1.65;margin:0}
.eyebrow{font-size:.75rem;letter-spacing:.17em;text-transform:uppercase;color:#b9e6d9;font-weight:650}
.mission{background:white;border:1px solid #e1e8ed;border-radius:14px;padding:20px;margin-bottom:14px;min-height:190px}
.mission h4{color:#193747;margin:10px 0 5px;font-size:1.05rem}
.mission p{color:#60727d;font-size:.9rem;margin:6px 0}
.tag{display:inline-block;padding:4px 10px;background:#e8f4f0;color:#176f63;border-radius:25px;font-size:.76rem;font-weight:600}
.tag.warn{background:#fff2df;color:#8e5b12}.tag.bad{background:#ffe9e5;color:#a43b34}
.note{border-left:3px solid #19a18c;padding:10px 18px;background:#eaf4f1;border-radius:0 10px 10px 0;color:#355b55;margin:12px 0 22px}
footer{visibility:hidden}
</style>"""


@st.cache_data(show_spinner=False)
def load_catalog(folder: str, direct_only: bool = False) -> tuple[pd.DataFrame, list[str]]:
    """Cache the offline archive index until explicit refresh."""
    if not direct_only:
        return catalog_runs(Path(folder))
    records, errors = [], []
    for marker in Path(folder).glob("*/metadata.json"):
        frame, problems = catalog_runs(marker.parent)
        records.extend(frame.to_dict("records"))
        errors.extend(problems)
    return pd.DataFrame.from_records(records), errors


def csv_download(label: str, frame: pd.DataFrame, filename: str, key: str) -> None:
    """Offer the currently displayed measurements with human-readable headers."""
    st.download_button(label, frame.to_csv(index=False).encode("utf-8-sig"), filename,
                       "text/csv", key=key)


def status_message(saved: dict) -> None:
    """Keep unsuccessful and partial results visible without technical diagnostics."""
    meta = saved["metadata"]
    status = meta.get("status")
    explanation = friendly(REASONS, meta.get("termination_reason"),
                           "Lý do chi tiết chưa được diễn giải trong bản trình bày này.")
    message = friendly(STATUSES, status) + " · " + explanation
    if status in {"error", "failed", "interrupted"}:
        st.error(message)
    elif status == "completed":
        st.success(message)
    else:
        st.info(message)
    if (saved.get("summary") or {}).get("partial", True):
        st.warning("Chỉ có dữ liệu từng phần/chưa chốt. Biểu đồ dừng tại lần ghi cuối; không tính là hoàn thành.")


def show_route(saved: dict, other: dict | None = None, index: int | None = None) -> None:
    """Close plot resources and show friendly missing-data states."""
    try:
        figure = route_figure(saved, other, index)
        try:
            st.pyplot(figure, width="stretch")
        finally:
            plt.close(figure)
    except (ValueError, KeyError, TypeError, IndexError):
        st.info("Bản ghi thiếu thông tin để dựng bản đồ đường bay.")


def show_story(path: Path, saved: dict) -> None:
    """Turn the archived decision trace into a chronological explanation."""
    trace_file = path / "decision_trace.json"
    if not trace_file.exists():
        st.caption("Chuyến này chưa lưu diễn biến quyết định chi tiết.")
        return
    try:
        trace = json.loads(trace_file.read_text(encoding="utf-8"))
        if not isinstance(trace, dict) or trace.get("run_id") != saved["metadata"]["run_id"] or not isinstance(trace.get("events"), list):
            raise ValueError("Invalid trace")
        titles = {"environment_event_observed": "Ghi nhận thay đổi môi trường",
                  "fault_observed": "Phát hiện sự cố trên UAV", "replan_requested": "Yêu cầu đánh giá lại đường bay",
                  "replan_planned": "Đã tính phương án đường bay mới", "return_planned": "Đã tính đường về trạm",
                  "replan_accepted": "Đã chấp nhận đường mới", "mission_outcome": "Ghi nhận kết quả nhiệm vụ"}
        with st.expander("Diễn biến sự cố và quyết định", expanded=False):
            events = trace["events"]
            if not events:
                st.info("Không có sự kiện quyết định được ghi trong chuyến này.")
            visible_events = events if len(events) <= 60 else events[:59] + events[-1:]
            for event in visible_events:
                title = friendly(titles, event.get("kind"), "Cập nhật trạng thái nhiệm vụ")
                time = number((event.get("state") or {}).get("time_s"))
                prefix = display(time, "giây") if time is not None else "Mốc chưa ghi thời gian"
                st.markdown(f"**{prefix} · {title}**")
                reason = REASONS.get(event.get("reason") or event.get("trigger"))
                if reason:
                    st.caption(reason)
                latency = number(event.get("cpu_latency_s"))
                if latency is not None:
                    st.caption("Thời gian tính trên máy mô phỏng: " + display(latency, "ms", 1000))
            if len(events) > 60:
                st.caption(f"Đang trình bày 59 mốc đầu và mốc cuối trong {len(events)} mốc.")
    except (OSError, ValueError, TypeError, AttributeError):
        st.warning("Không đọc được diễn biến quyết định. Các kết quả khác của chuyến bay vẫn được giữ.")


def show_detail(path: Path) -> None:
    """Explore flight measurements, the recorded route and its actual ending."""
    try:
        saved = read_run(path)
    except (OSError, ValueError, KeyError, TypeError):
        st.error("Không đọc được chuyến bay đã chọn. Hãy chọn chuyến khác hoặc cập nhật danh sách.")
        return
    status_message(saved)
    if saved["metadata"].get("protocol") == "assignment-p1p2-v1":
        st.info("Vùng tìm kiếm gồm P1 và P2. P1 có nạn nhân ẩn; P2 có thể có; P3 không có nạn nhân nhưng được bay qua. Quét hết vùng không đồng nghĩa phát hiện hết người.")
        discovery = (saved.get("summary") or {}).get("search_metrics", {})
        if discovery:
            cols = st.columns(3)
            cols[0].metric("Nạn nhân đã tìm thấy", f"{discovery['unique_victims_found']}/{discovery['victims_total']}")
            cols[1].metric("Tỷ lệ phát hiện", f"{discovery['victim_found_ratio']:.1%}")
            first = discovery.get("first_detection_time_s")
            cols[2].metric("Phát hiện đầu tiên", "Chưa phát hiện" if first is None else f"{first:.1f} giây")
    values = archive_values(saved)
    for column, field in zip(st.columns(4), ("distance_m", "time_s", "energy_used_wh", "weighted_coverage")):
        title, unit, scale = METRICS[field]
        column.metric(title, display(values.get(field), unit, scale))
    st.caption("Các chỉ số phía trên là kết quả tại lần ghi cuối. Thanh thời gian phía dưới chỉ thay đổi thời điểm hiển thị trên bản đồ.")
    route, explanation = st.columns([2.4, 1])
    with route:
        st.subheader("Hành trình tìm kiếm")
        rows = saved["telemetry"]
        index = len(rows) - 1
        if len(rows) > 1:
            index = st.select_slider("Xem lại thời điểm trong chuyến bay", options=list(range(len(rows))),
                                     value=index, format_func=lambda i: display(rows[i].get("time_s"), "giây"))
        show_route(saved, index=index if rows else None)
        st.caption("Đường đã thực sự bay; nét đứt là chặng về. Dấu sao là nạn nhân đã phát hiện đến thời điểm đang xem; vùng đỏ là nguy hiểm đang hoạt động.")
    with explanation:
        st.subheader("Đọc kết quả")
        st.markdown("**Diện tích đã quét** là phần vùng tìm kiếm đã được cảm biến bao phủ. **Bao phủ theo ưu tiên** tính thêm mức quan trọng của từng vùng.")
        returned = (saved.get("summary") or {}).get("returned_to_base")
        st.metric("Về đến trạm", "Đã về" if returned is True else "Chưa về" if returned is False else "Chưa xác định")
        st.caption("Về đến trạm và hoàn thành tìm kiếm là hai kết quả khác nhau. Chặng về đã được tính vào quãng đường, thời gian và năng lượng.")
        st.metric("Nạn nhân phát hiện", display(values.get("victims_found"), "người"))
    series = flight_series(saved)
    if not series.empty:
        left, right = st.columns(2)
        with left:
            st.subheader("Pin trong suốt chuyến bay")
            chart = alt.Chart(series).mark_line(color="#118577", strokeWidth=2.5).encode(
                x="Thời gian (phút):Q", y=alt.Y("Pin còn lại (Wh):Q", scale=alt.Scale(zero=True)),
                tooltip=[alt.Tooltip("Thời gian (phút):Q", format=".2f"), alt.Tooltip("Pin còn lại (Wh):Q", format=".2f")])
            battery = saved["metadata"].get("config", {}).get("battery", {})
            capacity, reserve = number(battery.get("capacity_wh")), number(battery.get("reserve_ratio"))
            if capacity is not None and reserve is not None:
                threshold = capacity * reserve
                rule = alt.Chart(pd.DataFrame({"Pin còn lại (Wh)": [threshold]})).mark_rule(color="#d69b3c", strokeDash=[5, 4]).encode(y="Pin còn lại (Wh):Q")
                chart = chart + rule
                st.caption("Đường vàng: mức dự trữ cấu hình " + display(threshold, "Wh"))
            st.altair_chart(chart.properties(height=260), width="stretch")
        with right:
            st.subheader("Tiến độ tìm kiếm")
            long = series.melt(id_vars="Thời gian (phút)", value_vars=["Diện tích đã quét (%)", "Bao phủ theo ưu tiên (%)"],
                               var_name="Cách tính", value_name="Mức bao phủ (%)")
            st.altair_chart(alt.Chart(long).mark_line(strokeWidth=2.5).encode(
                x="Thời gian (phút):Q", y=alt.Y("Mức bao phủ (%):Q", scale=alt.Scale(domain=[0, 100])),
                color=alt.Color("Cách tính:N", scale=alt.Scale(range=["#118577", "#d99b3f"]), legend=alt.Legend(orient="bottom", title=None)),
                tooltip=["Cách tính:N", alt.Tooltip("Thời gian (phút):Q", format=".2f"), alt.Tooltip("Mức bao phủ (%):Q", format=".1f")]
            ).properties(height=260), width="stretch")
        csv_download("Tải diễn biến chuyến bay", series, "dien_bien_chuyen_bay.csv", "detail_csv")
    else:
        st.info("Chuyến bay chưa ghi được diễn biến hành động.")
    show_story(path, saved)


def show_overview(selected: pd.DataFrame, labels: dict) -> None:
    """Describe only the active cohort and make failures part of its denominator."""
    total = len(selected)
    completed = int(selected.status.eq("completed").sum())
    returned = int(selected.returned_to_base.eq(True).sum())
    for column, title, value in zip(st.columns(4), ["Chuyến bay đang xem", "Hoàn thành nhiệm vụ", "Ghi nhận về trạm", "Bản đồ được thử"],
                                    [str(total), f"{completed}/{total}", f"{returned}/{total}", str(selected.seed.nunique())]):
        column.metric(title, value)
    st.caption("Chỉ số thuộc bộ lọc đang chọn. Về trạm chưa đồng nghĩa hoàn thành; kết quả thiếu/chưa chốt vẫn nằm trong tổng số chuyến.")
    left, right = st.columns([1, 1.5])
    with left:
        st.subheader("Các chuyến bay kết thúc ra sao?")
        statuses = selected.status.map(lambda x: friendly(STATUSES, x)).value_counts().rename_axis("Kết quả").reset_index(name="Số chuyến")
        st.altair_chart(bars(statuses, "Kết quả", "Số chuyến"), width="stretch")
    with right:
        st.subheader("Tìm kiếm đến đâu?")
        st.markdown("Mục tiêu là tìm kiếm được nhiều vùng quan trọng, đồng thời giữ đủ pin để trở về. Đường ngắn hơn có thể do nhiệm vụ dừng sớm.")
        st.markdown('<div class="note">Đọc theo thứ tự: kết quả nhiệm vụ → độ bao phủ → rủi ro → năng lượng → quãng đường. Mỗi con số là bằng chứng trong mô phỏng 2D.</div>', unsafe_allow_html=True)
        st.caption("Để xem thay đổi giữa hai chiến lược, mở Đối chiếu chiến lược và chọn cùng bối cảnh, cùng bản đồ. Không suy ra hiệu quả từ việc trộn các bộ thử nghiệm.")
    st.subheader("Những chuyến bay trong bộ đang xem")
    pages = max(1, (len(selected) + 5) // 6)
    page = st.selectbox("Trang chuyến bay", list(range(1, pages + 1)), format_func=lambda p: f"Trang {p} / {pages}")
    columns = st.columns(3)
    for i, (_, row) in enumerate(selected.iloc[(page - 1) * 6:page * 6].iterrows()):
        mood = "bad" if row.status in {"failed", "error", "interrupted"} else "warn" if row.status != "completed" else ""
        with columns[i % 3]:
            st.markdown(f'<div class="mission"><span class="tag {mood}">{html.escape(friendly(STATUSES,row.status))}</span>'
                        f'<h4>{html.escape(labels[row.run_id])}</h4><p>{html.escape(scenario_name(row.scenario_id))}</p>'
                        f'<p>Đã quét <b>{display(row.coverage,"%",100)}</b> · Bay <b>{display(row.distance_m,"m")}</b></p></div>', unsafe_allow_html=True)
    csv_download("Tải kết quả đang xem", friendly_history(selected, labels), "ket_qua_chuyen_bay.csv", "history_csv")


def show_comparison(selected: pd.DataFrame, labels: dict) -> None:
    """Compare two selected archived flights; prefer the registered same-world pair."""
    st.subheader("Điều gì thay đổi giữa hai cách bay?")
    if len(selected) < 2:
        st.info("Cần ít nhất hai chuyến bay trong bộ lọc để đối chiếu.")
        return
    lookup = selected.set_index("run_id")
    ca, cb = st.columns(2)
    with ca:
        rank = {"greedy": 0, "m1": 1, "m2": 2, "row_order": 2, "row_random": 3, "m3": 4, "row_rule": 5, "ga_rule": 6}
        a_options = selected.assign(rank=selected.method.map(rank).fillna(9)).sort_values("rank", kind="stable").run_id.tolist()
        a_id = st.selectbox("Chuyến A · mốc đối chiếu", a_options, format_func=labels.get, key="run_a")
    row = lookup.loc[a_id]
    paired = selected[(selected.run_id != a_id) & selected.pair_key.eq(row.pair_key) & selected.study_group.eq(row.study_group)
                      & selected.scenario_id.eq(row.scenario_id) & selected.protocol.eq(row.protocol)]
    options = paired.run_id.tolist() + [x for x in selected.run_id if x != a_id and x not in set(paired.run_id)]
    # A changed: choose its same-world counterpart rather than retaining an unrelated B.
    if st.session_state.get("comparison_anchor") != a_id:
        st.session_state["run_b"] = options[0]
        st.session_state["comparison_anchor"] = a_id
    if st.session_state.get("run_b") not in options:
        st.session_state["run_b"] = options[0]
    with cb:
        b_id = st.selectbox("Chuyến B · phương án đối chiếu", options, format_func=labels.get, key="run_b")
    try:
        a, b = [read_run(Path(lookup.loc[key, "path"])) for key in (a_id, b_id)]
    except (OSError, ValueError, KeyError, TypeError):
        st.error("Không đọc được một trong hai chuyến bay. Hãy cập nhật danh sách hoặc chọn lại.")
        return
    geometry_reason = overlay_incompatibility(a, b)
    if comparison_is_paired(a, b) and geometry_reason is None:
        st.success("Cùng điều kiện đối chứng đã đăng ký: cùng bản đồ, bối cảnh và bộ thử nghiệm.")
    else:
        st.warning("Hai chuyến khác điều kiện hoặc thiếu thông tin ghép cặp. Chênh lệch chỉ để mô tả, chưa chứng minh chiến lược tốt hơn.")
    for column, saved in zip(st.columns(2), (a, b)):
        with column:
            status_message(saved)
    differences = compare_two_runs(a, b).set_index("metric")
    risk_a, risk_b = [number(((flight.get("summary") or {}).get("objective_components") or {}).get("R_n")) for flight in (a, b)]
    differences.loc["risk_mean", ["run_a", "run_b", "delta_b_minus_a"]] = [risk_a, risk_b, None if risk_a is None or risk_b is None else risk_b - risk_a]
    comparison_metrics = dict(METRICS, risk_mean=("Phơi nhiễm nguy hiểm trung bình", "0–1", 1))
    exports = []
    cols = st.columns(2)
    for i, (field, (title, unit, scale)) in enumerate(comparison_metrics.items()):
        x, y = differences.loc[field, ["run_a", "run_b"]]
        delta = number(differences.loc[field, "delta_b_minus_a"])
        exports.append({"Chỉ số": title, "Đơn vị": unit, "Chuyến A": None if number(x) is None else x * scale,
                        "Chuyến B": None if number(y) is None else y * scale,
                        "Chênh lệch B trừ A": None if delta is None else delta * scale})
        if field not in {"battery_wh", "victims_found"}:
            with cols[i % 2]:
                st.markdown(f"**{title} ({unit})**")
                data = pd.DataFrame({"Chuyến bay": ["A", "B"], f"{title} ({unit})": [number(x), number(y)]})
                data[f"{title} ({unit})"] = data[f"{title} ({unit})"] * scale
                st.altair_chart(bars(data, "Chuyến bay", f"{title} ({unit})", unit == "%", maximum=1 if field == "risk_mean" else None), width="stretch")
                delta_unit = "điểm phần trăm" if unit == "%" else unit
                delta_text = ("Chưa có" if delta is None else f"{delta:.3f} điểm rủi ro") if field == "risk_mean" else display(delta, delta_unit, scale)
                st.caption("B trừ A: " + delta_text)
    st.info("Đường ngắn hơn cần đi cùng độ bao phủ và kết quả nhiệm vụ. Đối chiếu hai chuyến chỉ là minh họa; kết luận nghiên cứu cần toàn bộ các cặp thử nghiệm.")
    if geometry_reason:
        st.warning("Hai chuyến khác bản đồ hoặc thiếu hình học tương thích; không chồng đường bay.")
    else:
        st.subheader("Hai hành trình trên cùng bản đồ")
        show_route(a, b)
        st.caption("A màu xanh, B màu cam; nét đứt là về trạm. Chỉ thể hiện đường đã bay, không phải đường dự kiến.")
    csv_download("Tải kết quả đối chiếu", pd.DataFrame(exports), "doi_chieu_chien_luoc.csv", "difference_csv")
    combined = pd.concat([flight_series(a).assign(**{"Chuyến bay": "A"}), flight_series(b).assign(**{"Chuyến bay": "B"})], ignore_index=True)
    csv_download("Tải diễn biến hai chuyến", combined, "dien_bien_hai_chuyen.csv", "comparison_csv")


def show_ai() -> None:
    """Present held-out predictive results without implying flight-control benefit."""
    st.subheader("AI dự báo được gì — và còn giới hạn nào?")
    st.markdown("AI dự báo **mức phơi nhiễm nguy hiểm môi trường trong 15 giây tiếp theo**. Đánh giá dựa trên dữ liệu mô phỏng; sự cố pin, động cơ và định vị vẫn được xử lý bằng luật.")
    study, error = read_ai_study(ROOT / "data/risk_dataset/processed")
    if error:
        st.warning(error)
    if not study:
        st.info("Chưa có bản đánh giá AI phù hợp để trình bày.")
        return
    report, manifest = study["report"], study["manifest"]
    outcomes = report["test_models_and_rules"]
    chosen = report.get("selected_model")
    if chosen not in outcomes:
        st.warning("Bản đánh giá chưa xác định được mô hình đã chọn.")
        return
    result = outcomes[chosen]
    if manifest.get("row_count") is not None:
        st.caption(f"Kho học máy có {int(manifest['row_count']):,} mẫu từ {int(manifest.get('mission_count', 0)):,} bản ghi nhiệm vụ nguồn; các chuyến phát triển cũ không được dùng để huấn luyện. Tập kiểm thử giữ riêng theo toàn bộ lần bay và họ kịch bản.")
    st.info("AI đang được đánh giá quan sát. Trang này không phát lệnh điều khiển hoặc kích hoạt đổi đường bay.")
    st.caption("Kết quả AI thuộc bộ dữ liệu riêng, không thay đổi theo bộ lọc lịch sử chuyến bay bên trái. Mô hình được chọn trên tập xác thực trước khi mở tập kiểm thử.")
    for column, title, value in zip(st.columns(4), ["Mô hình được chọn", "Điểm cân bằng các lớp (F1)", "Nhận đúng mức nguy kịch", "Mẫu nguy kịch bị bỏ sót"],
        [friendly(MODEL_NAMES, chosen), (format(float(result["macro_f1"]), ".3f") if number(result.get("macro_f1")) is not None else "Chưa có"), display(result.get("critical_recall"), "%", 100),
         display(result.get("critical_misses"), "mẫu")]):
        column.metric(title, value)
    gate = manifest.get("config", {}).get("promotion", {}).get("critical_recall_min")
    if not report.get("offline_gates_passed"):
        gate_text = " Ngưỡng nhận đúng mức nguy kịch đã đăng ký: " + display(gate, "%", 100) + "." if gate is not None else ""
        st.error("Chưa đạt điều kiện cho AI điều khiển." + gate_text + " Chưa chứng minh AI cải thiện kết quả nhiệm vụ; M4 vẫn chưa được triển khai điều khiển.")
    else:
        st.warning("Đạt kiểm tra dự báo ngoại tuyến vẫn cần thực nghiệm điều khiển độc lập trước khi kết luận lợi ích nhiệm vụ.")
    metrics = [("macro_f1", "Điểm F1 (0–1)", 1), ("critical_recall", "Nhận đúng mức nguy kịch (%)", 100),
               ("high_critical_false_alarm_rate", "Báo động nhầm theo mẫu (%)", 100)]
    for column, (key, label, scale) in zip(st.columns(3), metrics):
        with column:
            data = pd.DataFrame({"Phương pháp": [friendly(MODEL_NAMES, name) for name in outcomes],
                                 label: [None if number(value.get(key)) is None else number(value.get(key)) * scale for value in outcomes.values()]})
            st.markdown(f"**{label}**")
            st.altair_chart(bars(data, "Phương pháp", label, key == "critical_recall", maximum=1 if key == "macro_f1" else None), width="stretch")
    baseline = outcomes.get("observed_route_rule", {})
    st.markdown("**Cách đọc đánh đổi:** F1 cao hơn biểu thị cân bằng phân loại tốt hơn; tỷ lệ báo động nhầm thấp hơn giảm cảnh báo thừa. Tuy nhiên, bỏ sót mức nguy kịch vẫn là hạn chế quyết định.")
    st.caption("Bỏ sót nguy kịch: mô hình " + display(result.get("critical_misses"), "mẫu") + "; luật cùng nguồn quan sát " + display(baseline.get("critical_misses"), "mẫu") + ". Các mẫu liên tiếp có thể thuộc cùng một sự kiện, không phải số tai nạn độc lập.")
    events = result.get("events", {})
    a, b, c = st.columns(3)
    a.metric("Đợt nguy kịch bỏ sót", display(events.get("critical_episodes_missed"), "đợt"))
    b.metric("Đợt báo động nhầm mỗi giờ", display(events.get("false_alarm_episodes_per_hour")))
    c.metric("Thời gian dự báo trên máy (p95)", display(report.get("p95_single_packet_ms"), "ms"))
    st.caption("Thời gian tính trên máy Python không phải cam kết thời gian đáp ứng trên thiết bị UAV. Chưa kiểm chứng chuyển mô hình mới sang GA hoặc UAV thật.")
    export = pd.DataFrame([{"Mô hình": friendly(MODEL_NAMES, key), "Điểm F1": value.get("macro_f1"),
                            "Nhận đúng mức nguy kịch (%)": None if number(value.get("critical_recall")) is None else float(value["critical_recall"]) * 100,
                            "Mẫu nguy kịch bỏ sót": value.get("critical_misses")} for key, value in outcomes.items()])
    csv_download("Tải kết quả đánh giá AI", export, "danh_gia_ai.csv", "ai_csv")


def main() -> None:
    """Open the end-user dashboard from saved experiments only."""
    st.set_page_config(page_title="UAV SAR · Khám phá kết quả", page_icon="✦", layout="wide", menu_items={"Get Help": None, "Report a bug": None, "About": None})
    st.markdown(STYLE, unsafe_allow_html=True)
    st.markdown('<div class="hero"><div class="eyebrow">UAV · Tìm kiếm & cứu nạn</div><h1>Mỗi đường bay, một quyết định.</h1><p>Khám phá cách UAV tìm kiếm vùng ưu tiên, sử dụng năng lượng và ứng phó khi môi trường thay đổi. Kết quả được ghi lại để so sánh và kiểm chứng.</p></div>', unsafe_allow_html=True)
    st.sidebar.title("Không gian thực nghiệm")
    st.sidebar.caption("Bản đồ SAR 2D và kết quả mô phỏng đã lưu")
    cfg = load_config("experiments.yaml")
    root = Path(cfg["experiments"]["output_dir"])
    if not root.is_absolute():
        root = ROOT / root
    if st.sidebar.button("Cập nhật danh sách", width="stretch"):
        load_catalog.clear()
    entries = sorted(root.iterdir(), key=lambda path: path.stat().st_mtime, reverse=True) if root.exists() else []
    folders = {path.name: path for path in entries if path.is_dir() and not (path / "metadata.json").is_file()}
    if any(path.is_dir() and (path / "metadata.json").is_file() for path in entries):
        folders["single"] = root
    groups = list(folders)
    group_labels = {key: cohort_name(key, i + 1, None) for i, key in enumerate(groups)}
    preferred = next((key for key in groups if "assignment_evaluation" in key), next((key for key in groups if "faults_quality_evaluation" in key), groups[0] if groups else None))
    cohort = st.sidebar.selectbox("Bộ thử nghiệm", groups, index=groups.index(preferred), format_func=group_labels.get) if groups else None
    with st.spinner("Đang mở bộ kết quả đã chọn…"):
        frame, errors = load_catalog(str(folders[cohort]), cohort == "single") if cohort else (pd.DataFrame(), [])
    if errors:
        st.warning(f"Có {len(errors)} bản ghi không đọc được. Các bản ghi này không được tính là chuyến bay thành công.")
    if frame.empty:
        st.info("Chưa có chuyến bay đã lưu để xem. Dữ liệu sẽ xuất hiện sau khi thực nghiệm được ghi lại.")
        with st.expander("Đánh giá AI"):
            show_operator(ROOT)
            show_ai()
        return
    frame = frame.sort_values("created_at", ascending=False).drop_duplicates("run_id").copy()
    frame["cohort"] = cohort
    cohort_frame = frame.copy()
    cohort_frame["map_label"] = cohort_frame.seed.map({seed: f"Bản đồ {i + 1:02d}" for i, seed in enumerate(sorted(cohort_frame.seed.dropna().unique()))}).fillna("Chưa xác định bản đồ")
    cohort_frame["scenario_label"] = cohort_frame.scenario_id.map(scenario_name)
    cohort_frame["method_label"] = cohort_frame.method.map(lambda x: friendly(METHODS, x))
    cohort_frame["status_label"] = cohort_frame.status.map(lambda x: friendly(STATUSES, x))
    selected = cohort_frame
    for label, field in [("Bối cảnh", "scenario_label"), ("Chiến lược", "method_label"), ("Kết quả nhiệm vụ", "status_label"), ("Bản đồ", "map_label")]:
        choice = st.sidebar.selectbox(label, ["Tất cả"] + sorted(cohort_frame[field].unique().tolist()))
        if choice != "Tất cả":
            selected = selected[selected[field].eq(choice)]
    st.sidebar.divider()
    st.sidebar.markdown("**Năm mục tiêu**")
    st.sidebar.caption("Bao phủ vùng tìm kiếm · Hạn chế rủi ro · Tiết kiệm năng lượng · Rút ngắn đường bay · Giảm thời gian")
    st.sidebar.info("AI chỉ quan sát, chưa điều khiển. Kết quả chưa kiểm chứng trên UAV thật.")
    if selected.empty:
        st.info("Không có chuyến bay phù hợp. Hãy nới bộ lọc để tiếp tục khám phá.")
        return
    labels = {row.run_id: f"Chuyến {i + 1:03d} · {row.method_label} · {row.map_label}" for i, (_, row) in enumerate(cohort_frame.iterrows())}
    st.caption(f"Đang xem {len(selected)} chuyến · {group_labels[cohort]} · Dữ liệu được đọc từ lịch sử, không chạy lại mô phỏng.")
    overview, detail, comparison, ai = st.tabs(["Tổng quan", "Khám phá chuyến bay", "Đối chiếu chiến lược", "Đánh giá AI"])
    with overview:
        show_overview(selected, labels)
    with detail:
        key = st.selectbox("Chọn chuyến bay", selected.run_id.tolist(), format_func=labels.get, key="detail_run")
        show_detail(Path(selected.set_index("run_id").loc[key, "path"]))
    with comparison:
        show_comparison(selected, labels)
    with ai:
        current_path = Path(selected.set_index("run_id").loc[key, "path"])
        packet_file = current_path / "operational_observations.jsonl"
        packets = [json.loads(line) for line in packet_file.read_text(encoding="utf-8").splitlines()] if packet_file.exists() else []
        show_operator(ROOT, {"operational_packets": packets})
        with st.expander("Nghiên cứu dự báo môi trường trước đây"):
            show_ai()
    st.divider()
    st.caption("UAV SAR · Nghiên cứu trong mô phỏng. Khoảng trống dữ liệu luôn được giữ là chưa có; không thay bằng kết quả bằng không.")


if __name__ == "__main__":
    main()
