"""Read-only UAV experiment archive and compatible statistical comparisons."""
from __future__ import annotations

import sys
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt

from uav_sar.experiments.compare import catalog_runs, aggregate_runs, paired_differences
from uav_sar.experiments.run_store import read_run
from uav_sar.utils.config import load_config
from uav_sar.visualization.replay import plot_replay, event_timeline



def show_risk_shadow() -> None:
    """Read separately saved AI shadow results without loading an executable model."""
    roots=sorted((ROOT/"data/risk_dataset/processed").glob("shadow_*/report.json"))
    with st.expander("AI shadow: dataset, mô hình và dự đoán quan sát"):
        folder=st.text_input("Thư mục AI shadow",str(roots[-1].parent) if roots else "",key="risk_shadow_root")
        if not folder:
            st.info("Chạy scripts/run_risk_learning.py để tạo dataset và báo cáo AI.")
            return
        path=Path(folder)
        try:
            report=json.loads((path/"report.json").read_text(encoding="utf-8"))
            manifest=json.loads((path/"dataset/manifest.json").read_text(encoding="utf-8"))
            st.warning("AI chỉ quan sát lại dữ liệu đã bay; chưa điều khiển trigger/M4.")
            st.write({"mẫu":manifest["row_count"],"missions":manifest["mission_count"],
                      "nhóm_seed":{k:len(v) for k,v in manifest["groups"].items()},
                      "model":report["selected_model"],"test_macro_F1":report["test"]["macro_f1"],
                      "Critical_recall":report["test"]["critical_recall"],
                      "Critical_bỏ_sót":report["test"]["critical_misses"]})
            st.caption("Nhãn: risk lớn nhất lấy mẫu trên quỹ đạo thực thi trong 15 giây tới; không phải xác suất tai nạn.")
            st.dataframe(pd.DataFrame(report["test"]["confusion_matrix"],
                index=["Low","Medium","High","Critical"],columns=["Low","Medium","High","Critical"]))
            st.caption("Confusion matrix: hàng là nhãn thật tương lai, cột là dự đoán.")
            predictions=pd.read_csv(path/"models/shadow_predictions.csv")
            selected=st.selectbox("Mission AI shadow (test)",predictions.run_id.unique(),key="risk_shadow_run")
            trace=predictions[predictions.run_id==selected]
            st.line_chart(trace,x="time_s",y=["target_class","predicted_class"])
            st.caption("0=Low, 1=Medium, 2=High, 3=Critical. Mỗi điểm là một cửa sổ dự báo tương lai.")
            st.write({"chưa_đạt_điều_kiện_M4":report["promotion_blockers"]})
            transfer_path=path/"ga_transfer_validation/report.json"
            if transfer_path.is_file():
                transfer=json.loads(transfer_path.read_text(encoding="utf-8"))
                st.error("Kiểm chứng chuyển sang GA: model cố định chưa đủ độ tin cậy để điều khiển M4.")
                st.write({"transfer_GA_missions":transfer["missions"],
                          "seed_groups":transfer["independent_seed_groups"],
                          "macro_F1":transfer["test"]["macro_f1"],
                          "Critical_recall":transfer["test"]["critical_recall"],
                          "Critical_bỏ_sót":transfer["test"]["critical_misses"]})
                st.caption("Đây là seed/policy mới trong cùng hai họ scenario, không train lại. "
                           "Lớp không có mẫu được báo null; không hiểu là recall 100%.")
        except (OSError,ValueError,KeyError) as exc:
            st.info(f"Không đọc được báo cáo shadow: {exc}")


def main() -> None:
    """Explore saved results only; this app never starts a simulation."""
    st.set_page_config(page_title="UAV-SAR | Thực nghiệm", layout="wide")
    st.title("UAV-SAR · Kho thực nghiệm")
    st.caption("Dữ liệu mô phỏng đã lưu · CSV/JSON · Không chạy lại UAV khi xem kết quả")
    show_risk_shadow()
    cfg = load_config("experiments.yaml")
    default_root = Path(cfg["experiments"]["output_dir"])
    if not default_root.is_absolute():
        default_root = ROOT / default_root
    folder = st.sidebar.text_input("Thư mục dữ liệu", value=str(default_root))
    target = st.sidebar.slider("Coverage thường mục tiêu (%)", 1, 100,
                               int(cfg["analysis"]["coverage_target"]*100), 1)
    st.sidebar.button("Đọc lại dữ liệu")
    frame, errors = catalog_runs(Path(folder), target/100)
    if errors:
        st.warning(f"Có {len(errors)} thư mục lỗi; đã tách khỏi thống kê.")
        with st.expander("Chi tiết lỗi đọc dữ liệu"):
            st.write(errors)
    if frame.empty:
        st.info("Chưa có lần chạy hợp lệ. Hãy chạy scripts/run_demo.py rồi đọc lại dữ liệu.")
        return
    frame = frame.sort_values("created_at", ascending=False)
    scenarios = st.sidebar.multiselect("Kịch bản", sorted(frame.scenario_id.unique()),
                                      default=sorted(frame.scenario_id.unique()))
    frame = frame[frame.scenario_id.isin(scenarios)]
    if frame.empty:
        st.info("Không có lần chạy trong lựa chọn hiện tại.")
        return
    groups = list(frame.study_group.drop_duplicates())
    def label(key):
        row = frame[frame.study_group == key].iloc[0]
        return f"{row['profile']} | {row['scenario_id']} | {row['protocol']} | {key[:10]}"
    study = st.sidebar.selectbox("Nhóm điều kiện tương thích", groups, format_func=label)
    frame = frame[frame.study_group == study]
    methods = st.sidebar.multiselect("Phương pháp", sorted(frame.method.unique()),
                                    default=sorted(frame.method.unique()))
    selected = frame[frame.method.isin(methods)]
    st.caption(f"Nguồn: {folder} · {len(selected)} lần chạy · protocol: {frame.iloc[0]['protocol']}")
    st.info("Quãng đường ngắn chưa đủ chứng minh tối ưu. Xem cùng coverage, tỷ lệ đạt mục tiêu và về trạm. "
            "Thời gian lập kế hoạch là thời gian CPU thực đo; mô phỏng chưa tính tiêu hao khi chờ planner.")
    if selected.empty:
        st.info("Chọn ít nhất một phương pháp.")
        return
    history_tab, stats_tab, pairs_tab, detail_tab, replay_tab = st.tabs(
        ["Lịch sử", "Thống kê", "So sánh theo cặp", "Chi tiết lần chạy", "Phát lại môi trường"]
    )
    if selected.iloc[0]["profile"] == "smoke":
        st.warning("Đây là profile smoke để kiểm tra tích hợp, không phải benchmark nghiên cứu.")
    with history_tab:
        columns = ["run_id", "method", "scenario_id", "profile", "seed", "status",
                   "distance_m", "coverage", "risk_mean", "replan_count", "returned_to_base", "termination_reason"]
        st.dataframe(selected[columns], hide_index=True, use_container_width=True)
        st.caption("distance_m: m; coverage: tỷ lệ 0–1. returned_early chưa phải hoàn thành nhiệm vụ.")
        st.download_button("Tải lịch sử CSV", selected.to_csv(index=False).encode("utf-8-sig"),
                           "uav_runs.csv", "text/csv")
    with stats_tab:
        summary = aggregate_runs(selected)
        st.subheader(f"Kết quả theo phương pháp · mục tiêu coverage {target}%")
        st.dataframe(summary, hide_index=True, use_container_width=True)
        required = cfg["experiments"]["repetitions"]
        if (summary.n_environment_seeds < required).any():
            st.warning(f"Chưa đủ {required} seed môi trường độc lập cho mọi biến thể; chưa kết luận hiệu quả.")
        st.caption("mean/std là trung bình/độ lệch chuẩn mẫu (ddof=1); std để trống nếu n<2. return_rate chỉ trên n_launched; n_not_launched báo riêng. "
                   "distance_at_target chỉ tính trên n_target_reached; run lỗi/running báo riêng.")
        if (summary.n_finalized > summary.n_environment_seeds).any():
            st.warning("Có nhiều lần chạy cùng seed môi trường. Không coi các lần lặp là môi trường độc lập.")
        st.download_button("Tải thống kê CSV", summary.to_csv(index=False).encode("utf-8-sig"),
                           "uav_statistics.csv", "text/csv")
    with pairs_tab:
        variants = sorted(selected.variant.unique())
        if len(variants) < 2:
            st.info("Cần ít nhất hai phương pháp/biến thể trong cùng nhóm để ghép cặp.")
        else:
            baseline = st.selectbox("Mốc đối chứng", variants, key="baseline")
            options = [v for v in variants if v != baseline]
            candidate = st.selectbox("Phương pháp so sánh", options, key="candidate")
            metric = st.selectbox("Chỉ số ghép cặp", ["distance_at_target_m", "distance_m",
                                                      "time_s", "energy_used_wh", "weighted_coverage", "coverage", "fitness", "risk_mean", "risk_peak", "replan_count"])
            chosen_ids = st.multiselect("Các run tham gia ghép cặp", selected.run_id.tolist(),
                                        default=selected.run_id.tolist())
            pairs, diagnostics = paired_differences(
                selected[selected.run_id.isin(chosen_ids)], baseline, candidate, metric
            )
            st.write(diagnostics)
            st.caption("Chỉ ghép đúng một run mỗi biến thể/pair_key. Nhóm thiếu/trùng và không đạt "
                       "coverage mục tiêu được báo rõ. Delta = phương pháp so sánh - mốc: coverage dương tốt hơn, chi phí âm tốt hơn; chưa đủ kết luận tổng thể.")
            if not pairs.empty:
                st.dataframe(pairs, hide_index=True, use_container_width=True)
                delta = pairs.candidate_minus_baseline
                st.write({"n_pairs": len(pairs), "mean_delta": delta.mean(),
                          "sample_std_delta": delta.std(ddof=1)})
                st.download_button("Tải so sánh theo cặp CSV", pairs.to_csv(index=False).encode("utf-8-sig"),
                                   "uav_paired.csv", "text/csv")
            else:
                st.info("Chưa có cặp đủ điều kiện cho chỉ số này. Không tự gán dữ liệu thiếu bằng 0.")
    with detail_tab:
        lookup = selected.set_index("run_id")
        run_id = st.selectbox("Chọn lần chạy", selected.run_id.tolist())
        path = Path(lookup.loc[run_id, "path"])
        saved = read_run(path)
        st.write({"status": saved["metadata"]["status"],
                  "reason": saved["metadata"]["termination_reason"],
                  "source_sha256": saved["metadata"].get("code_version", {}).get("sha256")})
        image = path / "trajectory.png"
        if image.is_file():
            st.image(str(image), caption="Đường bay và ground truth mô phỏng; không phải quan sát camera thật.")
        telemetry = pd.DataFrame(saved["telemetry"])
        if not telemetry.empty:
            for name in ("time_s", "battery_wh", "coverage", "weighted_coverage", "environment_risk_at_uav"):
                telemetry[name] = pd.to_numeric(telemetry[name], errors="coerce")
            st.subheader("Pin còn lại (Wh) theo thời gian mô phỏng (s)")
            st.line_chart(telemetry, x="time_s", y="battery_wh")
            st.subheader("Coverage (tỷ lệ 0–1) theo thời gian mô phỏng (s)")
            st.line_chart(telemetry, x="time_s", y=["coverage", "weighted_coverage"])
            st.subheader("Risk môi trường tại UAV (0–1) theo thời gian mô phỏng (s)")
            st.line_chart(telemetry, x="time_s", y="environment_risk_at_uav")
            st.caption("Nguồn: telemetry.csv của run được chọn, toàn thời gian nhiệm vụ. "
                       "Risk AI chưa có vẫn để trống, không dùng thay risk môi trường.")
            st.dataframe(telemetry, hide_index=True, use_container_width=True)
        if (saved["summary"] or {}).get("replan_events"):
            st.subheader("Re-plan bằng luật: vị trí/pin/coverage trước và sau")
            st.dataframe(pd.json_normalize(saved["summary"]["replan_events"]),hide_index=True,use_container_width=True)
        if saved["metadata"]["status"]=="not_launched":
            st.warning("Không cất cánh: envelope gió vượt giới hạn mô phỏng. Không coi distance=0 là tối ưu.")
        with st.expander("Cấu hình và kết quả gốc"):
            st.json(saved["metadata"])
            st.json(saved["summary"])

    with replay_tab:
        st.subheader("Phát lại bản đồ theo từng bước đã ghi")
        st.caption(f"Run: {run_id}. Đổi run tại tab Chi tiết lần chạy. "
                   "Xanh nhạt: đã quét; đỏ: risk đang hoạt động; đen: vật cản; sao: nạn nhân đã tìm thấy.")
        if (saved["metadata"].get("config",{}).get("uav",{}).get("scan_radius") is None
                or "base_station" not in saved["environment"]):
            st.info("Archive cũ thiếu cấu hình quét/trạm để dựng replay chính xác.")
        elif not saved["telemetry"]:
            st.info("Chưa có telemetry để phát lại.")
        else:
            last=len(saved["telemetry"])-1
            step=st.slider("Bước phát lại",0,last,last,key="replay_"+run_id) if last else 0
            row=saved["telemetry"][step]
            st.write({"time_s":float(row["time_s"]),"phase":row["phase"],
                      "battery_wh":float(row["battery_wh"]),"coverage":float(row["coverage"]),
                      "active_event_ids":json.loads(row["active_event_ids"] or "[]")})
            figure=plot_replay(saved,step)
            try:
                st.pyplot(figure)
            finally:
                plt.close(figure)
            timeline=event_timeline(saved)
            if timeline:
                st.dataframe(pd.DataFrame(timeline),hide_index=True,use_container_width=True)
            st.caption("Nguồn: environment.json và telemetry.csv. Đây là ground truth mô phỏng tại "
                       "ranh giới hành động, không nội suy bay liên tục. start/end là lịch thật; "
                       "first_observed là lần ghi sau hành động, có thể trễ hoặc chưa quan sát. "
                       "end trống nghĩa là không kết thúc. Risk AI chưa có; re-plan bằng luật xem ở summary.")
            st.caption("Gió dùng góc FROM của lưới: 0=+x, 90=+y, y tăng xuống; mũi tên chỉ chiều "
                       "gió thổi tới. Replay giữ hình học risk theo phiên bản archive.")


if __name__ == "__main__":
    main()
