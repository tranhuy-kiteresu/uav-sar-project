"""Build traceable report figures and results from frozen, already evaluated artifacts."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import sys
import textwrap
import re

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "dashboard"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np
import pandas as pd
from uav_sar.experiments.run_store import read_run
from presentation import route_figure

SEARCH = ROOT / "data/scenarios_output/assignment_evaluation_20261107_v1"
RISK = ROOT / "data/risk_dataset/processed/operational_v1/20261107T074324_080082Z_50d0dc11"
OUT = ROOT / "docs/report"
NAMES = {"m2": "Quét zíc-zắc + A*", "belief_search": "Tìm kiếm theo niềm tin"}
MODEL_NAMES = {"decision_tree": "Decision Tree", "random_forest": "Random Forest", "xgboost": "XGBoost", "rule": "Luật tạo nhãn"}
COLORS = ["#64748b", "#0f766e"]


def require(condition: bool, message: str) -> None:
    """Stop report generation when evidence is inconsistent."""
    if not condition:
        raise ValueError(message)


def digest(path: Path) -> str:
    """Fingerprint an input without changing it."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vn(value: float, digits: int = 2) -> str:
    """Format decimal measurements for the Vietnamese report."""
    return f"{value:.{digits}f}".replace(".", ",")


def clean_prose(text: str) -> str:
    """Space scientific notation in prose while preserving code and link targets."""
    parts = re.split(r"(```[\s\S]*?```|`[^`]+`|!?\[[^\]]*\]\([^)]*\))", text)
    for i in range(0, len(parts), 2):
        part = parts[i]
        terms = r"AI|ML|XGB|RF|DT|GA|GPS|CPU|RNG|Critical|High|Low|Medium|mission|train|test|validation|dataset|pilot|seed|model"
        part = re.sub(r"(?<=[a-zà-ỹ])(?=AI|ML|XGB|RF|DT|GA|GPS|CPU|RNG|Critical|High|Low|Medium|M[1-4]|P[1-3]|S0[1-7])", " ", part)
        part = re.sub(r"\b(" + terms + r")(?=[a-zà-ỹ])", r"\1 ", part)
        part = re.sub(r"(?<=[a-zà-ỹ])(?=AI\b|ML\b|XGB\b|RF\b|GA\b|GPS\b|CPU\b|Critical\b|High\b|Low\b|Medium\b)", " ", part)
        part = re.sub(r"(?<=[a-zà-ỹ])(?=\d)|(?<=CI)(?=\d)", " ", part)
        part = re.sub(r"(?<=\d)(?=[A-Za-zÀ-ỹ])|(?<=%)(?=[a-zà-ỹ])", " ", part)
        part = re.sub(r"\b([23]) D\b", r"\1D", part)
        part = re.sub(r"\bv (\d)", r"v\1", part)
        part = re.sub(r"\b(model|mission|dataset|seed|test|train|pilot) s\b", r"\1s", part)
        part = part.replace("macroF1", "macro F1")
        parts[i] = part
    result = "".join(parts)
    lines = []
    for line in result.splitlines():
        if line.startswith("- ") and lines and lines[-1] and not lines[-1].startswith("- "):
            lines.append("")
        lines.append(line)
    return "\n".join(lines) + "\n"


def write_json(path: Path, value: dict) -> None:
    """Write a derived report artifact, never a simulation artifact."""
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def save_figure(fig, name: str, source: str) -> None:
    """Export a labeled publication image with explicit evidence scope."""
    fig.text(.5, .015, textwrap.fill(source, width=125), ha="center", fontsize=9, color="#475569")
    fig.tight_layout(rect=(0, .11, 1, 1))
    fig.savefig(OUT / "figures" / name, dpi=180, facecolor="white")
    plt.close(fig)


def main() -> int:
    """Validate frozen evidence and derive reproducible reporting outputs only."""
    inputs = {}
    def track(path):
        inputs[path.relative_to(ROOT).as_posix()] = digest(path)
        return path
    def read(path):
        return json.loads(track(path).read_text(encoding="utf-8"))
    audit = read(SEARCH / "collection_audit.json")
    search_report = read(SEARCH / "search_report.json")
    manifest = read(SEARCH / "manifest.json")
    run_report = read(SEARCH / "report.json")
    risk = read(RISK / "report.json")
    risk_manifest = read(RISK / "manifest.json")
    missions = read(RISK / "test_mission_audit.json")
    require(audit["passed"] and run_report["source_unchanged"] and not run_report["python_errors"], "Search collection gate failed")
    for folder, info in ((SEARCH, manifest), (RISK, risk_manifest)):
        require(digest(track(folder / "source_snapshot.zip")) == info["source_snapshot"]["sha256"], "Source ZIP hash mismatch")
    dataset = pd.read_csv(track(RISK / "dataset.csv"))
    require(digest(RISK / "dataset.csv") == risk["dataset_sha256"], "Risk dataset hash mismatch")
    predictions = pd.read_csv(track(RISK / "models/test_predictions.csv"))
    require(digest(RISK / "models/test_predictions.csv") == missions["source_predictions_sha256"], "Prediction hash mismatch")
    require(dataset.groupby("mission_id").split.nunique().max() == 1, "Mission leakage")
    require(dataset.groupby("split").mission_id.nunique().to_dict() == risk["split_missions"], "Mission count mismatch")
    require(len(predictions) == risk["split_rows"]["test"], "Test row count mismatch")
    require(risk["selected_model"] == max(risk["validation"], key=lambda key: risk["validation"][key]["macro_f1"]), "Model selection differs from validation")
    rows, pairs = [], {}
    for marker in sorted(SEARCH.glob("runs/*/*/metadata.json")):
        for name in ("metadata.json", "environment.json", "summary.json", "telemetry.csv", "scan_events.jsonl"):
            track(marker.parent / name)
        saved = read_run(marker.parent)
        meta, summary = saved["metadata"], saved["summary"]
        require(not summary.get("partial", True), "Partial search outcome")
        seed, method = meta["seeds"]["environment"], meta["method"]
        pairs.setdefault(seed, {})[method] = (marker.parent, saved)
        rows.append({"seed": seed, "method": method, "path": marker.parent, "summary": summary})
    require(len(rows) == manifest["expected_runs"] == audit["runs"], "Attempt count mismatch")
    require(set(pairs) == set(manifest["seeds"]), "Environment seed mismatch")
    for seed, pair in pairs.items():
        require(set(pair) == set(NAMES), "Incomplete pair")
        require(pair["m2"][1]["metadata"]["pair_key"] == pair["belief_search"][1]["metadata"]["pair_key"], "Different paired worlds")
    for method in NAMES:
        part = [r["summary"] for r in rows if r["method"] == method]
        mean = float(np.mean([s["victims_found"] / s["victims_total"] for s in part]))
        require(np.isclose(mean, search_report["groups"][method]["mean_victim_found_ratio"]), "Detection summary mismatch")
        require(all(s["returned_with_reserve"] for s in part), "Return claim mismatch")
        for key in ("time_s", "distance_m", "energy_used_wh"):
            require(np.isclose(np.mean([s[key] for s in part]), audit["aggregate"][method][key]["mean"]), "Aggregate mismatch: " + key)
    for model, metrics in risk["test_models"].items():
        truth = predictions.target_class.to_numpy()
        pred = predictions[model].to_numpy()
        require(int(((truth == 3) & (pred != 3)).sum()) == metrics["critical_misses"], "Critical miss count mismatch")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "figures").mkdir(exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    methods = list(NAMES)
    groups = search_report["groups"]
    aggregates = audit["aggregate"]
    source = "Nguồn: SAR-P12-EVAL · 30 cặp nhiệm vụ S01 không gió · Dữ liệu mô phỏng"
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.5))
    means = [100 * groups[m]["mean_victim_found_ratio"] for m in methods]
    errors = [100 * groups[m]["sample_std"] for m in methods]
    axes[0].bar([NAMES[m] for m in methods], means, yerr=errors, capsize=6, color=COLORS)
    axes[0].set(ylim=(0, 110), yticks=range(0, 101, 20), ylabel="Nạn nhân duy nhất được phát hiện (%)", xlabel="Chính sách tìm kiếm", title="Tỷ lệ phát hiện: trung bình ± độ lệch chuẩn")
    for i, value in enumerate(means):
        axes[0].text(i, value + errors[i] + 3, f"{value:.2f}%", ha="center")
    counts = [aggregates[m]["all_victims_found"] for m in methods]
    axes[1].bar([NAMES[m] for m in methods], counts, color=COLORS)
    axes[1].set(ylim=(0, 34), ylabel="Số nhiệm vụ (trên 30)", xlabel="Chính sách tìm kiếm", title="Nhiệm vụ phát hiện đủ 8 nạn nhân")
    for i, value in enumerate(counts):
        axes[1].text(i, value + .6, f"{value}/30", ha="center")
    save_figure(fig, "search_detection.png", source + " · Thanh sai số là SD, không phải khoảng tin cậy")
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.5))
    for ax, field, title, unit in ((axes[0], "time_s_mean_reached_only", "Thời gian đến mốc phát hiện 50% nạn nhân", "Thời gian mô phỏng (giây)"),
                                   (axes[1], "energy_wh_mean_reached_only", "Năng lượng đến mốc phát hiện 50% nạn nhân", "Năng lượng tiêu thụ (Wh)")):
        values = [aggregates[m]["thresholds"]["0.5"][field] for m in methods]
        ax.bar([NAMES[m] for m in methods], values, color=COLORS)
        ax.set(ylabel=unit, xlabel="Chính sách tìm kiếm", title=title, ylim=(0, max(values)*1.2))
        for i, value in enumerate(values):
            ax.text(i, value + max(values)*.03, f"{value:.2f}", ha="center")
    save_figure(fig, "search_matched_target.png", source + " · Trung bình 30 nhiệm vụ mỗi phương pháp; đủ 30/30 cặp đạt mốc 50% · Chi phí đến mốc chưa gồm toàn bộ chặng về")
    model_keys = [*risk["test_models"], "rule"]
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.5))
    for ax, key, title in ((axes[0], "macro_f1", "F1 macro trên tập kiểm thử"), (axes[1], "critical_recall", "Recall lớp Critical trên tập kiểm thử")):
        values = [(risk["test_rule"] if m == "rule" else risk["test_models"][m])[key] for m in model_keys]
        ax.bar([MODEL_NAMES[m] for m in model_keys], values, color=["#64748b", "#64748b", "#b45309", "#334155"])
        ax.set(ylim=(0, 1.14), ylabel="Giá trị (0–1)", xlabel="Mô hình / đối chứng", title=title)
        ax.tick_params(axis="x", rotation=12)
        for i, value in enumerate(values):
            ax.text(i, value + .025, f"{value:.3f}", ha="center")
    save_figure(fig, "operational_risk_models.png", "Nguồn: operational-current-state-v1 · 60 mission test / 3.600 quan sát · XGBoost chọn trên validation; luật tạo nhãn là đối chứng oracle")
    selected = risk["test_models"][risk["selected_model"]]
    matrix = np.array(selected["confusion_matrix"])
    fig, ax = plt.subplots(figsize=(7.5, 5.7))
    im = ax.imshow(matrix, cmap="Blues")
    ax.set(xticks=range(4), yticks=range(4), xticklabels=["Low", "Medium", "High", "Critical"], yticklabels=["Low", "Medium", "High", "Critical"], xlabel="Lớp dự đoán của XGBoost", ylabel="Lớp thật theo luật tạo nhãn", title="Ma trận nhầm lẫn XGBoost: 201 mẫu Critical bị dự đoán High")
    for i in range(4):
        for j in range(4):
            ax.text(j, i, str(matrix[i, j]), ha="center", va="center", color="white" if matrix[i, j] > matrix.max()/2 else "black")
    fig.colorbar(im, ax=ax, label="Số quan sát")
    save_figure(fig, "operational_confusion_matrix.png", "Nguồn: test cố định operational-current-state-v1 · 3.600 quan sát thuộc 60 nhiệm vụ · Không tune lại theo test")
    first_seed = min(pairs)
    a, b = [pairs[first_seed][m][1] for m in methods]
    fig = route_figure(a, b)
    fig.set_size_inches(9, 8)
    ax = fig.axes[0]
    ax.set_title(f"Cặp minh họa {first_seed}: A = M2; B = tìm kiếm theo niềm tin", fontsize=11)
    handles, labels = ax.get_legend_handles_labels()
    legend = [Patch(color="#f8ddb4", label="P1: có nạn nhân ẩn"),
              Patch(color="#e4ece5", label="P2: có thể có nạn nhân"),
              Patch(color="#f0f4f7", label="P3: không có nạn nhân"),
              Patch(color="#273b49", label="Vật cản")]
    ax.legend(handles=legend + handles, loc="upper center", bbox_to_anchor=(.5, -.14), ncol=3, frameon=False, fontsize=8)
    save_figure(fig, "demo_route_overlay.png", f"Minh họa seed {first_seed}: cùng thế giới, chỉ hiện nạn nhân đã phát hiện · Không thay thế kết quả 30 cặp")
    fig, ax = plt.subplots(figsize=(9, 4.8))
    for method, saved, color in zip(methods, (a, b), COLORS):
        ax.plot([float(r["time_s"]) for r in saved["telemetry"]], [float(r["battery_wh"]) for r in saved["telemetry"]], label=NAMES[method], color=color, linewidth=3 if method == "m2" else 1.4)
    cfg = a["metadata"]["config"]
    reserve = cfg["battery"]["capacity_wh"] * cfg["battery"]["reserve_ratio"]
    ax.axhline(reserve, linestyle="--", color="#b45309", label=f"Dự trữ cấu hình: {reserve:.0f} Wh")
    ax.set(xlabel="Thời gian mô phỏng (giây)", ylabel="Pin còn lại (Wh)", title=f"Diễn biến pin của cặp minh họa seed {first_seed}", ylim=(0, cfg["battery"]["capacity_wh"]*1.04))
    ax.legend(loc="best")
    save_figure(fig, "demo_battery.png", source + f" · Cặp đầu tiên seed {first_seed}; không phải trường hợp được chọn vì đẹp nhất")
    demo = {"selection": "first registered environment seed, illustrative only", "seed": first_seed, "study_code": "SAR-P12-EVAL", "runs": {}}
    for method, saved in zip(methods, (a, b)):
        s = saved["summary"]
        demo["runs"][method] = {"run_id": saved["metadata"]["run_id"], "path": pairs[first_seed][method][0].relative_to(ROOT).as_posix(), "victims_found": s["victims_found"], "victims_total": s["victims_total"], "coverage": s["coverage"], "status": s["status"], "returned_with_reserve": s["returned_with_reserve"]}
    write_json(OUT / "demo_manifest.json", demo)
    with (OUT / "search_results.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["method", "attempted_missions", "detection_mean_percent", "detection_sd_pp", "all_victims_found_missions", "completed_coverage_and_return_missions", "returned_with_reserve_missions", "total_energy_wh_mean", "total_time_s_mean", "time_to_50_percent_s_mean", "energy_to_50_percent_wh_mean"])
        writer.writeheader()
        for m in methods:
            g, ag = groups[m], aggregates[m]
            writer.writerow(dict(method=m, attempted_missions=g["attempted"], detection_mean_percent=100*g["mean_victim_found_ratio"], detection_sd_pp=100*g["sample_std"], all_victims_found_missions=ag["all_victims_found"], completed_coverage_and_return_missions=ag["statuses"].get("completed", 0), returned_with_reserve_missions=g["returned_with_reserve_count"], total_energy_wh_mean=ag["energy_used_wh"]["mean"], total_time_s_mean=ag["time_s"]["mean"], time_to_50_percent_s_mean=ag["thresholds"]["0.5"]["time_s_mean_reached_only"], energy_to_50_percent_wh_mean=ag["thresholds"]["0.5"]["energy_wh_mean_reached_only"]))
    with (OUT / "operational_ai_results.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["model", "selected_on_validation", "test_macro_f1", "test_critical_recall", "critical_rows_missed", "critical_episodes_missed", "critical_missions_entirely_missed", "false_alert_seconds"])
        writer.writeheader()
        for m in model_keys:
            v = risk["test_rule"] if m == "rule" else risk["test_models"][m]
            writer.writerow(dict(model=m, selected_on_validation=m==risk["selected_model"], test_macro_f1=v["macro_f1"], test_critical_recall=v["critical_recall"], critical_rows_missed=v["critical_misses"], critical_episodes_missed=v["episodes"]["missed_critical_episodes"], critical_missions_entirely_missed=missions["models"][m]["missions_with_all_critical_samples_missed"], false_alert_seconds=v["episodes"]["false_alert_seconds"]))
    delta = search_report["mean_paired_delta"] * 100
    low, high = [v*100 for v in search_report["paired_bootstrap_95"]]
    effect = audit["matched_thresholds"]["0.5"]["candidate_minus_baseline_mean"]
    report = f"""# Báo cáo nghiên cứu: AI đánh giá rủi ro và tối ưu tìm kiếm UAV

## Tóm tắt

Nghiên cứu xây dựng một UAV mô phỏng trên bản đồ mặt phẳng để tìm nạn nhân ẩn
trong vùng ưu tiên, đồng thời hỗ trợ người điều khiển đánh giá rủi ro vận hành.
Thực nghiệm SAR-P12-EVAL trên 30 cặp thế giới S01 cho tỷ lệ phát hiện trung bình
{vn(means[0])}% với quét zíc-zắc và {vn(means[1])}% với tìm kiếm theo niềm tin.
Đến cùng mốc phát hiện 50% nạn nhân, phương pháp niềm tin giảm trung bình
{vn(-effect['time_s'])} giây và {vn(-effect['energy_used_wh'])} Wh trên 30 cặp.
Năng lượng toàn chuyến hơi tăng; chưa chứng minh tối ưu toàn cục.

Nhánh AI vận hành dùng 12.600 quan sát tổng hợp từ 210 nhiệm vụ. XGBoost được
chọn theo validation, nhưng test bỏ sót {selected['critical_misses']}/806 quan sát
Critical; chưa chứng minh lợi ích hơn luật tạo nhãn. Hệ thống cung cấp cảnh báo
và khuyến nghị cho người điều khiển, không dùng AI để tự phát lệnh bay.

## 1. Mục tiêu và phạm vi đề bài 21–26

Mô hình hóa khu vực phẳng; phân vùng P1/P2/P3; chọn quỹ đạo tìm kiếm; đánh giá
kết quả và thời gian; tạo dataset vận hành; AI phân hạng và đề xuất xử lý.
Nhánh mục tiêu được chọn là tìm kiếm nạn nhân, không tuyên bố đã triển khai dò mìn.
Một UAV, một lần bay mỗi run, độ cao cố định; vị trí nạn nhân chỉ được biết sau
quan sát. Địa hình3D, camera phát hiện người thật và M4 tự điều khiển nằm ngoài
phạm vi bằng chứng hiện tại. Hạn nộp đã cập nhật:03/12/2026.

Câu hỏi nghiên cứu tìm kiếm: cùng thế giới, cảm biến, vật lý và ngân sách, thay
chính sách chọn nơi quan sát có cải thiện tỷ lệ phát hiện và chi phí đến cùng mốc?
Câu hỏi AI: các mô hình DT/RF/XGB học phân hạng trạng thái hiện tại theo bộ ngưỡng
mô phỏng tốt đến đâu, đặc biệt khi gặp Critical? Đây không phải dự báo tai nạn thật.

## 2. Mô hình nhiệm vụ và phương pháp

Bản đồ40×40 ô, mỗi ô10m; vật cản và các vùng ưu tiên được sinh có seed.
Mỗi thành phần P1 liên thông bốn hướng trên ô trống có ít nhất một nạn nhân ẩn;
P2 có thể có; P3 không có. P3 được phép bay qua, không là vật cản. Có8 nạn nhân
mỗi thế giới. Planner nhận bản đồ/vùng ưu tiên và quan sát, không nhận tọa độ
nạn nhân ẩn. Quy tắc đặt có khoảng cách tối thiểu tạo thêm phụ thuộc không gian.

Quy trình: cấu hình → môi trường → chọn mục tiêu → tìm đường nối → kiểm tra
bước tới, đường về và dự trữ → bay/quét → cập nhật quan sát → lưu dữ liệu.
M1 chọn điểm ngẫu nhiên; M2 quét zíc-zắc; GA tối ưu danh sách waypoint; A* nối
các điểm theo chi phí lưới đã công bố. A* không tự chọn thứ tự tìm kiếm phủ vùng.
GA là heuristic và kết quả mới ở báo cáo này không được gán thành lợi ích của GA.

Đối chứng chính là M2 với tìm kiếm theo niềm tin. Niềm tin được khởi tạo từ prior
P1/P2, cập nhật sau quan sát âm tính/phát hiện và chọn điểm có độ lợi phát hiện
kỳ vọng trên Wh. Mỗi lựa chọn phải còn khả năng về với dự trữ và trong deadline.
Xấp xỉ Bernoulli độc lập chưa điều kiện hóa đầy đủ bảo đảm có người ở từng P1.

Thông số chung: pin80Wh, dự trữ20%, tốc độ5m/s, quét1s mỗi hành động, bán kính
quét1 ô, xác suất phát hiện giả định0,85, ngân sách900s. Thực thi hiện vẫn tính
bay+quét cho các bước, kể cả đường về; quét khởi tạo có chi phí miễn phí theo
quy ước lịch sử. Hai phương pháp dùng cùng quy ước này.

Coverage là tỷ lệ ô mục tiêu P1/P2 đã được cảm biến bao phủ, không phải tỷ lệ
nạn nhân tìm thấy. `completed` yêu cầu bao phủ hết vùng mục tiêu và về trạm.
`returned_early` có thể xảy ra dù tìm đủ người vì còn ô mục tiêu chưa được bao phủ.

## 3. Thiết kế và tính tái lập

Pilot96010/96011 kiểm tra bộ thu dữ liệu. Pilotđầu có1 lỗi ghi file Windows;
giữ nguyên lịch sử, sửa ghi file và kiểm tra lại pilot trước evaluation.
Evaluation dùng đủ30 seed6100–6129, mỗi seed chạy hai phương pháp, không thay seed
hoặc loại lần về sớm. Seed môi trường, planner và cảm biến được tách; nhiễu phát
hiện được khóa theo cơ hội quan sát tương ứng, không theo thứ tự gọi RNG chung.

Dữ liệu lưu theo run_id: metadata, môi trường, telemetry, summary, ảnh đường bay,
scan events và packet vận hành. Cùng cặp có cùng pair_key; nguồn ZIP và cấu hình
được chụp trước thu thập. Audit đạt60/60 run,17.375 scan events,17.463 telemetry,
đồng hồ nhất quán, pin không âm, P3 rỗng và chi phí dự đoán/thực thi phù hợp.
Validation6200–6229 chưa mở, không dùng để chỉnh tham số trong báo cáo này.

Đơn vị thống kê là cặp seed môi trường. Báo trung bình±SD giữa nhiệm vụ và CI95%
bootstrap theo cặp cho chênh lệch tỷ lệ phát hiện. SD không phải CI. Mốc chưa đạt
được giữ thiếu/kiểm duyệt, không gán thời gian0. Thời gian mốc là thời gian nhiệm
vụ mô phỏng, không cộng CPU lập kế hoạch; latencyCPU được báo riêng.

## 4. Kết quả tìm kiếm

![Tỷ lệ phát hiện và số nhiệm vụ tìm đủ người](figures/search_detection.png)

M2: {vn(means[0])}±{vn(errors[0])}% nạn nhân; tìm đủ8 người ở8/30 nhiệm vụ.
Niềm tin: {vn(means[1])}±{vn(errors[1])}%; tìm đủ8 người ở29/30 nhiệm vụ.
Chênh lệch theo cặp+{vn(delta)} điểm phần trăm, CI95% bootstrap
[{vn(low)};{vn(high)}] điểm phần trăm trong tập điều kiện mô phỏng này.

Bao phủ P1/P2 trung bình77,60%→99,37%. Hoàn thành bao phủ và về trạm2/30→15/30;
returned_early28/30→15/30. Cả hai về có dự trữ30/30. Không sửa trạng thái về sớm
thành hoàn thành để đồng nhất với tỷ lệ phát hiện cao.

![Chi phí đến cùng mức tìm kiếm](figures/search_matched_target.png)

Tại mốc50% nạn nhân, cả30 cặp đều đạt: M2 trung bình450,50s và17,97Wh; niềm tin
206,80s và8,25Wh. Chênh lệch theo cặp: {vn(effect['time_s'])}s,
{vn(effect['energy_used_wh'])}Wh, {vn(effect['distance_m'])}m. Đây là chi phí đến
mốc phát hiện; chưa bao gồm toàn bộ chặng về sau mốc. Mốc75% có18 cặp cùng đạt;
mốc100% chỉ8 cặp cùng đạt. Không dùng trung bình nhóm đạt để suy diễn cho toàn bộ
30 cặp ở hai mốc sau, vì có sai lệch lựa chọn do điều kiện đạt mục tiêu.

Toàn chuyến M2→niềm tin: quãng đường3046,26±64,53→3031,33±21,06m;
thời gian894,28±17,08→898,40±3,02s; năng lượng35,678±0,685→35,810±0,118Wh.
Như vậy năng lượng toàn chuyến tăng khoảng0,132Wh, không có kết luận tiết kiệm
năng lượng toàn chuyến. CPU lập kế hoạch cộng dồn trung bình0,042→5,656s/nhiệm vụ
trong đợt hai worker; không là latency của một lần re-plan hay deadline UAV thật.

Kết luận được hỗ trợ: chính sách niềm tin cải thiện phát hiện và đạt mức50% nhanh,
ít chi phí hơn trên S01 đã thử. Chưa hỗ trợ kết luận GA tốt hơn, AI cải thiện
điều phối, hoặc phương pháp tốt hơn trong mọi môi trường động.

## 5. Dataset và đánh giá AI vận hành

Protocol `operational-current-state-v1`, tách biệt AIv2 dự báo phơi nhiễm môi trường
15giây trước đây. Chín đầu vào: độ cao, khoảng cách điều khiển, áp suất, nhiệt độ,
gió, tỷ lệ pin, mức tiêu hao, tình trạng động cơ và GPS. Nhãn hiện tại là mức cao
nhất theo ngưỡng vận hành giả định. Không dùng ID, seed hoặc nhãn tương lai làm
đặc trưng. Áp suất theo khí quyển tham chiếu và sai lệch tổng hợp; độ cao cố định
trong mỗi nhiệm vụ mặt phẳng. Dataset này là các chuỗi tổng hợp, không được mô tả
là12.600 quan sát lấy hoàn toàn từ log chuyến bay tìm kiếm hoặc UAV thật.

120 missiontrain/7.200hàng;30validation/1.800hàng;60test/3.600hàng.
Train7100–7219,validation7300–7329,test7600–7659. Dải7400đã được dùng một phần
trong fixture ban đầu nên giữ làm development; test chính thức mới đăng ký trước
huấn luyện. Fixture nay dùng seed kỹ thuật riêng. Không chia ngẫu nhiên từng hàng.

Chọn mô hình theo macroF1 validation: DT0,9149, RF0,9174, XGB0,9283.
Giữ lựa chọn XGB trước mở test, dù RF cao hơn trên test. Test đã xem không được
coi là bộ mới chưa biết để tiếp tục lựa chọn hoặc chỉnh tham số.

![So sánh mô hình và luật tạo nhãn](figures/operational_risk_models.png)

TestDT: F1={vn(risk['test_models']['decision_tree']['macro_f1'],4)},Criticalrecall97,15%,bỏ23mẫu.
RF: F1={vn(risk['test_models']['random_forest']['macro_f1'],4)},recall97,27%,bỏ22mẫu.
XGB đã chọn: F1={vn(selected['macro_f1'],4)},recall{vn(selected['critical_recall']*100)}%,bỏ201/806mẫu.
Luật tạo nhãn:F1=1 vì chính luật định nghĩa target, không chứng minh an toàn thật.

![Nhầm lẫn XGBoost trên test](figures/operational_confusion_matrix.png)

201 mẫuCritical bị XGB dự đoánHigh. Model bỏ sót6/74 đợtCritical liên tiếp và bỏ
mọi quan sátCritical ở3/54 nhiệm vụ cóCritical.74 đợt có tương quan trong60 nhiệm
vụ; không coi74đợt hoặc3.600hàng là các đơn vị độc lập. Báo độngHigh/Critical giả
trên26/1.832mẫuLow/Medium;260giây theo quy ước mỗi hàng đại diện10giây. Xác suất
chưa hiệu chuẩn, không phải xác suất tai nạn.

Kết luận AI: đã thực hiện phân hạng/cảnh báo/khuyến nghị, nhưng chưa chứng minh
ưu thế so luật hoặc cải thiện nhiệm vụ. Giao diện hiển thị riêng AI và ngưỡng;
cảnh báo tổng hợp lấy mức cao hơn. Ngưỡng chặn AI bỏ quaCritical quan sát được
không phải thành tích thuầnML và không bảo đảm phát hiện nguy hiểm chưa mô hình hóa.

## 6. Giới hạn và thảo luận

Phân tích đầy đủ: [limitations.md](limitations.md). Những giới hạn chính:
- Vật lý lưới2D chưa có gia tốc/đổi hướng/địa hình3D và hiệu chuẩn năng lượng thật.
- P_D=0,85 không đổi, vùng quét hình học và detector tổng hợp chưa đại diện camera thật.
- Bằng chứng mới là S01; các validation động cũ có quy tắc vùng khác, không gộp
  chúng để tuyên bố đã kiểm chứng đồng thời P1/P2 mới và môi trường động.
- Ngân sách900s, pin80Wh và8nạn nhân là giả định nghiên cứu, không là chuẩn SAR chung.
- Niềm tin độc lập chưa mô hình hóa đầy đủ bảo đảm P1 và phụ thuộc giữa nạn nhân.
- GA/A* không tạo bằng chứng tối ưu năng lượng toàn cục hoặc optimalitygap.
- Dữ liệu AI/nhãn từ luật có nguy cơ học lại luật; bộ test cùng cơ chế sinh không
  thay thế kiểm thử thiết bị hoặc chuyển miền. Không có nhãn tai nạn tương lai.
- Kết quả AI chưa đạt phải giữ nguyên; suy luận nguyên nhân cần phân tích riêng,
  không khẳng định domainshift/cảm biến gây201miss nếu chưa có kiểm chứng tương ứng.

## 7. Kết luận và phạm vi đóng góp

Đã triển khai chuỗi mô phỏng, ghi/đọc lịch sử, đối chứng có kiểm soát và giao diện
hỗ trợ người điều khiển theo yêu cầu21–26. Đóng góp thực nghiệm hiện tại là cải
thiện tìm kiếm của chính sách niềm tin trongS01 và báo cáo rõ đánh đổi toàn chuyến.
NhánhAI chứng minh quy trình dataset/selection/evaluation và đầu ra khuyến nghị;
kết quả âm tính về Critical được công bố, chưa cho AI tự điều khiểnM4.

Không dùng tỷ lệ hoàn thiện90% tự ước lượng hoặc số testpass làm chỉ số hiệu quả
nghiên cứu. Không tuyên bố sẵn sàng UAV thật. Báo cáo này không thay thế quy định
của cơ sở đào tạo về định dạng, trích dẫn hoặc độ dài bài nộp.

## 8. Nguồn bằng chứng và đọc lại

- SAR-P12-EVAL: `{SEARCH.relative_to(ROOT).as_posix()}`; manifest/report/search_report/collection_audit.
- AI vận hành: `{RISK.relative_to(ROOT).as_posix()}`; manifest/report/models/test_predictions và test_mission_audit.
- Bảng số liệu: [search_results.csv](search_results.csv), [operational_ai_results.csv](operational_ai_results.csv).
- Mã/hash đầu vào: [evidence_manifest.json](evidence_manifest.json).
- Cặp demo: [demo_manifest.json](demo_manifest.json), chọn seedđầu6100, không chọn vì kết quả đẹp.
- Quy tắc giới hạn/ngưỡng: [assignment.yaml](../../configs/assignment.yaml) và [risk_operational.yaml](../../configs/risk_operational.yaml).
- Hướng dẫn thực thi: [../assignment_implementation.md](../assignment_implementation.md).

Từ thư mục gốc chạy `python -B scripts/build_research_report.py` để dựng lại báo cáo
số liệu/hình từ artifact đã lưu, không mô phỏng hoặc huấn luyện lại. Các tài liệu
phân tích giới hạn và lời thuyết trình được biên soạn riêng, không ghi đè bởi lệnh này.
"""
    (OUT / "research_report.md").write_text(clean_prose(report), encoding="utf-8")
    require(all(digest(ROOT / name) == value for name, value in inputs.items()), "An input changed during reporting")
    outputs = [OUT / "research_report.md", OUT / "demo_manifest.json", OUT / "search_results.csv", OUT / "operational_ai_results.csv", *[OUT / "figures" / name for name in ("search_detection.png", "search_matched_target.png", "operational_risk_models.png", "operational_confusion_matrix.png", "demo_route_overlay.png", "demo_battery.png")]]
    outputs.extend(p for p in (OUT / "README.md", OUT / "limitations.md", ROOT / "docs/slides/presentation_script.md", ROOT / "docs/slides/demo_runbook.md") if p.exists())
    result = {"generator": {"file": "scripts/build_research_report.py", "sha256": digest(Path(__file__))}, "search_study_code": "SAR-P12-EVAL", "risk_protocol": risk["protocol"], "input_sha256": inputs,
              "output_sha256": {p.relative_to(ROOT).as_posix(): digest(p) for p in outputs},
              "inputs_unchanged": True, "simulation_rerun": False, "models_retrained": False,
              "search_holdout_opened": False, "selected_model_preserved": risk["selected_model"],
              "validation": "raw summaries, paired keys, mission splits, Critical misses and frozen input hashes cross-checked"}
    write_json(OUT / "evidence_manifest.json", result)
    print(json.dumps({"report": str(OUT / "research_report.md"), "figures": 6, "validated_runs": len(rows), "inputs_unchanged": True}, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
