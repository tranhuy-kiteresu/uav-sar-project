"""M1 — Random waypoint ordering; no mathematical lower-bound guarantee.

Chiến lược:
  1. Shuffle ngẫu nhiên danh sách ô chưa quét.
  2. Lần lượt bay đến từng ô bằng A* (đảm bảo không xuyên vật cản).
  3. Sau mỗi bước kiểm tra pin, nếu phải về → bay về trạm.

Random là mốc so sánh; không bảo đảm các phương pháp khác luôn tốt hơn.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np

from ..planning.astar import astar
from ..planning.coverage import SearchArea


@dataclass
class RandomPlanResult:
    """Kết quả chạy Random Planner."""
    path: list[tuple[int, int]]     # quỹ đạo thực tế UAV đã bay
    coverage: float                 # weighted coverage đạt được
    distance_m: float
    time_s: float
    energy_wh: float
    victims_found: int


def random_plan(
    env,
    uav,
    area: SearchArea,
    rng: np.random.Generator,
) -> RandomPlanResult:
    """Chạy M1 Random Planner trên UAV cho đến khi hết ô quét hoặc hết pin.

    Args:
        env  : SAREnvironment instance.
        uav  : UAV instance (đã khởi tạo tại base_station).
        area : SearchArea instance.
        rng  : numpy Generator.

    Returns:
        RandomPlanResult.
    """
    while True:
        remaining = area.remaining_cells(uav.scanned)
        if not remaining:
            break

        # Shuffle ngẫu nhiên
        remaining = random_waypoints(remaining, rng)

        moved = False
        for goal in remaining:
            # Tìm đường A*
            path = astar(env.map, uav.state.pos, goal)
            if not path or len(path) < 2:
                continue

            # Kiểm tra pin: đủ bay đến goal + về trạm?
            path_to_base = astar(env.map, goal, env.map.base_station)
            if not path_to_base:
                continue
            dist_back = len(path_to_base) - 1
            wind_speed = getattr(env.weather, "wind_speed", 0.0)
            if uav.must_return(len(path) - 1 + dist_back, wind_speed):
                continue  # thử ô khác

            # Bay đến goal
            if uav.follow_path(path[1:]):  # bỏ ô hiện tại
                moved = True
                break

        if not moved:
            break  # không đến được ô nào → dừng

    # Bay về trạm
    path_home = astar(env.map, uav.state.pos, env.map.base_station)
    if path_home and len(path_home) > 1:
        uav.follow_path(path_home[1:])

    return RandomPlanResult(
        path=list(uav.state.path),
        coverage=area.weighted_coverage(uav.scanned),
        distance_m=uav.state.distance_m,
        time_s=uav.state.time_s,
        energy_wh=uav.state.energy_used_wh,
        victims_found=len(uav.found_ids),
    )


def random_waypoints(cells: list[tuple[int, int]], rng: np.random.Generator
                     ) -> list[tuple[int, int]]:
    """Return a shuffled copy without changing the caller's candidate cells."""
    ordered = list(cells)
    rng.shuffle(ordered)
    return ordered
