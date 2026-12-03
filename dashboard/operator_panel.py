"""Human decision support from a separate current-state operational risk model."""
from __future__ import annotations
import json
import math
from pathlib import Path
import joblib
import pandas as pd
import streamlit as st
from uav_sar.risk.operational import FEATURES, LEVELS, predict_advice

LABELS = {"altitude_m": "Độ cao so với mặt phẳng (m)", "distance_controller_m": "Khoảng cách tới điều khiển (m)",
          "pressure_pa": "Áp suất (Pa)", "temperature_c": "Nhiệt độ (°C)", "wind_m_s": "Tốc độ gió (m/s)",
          "battery_ratio": "Pin còn lại (tỷ lệ 0–1)", "drain_wh_s": "Tiêu hao pin (Wh/s)",
          "motor_health": "Tình trạng động cơ (0: lỗi, 1: tốt)", "gps_quality": "Chất lượng GPS (0–1)"}
VI_LEVELS = {"Low": "Thấp", "Medium": "Trung bình", "High": "Cao", "Critical": "Nguy cấp"}
MODEL_NAMES = {"decision_tree": "Cây quyết định", "random_forest": "Rừng ngẫu nhiên", "xgboost": "XGBoost"}


def show_operator(root: Path, saved: dict | None = None, *, route_label: str | None = None) -> None:
    """Display state, ML ranking, threshold warnings and operator recommendations."""
    st.subheader("Trợ lý đánh giá rủi ro vận hành")
    st.caption("Phân hạng trạng thái hiện tại theo ngưỡng mô phỏng. Người điều khiển quyết định; trang này không phát lệnh bay.")
    studies = sorted((root / "data/risk_dataset/processed/operational_v1").glob("*/report.json"), reverse=True)
    if not studies:
        st.info("Chưa có mô hình rủi ro vận hành được đánh giá.")
        return
    folder = studies[0].parent
    try:
        report = json.loads(studies[0].read_text(encoding="utf-8"))
        bundle = joblib.load(folder / "models" / (report["selected_model"] + ".joblib"))
    except (OSError, ValueError, KeyError) as exc:
        st.warning("Chưa đọc được bộ đánh giá rủi ro vận hành.")
        return
    selected_route = route_label or "Trạng thái chuyến bay đang chọn"
    mode = st.radio("Nguồn trạng thái", ["Nhập trạng thái mô phỏng", selected_route],
                    index=int(route_label is not None), horizontal=True)
    packet = None
    if mode == selected_route:
        if saved is None or not saved.get("operational_packets"):
            st.info("Chuyến bay này chưa ghi bộ cảm biến vận hành mới. Hãy chọn chuyến thuộc bộ đúng yêu cầu đề bài.")
        else:
            packets = saved["operational_packets"]
            valid_indices = [i for i, packet in enumerate(packets) if not packet.get("initial_drain_unavailable")]
            default_index = valid_indices[-1] if valid_indices else len(packets)-1
            index = st.slider("Mốc quan sát vận hành", 0, len(packets)-1, default_index) if len(packets) > 1 else 0
            packet = packets[index]
            st.caption(f"Thời gian mô phỏng: {packet['time_s']:.1f} giây. Độ cao cố định; áp suất được suy từ khí quyển tham chiếu.")
            if packet.get("initial_drain_unavailable"):
                st.info("Chưa có khoảng thời gian để tính mức tiêu hao pin. Chọn một mốc sau khởi tạo.")
                packet = None
            else:
                cols = st.columns(3)
                for i, key in enumerate(FEATURES):
                    cols[i % 3].metric(LABELS[key], f"{packet[key]:.3f}")
    else:
        cfg = bundle["config"]
        with st.form("operational_risk_state"):
            cols = st.columns(3)
            values = {}
            defaults = dict(cfg["nominal"], pressure_pa=cfg["atmosphere"]["sea_level_pressure_pa"] * math.exp(-cfg["nominal"]["altitude_m"] / cfg["atmosphere"]["scale_height_m"]))
            for i, key in enumerate(FEATURES):
                low, high = cfg["valid_ranges"][key]
                values[key] = cols[i % 3].number_input(LABELS[key], min_value=float(low), max_value=float(high), value=float(defaults[key]), key="operational_"+key)
            age = st.number_input("Độ cũ quan sát (giây)", min_value=0., value=0.)
            submitted = st.form_submit_button("Đánh giá và nhận khuyến nghị")
        if submitted:
            packet = dict(values, observation_age_s=age)
            st.session_state["operational_packet"] = packet
        else:
            packet = st.session_state.get("operational_packet")
    if packet is not None:
        try:
            advice = predict_advice(packet, bundle)
        except ValueError:
            st.error("Dữ liệu thiếu, không hợp lệ hoặc quá cũ. Cập nhật cảm biến trước khi đánh giá.")
        else:
            cols = st.columns(3)
            cols[0].metric("AI phân hạng", VI_LEVELS[advice["ai_level"]])
            cols[1].metric("Kiểm tra ngưỡng", VI_LEVELS[advice["rule_level"]])
            cols[2].metric("Mức cảnh báo", VI_LEVELS[advice["alert_level"]])
            if advice["alert_level"] == "Critical":
                st.error("Cảnh báo nguy cấp: cần người điều khiển đánh giá ngay.")
            elif advice["alert_level"] == "High":
                st.warning("Rủi ro cao: kiểm tra điều kiện vận hành trước khi tiếp tục nhiệm vụ.")
            st.bar_chart(pd.DataFrame({"Mức rủi ro": [VI_LEVELS[k] for k in LEVELS], "Mức tin cậy phân lớp": advice["probabilities"]}).set_index("Mức rủi ro"))
            st.caption("Đây là xác suất lớp của mô hình chưa hiệu chuẩn, không phải xác suất tai nạn.")
            st.markdown("**Khuyến nghị cho người điều khiển**")
            for item in advice["recommendations"]:
                st.markdown("- " + item)
    with st.expander("Bằng chứng đánh giá mô hình vận hành"):
        st.caption(f"Huấn luyện {report['split_missions']['train']} nhiệm vụ; xác thực {report['split_missions']['validation']}; kiểm thử {report['split_missions']['test']}. Chia theo toàn bộ nhiệm vụ.")
        st.caption("Mô hình chọn trước khi mở test: " + MODEL_NAMES[report["selected_model"]])
        rows = [{"Phương pháp": MODEL_NAMES[k], "F1 trung bình các lớp": v["macro_f1"]} for k, v in report["test_models"].items()]
        rows.append({"Phương pháp": "Bộ luật tạo nhãn", "F1 trung bình các lớp": report["test_rule"]["macro_f1"]})
        st.bar_chart(pd.DataFrame(rows).set_index("Phương pháp"))
        selected = report["test_models"][report["selected_model"]]
        cols = st.columns(3)
        cols[0].metric("Phát hiện mẫu nguy cấp", f"{selected['critical_recall']:.1%}" if selected['critical_recall'] is not None else "Chưa có")
        cols[1].metric("Mẫu nguy cấp bỏ sót", selected["critical_misses"])
        cols[2].metric("Đợt nguy cấp bỏ sót", selected["episodes"]["missed_critical_episodes"])
        if selected["critical_misses"]:
            st.warning("AI vẫn bỏ sót trạng thái nguy cấp trong kiểm thử; không dùng độc lập để quyết định an toàn.")
        st.info("Nhãn do ngưỡng giả định tạo ra nên bộ luật là đối chứng biết cách tạo nhãn. Kết quả chỉ đo mức mô hình học lại các ngưỡng; chưa chứng minh lợi ích điều phối hoặc an toàn UAV thật.")
