
from __future__ import annotations

import heapq
import math
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from ..environment.grid_map import GridMap
    from ..uav.energy_model import EnergyModel

# ---------------------------------------------------------------------------
# Hằng số chi phí di chuyển (đơn vị: ô lưới)
# ---------------------------------------------------------------------------
_COST_STRAIGHT: float = 1.0          
_COST_DIAGONAL: float = math.sqrt(2) 
_INF = float("inf")


# ---------------------------------------------------------------------------
# Heuristic
# ---------------------------------------------------------------------------
def _chebyshev(a: tuple[int, int], b: tuple[int, int]) -> float:
    
    dx = abs(a[0] - b[0])
    dy = abs(a[1] - b[1])
    return max(dx, dy) + (_COST_DIAGONAL - 1.0) * min(dx, dy)


# ---------------------------------------------------------------------------
# Chi phí bước di chuyển
# ---------------------------------------------------------------------------
def _movement_cost(dx: int, dy: int) -> float:
    
    return _COST_DIAGONAL if (dx != 0 and dy != 0) else _COST_STRAIGHT


def _energy_cost(
    dx: int,
    dy: int,
    energy_model: "EnergyModel | None",
    wind_speed: float,
    wind_dir_deg: float,
) -> float:
    
    if energy_model is None:
        return _movement_cost(dx, dy)
    _, _, energy_wh = energy_model.move_cost(dx, dy, wind_speed, wind_dir_deg)
    
    _, scan_wh = energy_model.scan_cost()
    energy_wh += scan_wh
    base_wh = (energy_model.cruise_w * (energy_model.cell / energy_model.speed)
               / 3600.0 + scan_wh)
    if base_wh <= 0:
        return _movement_cost(dx, dy)
    return energy_wh / base_wh


def _step_cost(
    cx: int,
    cy: int,
    nx: int,
    ny: int,
    risk_map: np.ndarray | None,
    risk_weight: float,
    energy_model: "EnergyModel | None",
    wind_speed: float,
    wind_dir_deg: float,
) -> float:
   
    dx, dy = nx - cx, ny - cy
    move = _energy_cost(dx, dy, energy_model, wind_speed, wind_dir_deg)

    if risk_map is not None and risk_weight > 0.0:
        r_src = float(risk_map[cy, cx])
        r_dst = float(risk_map[ny, nx])
        move += risk_weight * (r_src + r_dst) * 0.5

    return move


# ---------------------------------------------------------------------------
# Hàm tái tạo path
# ---------------------------------------------------------------------------
def _reconstruct(
    came_from: dict[tuple, tuple | None],
    goal: tuple[int, int],
) -> list[tuple[int, int]]:
  
    path: list[tuple[int, int]] = []
    cur: tuple[int, int] | None = goal
    while cur is not None:
        path.append(cur)
        cur = came_from.get(cur)
    path.reverse()
    return path


def reconstruct_path(
    parent: dict[tuple[int, int], tuple[int, int] | None],
    goal: tuple[int, int],
) -> list[tuple[int, int]]:
  
    if goal not in parent:
        return []
    return _reconstruct(parent, goal)


# ---------------------------------------------------------------------------
# A* THUẬT TOÁN CHÍNH
# ---------------------------------------------------------------------------
def astar(
    grid_map: "GridMap",
    start: tuple[int, int],
    goal: tuple[int, int],
    risk_map: np.ndarray | None = None,
    risk_weight: float = 0.0,
    diagonal: bool = True,
    corner_cutting: bool = False,
    energy_model: "EnergyModel | None" = None,
    wind_speed: float = 0.0,
    wind_dir_deg: float = 0.0,
) -> list[tuple[int, int]]:

    # Kiểm tra đầu vào
    if not grid_map.is_free(*start):
        return []
    if not grid_map.is_free(*goal):
        return []
    if start == goal:
        return [start]

    # Heap: (f_score, tie_breaker, node)
    counter = 0
    open_heap: list = []
    heapq.heappush(open_heap, (0.0, counter, start))

    came_from: dict[tuple, tuple | None] = {start: None}
    g_score: dict[tuple, float] = {start: 0.0}

    while open_heap:
        f_cur, _, current = heapq.heappop(open_heap)

        # Kiểm tra node hiện tại có còn tốt nhất không (lazy deletion)
        current_h = 0.0 if energy_model is not None else _chebyshev(current, goal)
        if g_score.get(current, _INF) + current_h < f_cur - 1e-9:
            continue  # đã tìm được đường tốt hơn, bỏ qua entry cũ

        if current == goal:
            return _reconstruct(came_from, goal)

        cx, cy = current
        for (nx, ny) in grid_map.neighbors(
            cx, cy, diagonal=diagonal, corner_cutting=corner_cutting
        ):
            neighbor = (nx, ny)
            step = _step_cost(
                cx, cy, nx, ny,
                risk_map, risk_weight,
                energy_model, wind_speed, wind_dir_deg,
            )
            tentative_g = g_score[current] + step

            if tentative_g < g_score.get(neighbor, _INF):
                came_from[neighbor] = current
                g_score[neighbor] = tentative_g
                # Energy can be cheaper than geometric distance under tailwind.
                h = 0.0 if energy_model is not None else _chebyshev(neighbor, goal)
                counter += 1
                heapq.heappush(open_heap, (tentative_g + h, counter, neighbor))

    return []   # không tìm được đường


# ---------------------------------------------------------------------------
# DIJKSTRA ONE-TO-MANY (tối ưu cho GA fitness)
# ---------------------------------------------------------------------------
def dijkstra_from(
    grid_map: "GridMap",
    source: tuple[int, int],
    risk_map: np.ndarray | None = None,
    risk_weight: float = 0.0,
    diagonal: bool = True,
    corner_cutting: bool = False,
    energy_model: "EnergyModel | None" = None,
    wind_speed: float = 0.0,
    wind_dir_deg: float = 0.0,
    goals: set[tuple[int, int]] | None = None,
) -> tuple[dict[tuple, float], dict[tuple, tuple | None]]:
 
    if not grid_map.is_free(*source):
        return {}, {}

    dist: dict[tuple, float] = {source: 0.0}
    parent: dict[tuple, tuple | None] = {source: None}
    goals_remaining = set(goals) if goals else None

    heap: list = [(0.0, 0, source)]
    counter = 0

    while heap:
        d_cur, _, current = heapq.heappop(heap)

        if d_cur > dist.get(current, _INF) + 1e-9:
            continue  # entry lỗi thời

        # Dừng sớm nếu đã tìm đủ goals
        if goals_remaining is not None:
            goals_remaining.discard(current)
            if not goals_remaining:
                break

        cx, cy = current
        for (nx, ny) in grid_map.neighbors(
            cx, cy, diagonal=diagonal, corner_cutting=corner_cutting
        ):
            neighbor = (nx, ny)
            step = _step_cost(
                cx, cy, nx, ny,
                risk_map, risk_weight,
                energy_model, wind_speed, wind_dir_deg,
            )
            new_d = dist[current] + step
            if new_d < dist.get(neighbor, _INF):
                dist[neighbor] = new_d
                parent[neighbor] = current
                counter += 1
                heapq.heappush(heap, (new_d, counter, neighbor))

    return dist, parent


# ---------------------------------------------------------------------------
# MULTI-GOAL A* (dừng sớm khi tìm đủ goals)
# ---------------------------------------------------------------------------
def astar_multi_goal(
    grid_map: "GridMap",
    start: tuple[int, int],
    goals: list[tuple[int, int]],
    risk_map: np.ndarray | None = None,
    risk_weight: float = 0.0,
    diagonal: bool = True,
    corner_cutting: bool = False,
    energy_model: "EnergyModel | None" = None,
    wind_speed: float = 0.0,
    wind_dir_deg: float = 0.0,
    use_dijkstra: bool = True,
) -> dict[tuple[int, int], list[tuple[int, int]]]:

    valid_goals = [g for g in goals if grid_map.is_free(*g)]
    result = {g: [] for g in goals}

    if not valid_goals:
        return result

    if use_dijkstra and len(valid_goals) >= 3:
        _, parent = dijkstra_from(
            grid_map, start,
            risk_map=risk_map, risk_weight=risk_weight,
            diagonal=diagonal, corner_cutting=corner_cutting,
            energy_model=energy_model,
            wind_speed=wind_speed, wind_dir_deg=wind_dir_deg,
            goals=set(valid_goals),
        )
        for g in valid_goals:
            result[g] = reconstruct_path(parent, g)
    else:
        for g in valid_goals:
            result[g] = astar(
                grid_map, start, g,
                risk_map=risk_map, risk_weight=risk_weight,
                diagonal=diagonal, corner_cutting=corner_cutting,
                energy_model=energy_model,
                wind_speed=wind_speed, wind_dir_deg=wind_dir_deg,
            )

    return result


# ---------------------------------------------------------------------------
# TÍNH CHI PHÍ PATH ĐÃ BIẾT
# ---------------------------------------------------------------------------
def path_cost(
    path: list[tuple[int, int]],
    risk_map: np.ndarray | None = None,
    risk_weight: float = 0.0,
    energy_model: "EnergyModel | None" = None,
    wind_speed: float = 0.0,
    wind_dir_deg: float = 0.0,
) -> dict[str, float]:

    if len(path) < 2:
        return {"movement": 0.0, "risk": 0.0, "total": 0.0,
                "energy_wh": 0.0, "steps": 0}

    movement = 0.0
    risk_acc = 0.0
    energy_wh = 0.0

    for i in range(1, len(path)):
        cx, cy = path[i - 1]
        nx, ny = path[i]
        dx, dy = nx - cx, ny - cy

        movement += _movement_cost(dx, dy)

        if risk_map is not None:
            r_src = float(risk_map[cy, cx])
            r_dst = float(risk_map[ny, nx])
            risk_acc += (r_src + r_dst) * 0.5   # nhất quán với _step_cost

        if energy_model is not None:
            _, _, ewh = energy_model.move_cost(dx, dy, wind_speed, wind_dir_deg)
            energy_wh += ewh + energy_model.scan_cost()[1]

    total = sum(
        _step_cost(cx, cy, nx, ny, risk_map, risk_weight,
                   energy_model, wind_speed, wind_dir_deg)
        for (cx, cy), (nx, ny) in zip(path, path[1:])
    )
    return {
        "movement": movement,
        "risk": risk_acc,
        "total": total,
        "energy_wh": energy_wh if energy_model is not None else 0.0,
        "steps": len(path) - 1,
    }


# ---------------------------------------------------------------------------
# TIỆN ÍCH
# ---------------------------------------------------------------------------
def path_length_m(path: list[tuple[int, int]], cell_size: float) -> float:

    if len(path) < 2:
        return 0.0
    total = 0.0
    for i in range(1, len(path)):
        cx, cy = path[i - 1]
        nx, ny = path[i]
        total += math.hypot(nx - cx, ny - cy) * cell_size
    return total
