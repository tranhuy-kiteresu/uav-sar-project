from __future__ import annotations
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.uav.uav_model import UAV


def plot_environment(
    env: SAREnvironment,
    uav: UAV | None = None,
    ax: plt.Axes | None = None,
    title: str = "",
    reveal_found: bool = True,
    show_legend: bool = True,
) -> plt.Axes:
    """Render 2D SAR environment, priority zones, obstacles, victims, and UAV path."""
    if ax is None:
        _, ax = plt.subplots(figsize=(7, 7))

    # 1. Vẽ vùng ưu tiên P1 (đỏ nhạt), P2 (cam nhạt), P3 (xanh lá nhạt)
    zone_cmap = ListedColormap(["#f4b6b6", "#f9d8a7", "#d9ead3"])
    ax.imshow(env.zones.priority, cmap=zone_cmap, vmin=1, vmax=3, origin="upper")

    # 2. Vẽ vùng đã quét (Scanned footprint)
    if uav is not None and np.any(uav.scanned):
        scanned_overlay = np.zeros((*uav.scanned.shape, 4), dtype=float)
        scanned_overlay[uav.scanned] = [0.25, 0.55, 0.85, 0.38]
        ax.imshow(scanned_overlay, origin="upper")

    # 3. Vẽ vật cản (Obstacles - màu đen)
    obs_overlay = np.zeros((*env.map.grid.shape, 4), dtype=float)
    obs_overlay[env.map.grid == 1] = [0.12, 0.12, 0.12, 1.0]
    ax.imshow(obs_overlay, origin="upper")

    # 4. Vẽ quỹ đạo bay của UAV (Trajectory)
    if uav is not None and len(uav.state.path) > 1:
        xs = [p[0] for p in uav.state.path]
        ys = [p[1] for p in uav.state.path]
        ax.plot(xs, ys, color="#001f7f", linewidth=1.3, label="UAV Trajectory")

    # 5. Vẽ nạn nhân (Victims: Ẩn vs Đã tìm thấy)
    for v in env.victims:
        if reveal_found and v.found:
            ax.scatter(
                v.x, v.y, c="#008000", marker="o", s=55,
                edgecolors="black", linewidths=0.8, zorder=5
            )
        else:
            ax.scatter(
                v.x, v.y, c="#e60000", marker="x", s=55,
                linewidths=1.8, zorder=5
            )

    # 6. Vẽ trạm căn cứ (Base Station) và vị trí UAV hiện tại
    bx, by = env.map.base_station
    ax.scatter(
        bx, by, c="#ffd700", marker="s", s=85,
        edgecolors="black", linewidths=1.0, zorder=6
    )
    if uav is not None:
        ux, uy = uav.state.x, uav.state.y
        ax.scatter(
            ux, uy, c="#0000ff", marker="^", s=80,
            edgecolors="black", linewidths=1.0, zorder=7
        )

    if title:
        ax.set_title(title, fontsize=11, fontweight="bold")
    ax.set_xticks([])
    ax.set_yticks([])

    # 7. Bảng chú thích (Legend) bằng tiếng Anh
    if show_legend:
        legend_elements = [
            Patch(facecolor="#f4b6b6", label="P1 (High Priority)"),
            Patch(facecolor="#f9d8a7", label="P2 (Medium Priority)"),
            Patch(facecolor="#d9ead3", label="P3 (Low Priority)"),
            Patch(facecolor="#1f1f1f", label="Obstacle"),
            Patch(facecolor="#408cd9", alpha=0.5, label="Scanned Area"),
            Line2D([0], [0], marker="x", color="w", markeredgecolor="#e60000",
                   markersize=8, markeredgewidth=1.8, label="Victim (Hidden)"),
            Line2D([0], [0], marker="o", color="w", markerfacecolor="#008000",
                   markeredgecolor="black", markersize=8, label="Victim (Found)"),
            Line2D([0], [0], marker="s", color="w", markerfacecolor="#ffd700",
                   markeredgecolor="black", markersize=9, label="Base Station"),
            Line2D([0], [0], marker="^", color="w", markerfacecolor="#0000ff",
                   markeredgecolor="black", markersize=9, label="UAV"),
        ]
        ax.legend(
            handles=legend_elements,
            loc="upper left",
            bbox_to_anchor=(1.01, 1.0),
            fontsize=8.5,
            frameon=True,
        )

    return ax