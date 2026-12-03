"""Read-only presentation of archived flights with explicit units and missing values."""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import altair as alt
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from uav_sar.utils.config import load_yaml
from matplotlib.colors import ListedColormap
from matplotlib.collections import LineCollection
from matplotlib.patches import Patch

METHODS = {
    "belief_search": "Tìm kiếm theo xác suất nạn nhân",
    "greedy": "Chọn điểm gần nhất", "m1": "Tìm kiếm ngẫu nhiên",
    "m2": "Quét zíc-zắc + tìm đường", "m3": "Tối ưu di truyền (GA)",
    "row_order": "Quét theo hàng", "row_random": "Đảo ngẫu nhiên điểm quét",
    "row_rule": "Quét theo hàng + ứng phó sự cố", "ga_rule": "GA + ứng phó sự cố",
    "m4": "GA + AI (thử nghiệm)",
}
STATUSES = {
    "completed": "Hoàn thành nhiệm vụ", "returned_early": "Về trạm sớm",
    "failed": "Nhiệm vụ phải dừng", "error": "Gián đoạn mô phỏng",
    "interrupted": "Đã bị ngắt", "running": "Chưa chốt kết quả",
    "not_launched": "Chưa cất cánh",
}
REASONS = {
    "belief_no_affordable_gain": "Không còn vùng có độ lợi phát hiện đạt ngưỡng trong pin và thời gian cho phép.",
    "belief_decision_limit": "Đã đạt giới hạn số quyết định của thí nghiệm tìm kiếm.",
    "coverage_complete_and_returned": "Đã quét hết mục tiêu và về trạm.",
    "return_reserve_triggered": "Về sớm để giữ năng lượng dự trữ.",
    "return_time_budget_triggered": "Về sớm để giữ giới hạn thời gian nhiệm vụ.",
    "battery_fault_return": "Phát hiện sự cố pin; ưu tiên về trạm.",
    "motor_fault_navigation_unavailable": "Sự cố động cơ; mô phỏng không còn cho phép di chuyển.",
    "gps_navigation_unavailable": "Mất khả năng định vị; mô phỏng dừng điều hướng.",
    "replan_limit_return": "Đã đạt giới hạn đổi đường; ưu tiên về trạm.",
    "no_safe_remaining_waypoint": "Không còn điểm quét đáp ứng điều kiện an toàn.",
    "plan_exhausted": "Đã thực hiện hết đường được lập; có thể vẫn còn vùng chưa quét.",
    "observation_stale_or_missing_return": "Quan sát quá cũ hoặc bị thiếu; ưu tiên về trạm.",
    "risk_on_remaining_path": "Phát hiện nguy hiểm trên phần đường còn lại.",
    "battery_fault": "Phát hiện tốc độ tiêu hao pin bất thường.",
}
METRICS = {
    "distance_m": ("Quãng đường đã bay", "m", 1),
    "time_s": ("Thời gian nhiệm vụ", "phút", 1 / 60),
    "energy_used_wh": ("Năng lượng đã dùng", "Wh", 1),
    "battery_wh": ("Pin còn lại", "Wh", 1),
    "coverage": ("Diện tích đã quét", "%", 100),
    "weighted_coverage": ("Bao phủ theo ưu tiên", "%", 100),
    "victims_found": ("Nạn nhân phát hiện", "người", 1),
}
MODEL_NAMES = {
    "decision_tree": "Cây quyết định", "random_forest": "Rừng ngẫu nhiên",
    "xgboost": "XGBoost", "persistence": "Giữ mức nguy hiểm hiện tại",
    "observed_route_rule": "Luật cùng nguồn quan sát",
}


def friendly(mapping: dict, value: object, fallback: str = "Chưa xác định") -> str:
    """Never expose an unknown internal identifier to the viewer."""
    return mapping.get(str(value), fallback)


def scenario_name(value: object) -> str:
    """Name scenario families without exposing YAML identifiers."""
    names = {"S01": "Trời quang, môi trường tĩnh", "S02": "Gió thay đổi",
             "S03": "Vùng nguy hiểm xuất hiện", "S04": "Pin tụt nhanh",
             "S05": "Sự cố động cơ", "S06": "Mất định vị", "S07": "Nhiều sự cố kết hợp"}
    return next((name for key, name in names.items() if str(value).upper().startswith(key)),
                "Bối cảnh bổ sung")


def number(value: object) -> float | None:
    """Preserve missing and nonfinite measurements."""
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def display(value: object, unit: str = "", scale: float = 1) -> str:
    """Render a measurement once in the requested unit."""
    result = number(value)
    precision = 0 if unit in {"người", "mẫu", "đợt"} else 1
    return "Chưa có" if result is None else f"{result * scale:,.{precision}f} {unit}".strip()


def cohort_key(path: str, root: Path) -> str:
    """Group direct runs separately from nested experimental cohorts."""
    parts = Path(path).relative_to(root).parts
    return parts[0] if len(parts) > 1 else "single"


@lru_cache(maxsize=1)
def _cohort_labels() -> dict:
    """Load the display-only registry without reading or modifying run artifacts."""
    return load_yaml("experiment_labels.yaml")


def cohort_name(key: str, index: int, count: int | None) -> str:
    """Name studies by objective and phase, preserving stable registered identities."""
    registry = _cohort_labels()
    title = registry["cohorts"].get(key)
    if title is None:
        title = next((label for prefix, label in registry["prefixes"].items()
                      if key.startswith(prefix)), registry["unknown_label"])
        title += f" · Nhóm {index:02d}"
    suffix = f" · {count} lần chạy" if count is not None else ""
    return title + suffix


def archive_values(saved: dict) -> dict:
    """Use the final summary or last actual recording for a partial flight."""
    summary = saved.get("summary") or {}
    return (saved.get("telemetry") or [{}])[-1] if summary.get("partial", True) else summary


def comparison_is_paired(a: dict, b: dict) -> bool:
    """Require a declared world/study and scenario, not just matching seed numbers."""
    x, y = a["metadata"], b["metadata"]
    return bool(x.get("pair_key") and x.get("study_group") and
                all(x.get(k) == y.get(k) for k in ("pair_key", "study_group", "scenario_id", "protocol")))


def friendly_history(frame: pd.DataFrame, labels: dict) -> pd.DataFrame:
    """Export exactly the selected flights in end-user units."""
    result = pd.DataFrame(index=frame.index)
    result["Chuyến bay"] = frame.run_id.map(labels)
    result["Chiến lược"] = frame.method.map(lambda x: friendly(METHODS, x))
    result["Bối cảnh"] = frame.scenario_id.map(scenario_name)
    result["Kết quả"] = frame.status.map(lambda x: friendly(STATUSES, x))
    for field, (title, unit, scale) in METRICS.items():
        result[f"{title} ({unit})"] = pd.to_numeric(frame[field], errors="coerce") * scale
    return result


def flight_series(saved: dict) -> pd.DataFrame:
    """Translate telemetry without filling missing values or exposing raw columns."""
    frame = pd.DataFrame(saved.get("telemetry", []))
    if frame.empty:
        return pd.DataFrame()
    result = pd.DataFrame()
    for field, label, scale in [("time_s", "Thời gian (phút)", 1 / 60),
                                ("battery_wh", "Pin còn lại (Wh)", 1),
                                ("coverage", "Diện tích đã quét (%)", 100),
                                ("weighted_coverage", "Bao phủ theo ưu tiên (%)", 100),
                                ("distance_m", "Quãng đường (m)", 1),
                                ("energy_used_wh", "Năng lượng đã dùng (Wh)", 1)]:
        result[label] = pd.to_numeric(frame.get(field, pd.Series(index=frame.index, dtype=float)), errors="coerce") * scale
    return result


def bars(data: pd.DataFrame, label: str, value: str, percent: bool = False, maximum: float | None = None) -> alt.Chart:
    """Use independent, labelled axes instead of mixing physical units."""
    return alt.Chart(data).mark_bar(cornerRadiusEnd=5, color="#118577", size=25).encode(
        y=alt.Y(f"{label}:N", sort=None, title=None),
        x=alt.X(f"{value}:Q", scale=alt.Scale(domain=[0, maximum if maximum is not None else 100]) if percent or maximum is not None else alt.Scale(zero=True)),
        color=alt.Color(f"{label}:N", scale=alt.Scale(domain=["A", "B"], range=["#118577", "#dd8735"]), legend=None) if label == "Chuyến bay" else alt.value("#118577"),
        tooltip=[alt.Tooltip(f"{label}:N"), alt.Tooltip(f"{value}:Q", format=".3f" if maximum == 1 else ".2f")],
    ).properties(height=max(110, len(data) * 42))


def route_figure(saved: dict, other: dict | None = None, index: int | None = None):
    """Draw only successful recorded motion, including returns, on saved geometry."""
    from uav_sar.visualization.replay import replay_frame
    env = saved["environment"]
    grid = np.asarray(env["grid"])
    size = float(env["cell_size_m"])
    h, w = grid.shape
    extent = (-size / 2, (w - .5) * size, (h - .5) * size, -size / 2)
    fig, ax = plt.subplots(figsize=(9, 5.4))
    fig.patch.set_facecolor("#ffffff")
    priority = np.asarray(env.get("priority", np.full_like(grid, 3)))
    ax.imshow(priority, extent=extent, vmin=1, vmax=3,
              cmap=ListedColormap(["#f8ddb4", "#e4ece5", "#f0f4f7"]))
    legend = [Patch(color="#f8ddb4", label="Ưu tiên cao"), Patch(color="#273b49", label="Vật cản")]
    if saved["telemetry"] and other is None:
        last = len(saved["telemetry"]) - 1 if index is None else index
        frame = replay_frame(saved, last)
        ax.imshow(np.ma.masked_where(~frame["covered"], frame["covered"]), extent=extent,
                  vmin=0, vmax=1, cmap=ListedColormap(["#b4dfd2", "#b4dfd2"]), alpha=.8)
        ax.imshow(np.ma.masked_where(frame["risk"] <= 0, frame["risk"]), extent=extent,
                  cmap="Reds", vmin=0, vmax=1, alpha=.7)
        legend += [Patch(color="#b4dfd2", label="Đã quét"), Patch(color="#e87670", label="Nguy hiểm đang hoạt động")]
    ax.imshow(np.ma.masked_where(grid == 0, grid), extent=extent, vmin=0, vmax=1,
              cmap=ListedColormap(["#273b49", "#273b49"]))
    for flight, color, title in [(saved, "#118577", "Chuyến A" if other else "Đường tìm kiếm"),
                                  (other, "#dd8735", "Chuyến B")]:
        if flight is None:
            continue
        rows = flight["telemetry"]
        if index is not None and other is None:
            rows = rows[:index + 1]
        for returning in (False, True):
            segments = []
            for previous, current in zip(rows, rows[1:]):
                if (current.get("action") == "move_scan" and
                    str(current.get("action_success")).lower() in {"true", "1"} and
                    (current.get("phase") == "return") == returning):
                    segments.append([(float(previous["x"]) * size, float(previous["y"]) * size),
                                     (float(current["x"]) * size, float(current["y"]) * size)])
            if segments:
                ax.add_collection(LineCollection(segments, colors=color, linewidths=1.6,
                                  linestyles="dashed" if returning else "solid",
                                  label=(title + " · về trạm") if returning else title))
        if rows:
            ax.scatter(float(rows[-1]["x"]) * size, float(rows[-1]["y"]) * size,
                       color=color, s=35, edgecolors="white", zorder=5)
            raw_found = rows[-1].get("found_victim_ids") or "[]"
            found = set(json.loads(raw_found) if isinstance(raw_found, str) else raw_found)
            detected = [v for v in flight["environment"].get("victims", []) if v["id"] in found]
            if detected:
                ax.scatter([v["x"] * size for v in detected], [v["y"] * size for v in detected],
                           marker="*", s=130, color=color, edgecolors="#173747", zorder=7,
                           label=("Chuyến A" if flight is saved else "Chuyến B") + " · nạn nhân đã phát hiện" if other else "Nạn nhân đã phát hiện")
    bx, by = env["base_station"]
    ax.scatter(bx * size, by * size, marker="s", s=70, color="#253a4a", label="Trạm xuất phát", zorder=6)
    ax.set(xlabel="Vị trí ngang (m)", ylabel="Vị trí dọc (m)")
    handles, _ = ax.get_legend_handles_labels()
    ax.legend(handles=legend + handles, loc="upper center", bbox_to_anchor=(.5, -.14), ncol=3,
              frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig


def read_ai_study(root: Path) -> tuple[dict | None, str | None]:
    """Read the newest version-two report only, never unpickle a model."""
    reports = sorted(root.glob("observed_v2_*/report.json"), reverse=True)
    if not reports:
        return None, None
    try:
        report = json.loads(reports[0].read_text(encoding="utf-8"))
        if report.get("protocol") != "risk-observed-route-exposure-v2":
            raise ValueError("Unsupported report")
        if not isinstance(report.get("test_models_and_rules"), dict):
            raise ValueError("Missing model outcomes")
        manifest_file = reports[0].parent / "dataset/manifest.json"
        manifest = json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.exists() else {}
        return {"report": report, "manifest": manifest}, None
    except (OSError, ValueError, TypeError, AttributeError):
        return None, "Bản đánh giá AI mới nhất chưa đọc được. Kết quả chuyến bay vẫn có thể xem bình thường."
