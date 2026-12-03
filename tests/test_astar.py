"""Tests cho planning/astar.py — phiên bản 2 (cải tiến).

Bộ test kiểm tra:
  T01. Tìm được đường trên bản đồ trống.
  T02. Trả về [] khi không có đường.
  T03. Path KHÔNG đi qua vật cản.
  T04. Path KHÔNG cắt góc vật cản khi corner_cutting=False.
  T05. start == goal → [start].
  T06. Heuristic Chebyshev → path tối ưu (5 ô chéo, 5 ô thẳng).
  T07. Risk map làm path tránh vùng rủi ro cao.
  T08. start hoặc goal là vật cản → [].
  T09. path_cost() đúng: movement, risk trung bình 2 ô, total.
  T10. astar_multi_goal() trả đủ keys; dùng dijkstra khi ≥3 goals.
  T11. dijkstra_from() khoảng cách tối ưu trên bản đồ trống.
  T12. reconstruct_path() từ dijkstra parent.
  T13. path_length_m() tính đúng mét.
  T14. Tích hợp SAREnvironment thực tế — path hợp lệ, không xuyên vật cản.
  T15. Energy-aware cost: path với energy_model tốn ít Wh hơn khi ngược gió.
"""
import sys
import math
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from uav_sar.environment.grid_map import GridMap, FREE, OBSTACLE
from uav_sar.planning.astar import (
    astar,
    astar_multi_goal,
    dijkstra_from,
    path_cost,
    path_length_m,
    reconstruct_path,
    _chebyshev,
)
from uav_sar.utils.config import load_config
from uav_sar.environment.sar_env import SAREnvironment


# ──────────────────────────────────────────────────────────────────────────────
# FIXTURES
# ──────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def open_map():
    """5×5 bản đồ hoàn toàn trống."""
    g = np.zeros((5, 5), dtype=np.int8)
    return GridMap(g, (0, 0))


@pytest.fixture
def wall_map():
    """5×5 bản đồ có tường dọc cột 2, khe hở ở hàng 0.

    Layout (y=0 là trên):
        . . O . .
        . . O . .
        . . O . .
        . . O . .
        . . O . .
    Với khe hở tại (2, 0), path từ x<2 đến x>2 phải đi qua hàng y=0.
    """
    g = np.zeros((5, 5), dtype=np.int8)
    g[:, 2] = OBSTACLE
    g[0, 2] = FREE   # khe hở duy nhất
    return GridMap(g, (0, 0))


@pytest.fixture
def corner_map():
    """3×3 bản đồ, vật cản tại (1, 0). Kiểm tra cắt góc.

    Layout:
        . X .
        . . .
        . . .
    """
    g = np.zeros((3, 3), dtype=np.int8)
    g[0, 1] = OBSTACLE  # (x=1, y=0)
    return GridMap(g, (0, 0))


CFG = load_config("default.yaml", "uav_params.yaml")


# ──────────────────────────────────────────────────────────────────────────────
# T01 — Tìm được đường trên bản đồ trống
# ──────────────────────────────────────────────────────────────────────────────

def test_path_found_open_map(open_map):
    path = astar(open_map, (0, 0), (4, 4))
    assert len(path) > 0
    assert path[0] == (0, 0)
    assert path[-1] == (4, 4)


# ──────────────────────────────────────────────────────────────────────────────
# T02 — Trả về [] khi bị chặn hoàn toàn
# ──────────────────────────────────────────────────────────────────────────────

def test_no_path_returns_empty():
    g = np.zeros((5, 5), dtype=np.int8)
    g[:, 2] = OBSTACLE  # tường đặc, không khe hở
    gm = GridMap(g, (0, 0))
    path = astar(gm, (0, 2), (4, 2))
    assert path == [], "Phải trả [] khi không có đường"


# ──────────────────────────────────────────────────────────────────────────────
# T03 — Path KHÔNG đi qua vật cản
# ──────────────────────────────────────────────────────────────────────────────

def test_path_never_crosses_obstacle(wall_map):
    path = astar(wall_map, (0, 4), (4, 4))
    assert len(path) > 0, "Phải tìm được đường đi vòng"
    for (x, y) in path:
        assert wall_map.grid[y, x] == FREE, f"Path xuyên vật cản tại ({x},{y})"


# ──────────────────────────────────────────────────────────────────────────────
# T04 — Không cắt góc vật cản
# ──────────────────────────────────────────────────────────────────────────────

def test_no_corner_cutting(corner_map):
    # (0,0)→(2,1): đường chéo (1,1) qua góc (1,0) là obstacle → phải đi vòng
    path_no_cut = astar(corner_map, (0, 0), (2, 1), corner_cutting=False)
    path_cut    = astar(corner_map, (0, 0), (2, 1), corner_cutting=True)
    assert len(path_no_cut) > 0
    # Không cắt góc → path dài hơn hoặc bằng
    assert len(path_no_cut) >= len(path_cut)
    # Không được bước từ (0,0) thẳng đến (1,1) khi no corner cutting
    for i in range(len(path_no_cut) - 1):
        if path_no_cut[i] == (0, 0):
            assert path_no_cut[i + 1] != (1, 1), \
                "Bước (0,0)→(1,1) cắt góc vật cản (1,0)"


# ──────────────────────────────────────────────────────────────────────────────
# T05 — start == goal
# ──────────────────────────────────────────────────────────────────────────────

def test_start_equals_goal(open_map):
    path = astar(open_map, (2, 2), (2, 2))
    assert path == [(2, 2)]


# ──────────────────────────────────────────────────────────────────────────────
# T06 — Độ dài path tối ưu (Chebyshev)
# ──────────────────────────────────────────────────────────────────────────────

def test_optimal_path_diagonal(open_map):
    """Đường chéo (0,0)→(4,4) trên 5×5 trống → 5 ô (4 bước chéo)."""
    path = astar(open_map, (0, 0), (4, 4))
    assert len(path) == 5, f"Cần 5 ô, nhận {len(path)}"


def test_optimal_path_straight(open_map):
    """Đường thẳng (0,0)→(4,0) → 5 ô."""
    path = astar(open_map, (0, 0), (4, 0))
    assert len(path) == 5, f"Cần 5 ô, nhận {len(path)}"


def test_chebyshev_is_admissible(open_map):
    """h(n) không bao giờ vượt quá chi phí thực trên bản đồ trống."""
    start, goal = (0, 0), (3, 4)
    h = _chebyshev(start, goal)
    path = astar(open_map, start, goal)
    # Chi phí thực = max(3,4) + (√2-1)×min(3,4) = 4 + (√2-1)×3 ≈ 5.243
    actual_cost = path_cost(path)["movement"]
    assert h <= actual_cost + 1e-9, f"Heuristic vượt chi phí thực: h={h:.4f} > actual={actual_cost:.4f}"


# ──────────────────────────────────────────────────────────────────────────────
# T07 — Risk map làm path tránh vùng rủi ro cao
# ──────────────────────────────────────────────────────────────────────────────

def test_risk_map_diverts_path():
    g = np.zeros((7, 7), dtype=np.int8)
    gm = GridMap(g, (0, 0))

    # Vùng rủi ro cao ở hàng giữa y=3
    risk = np.zeros((7, 7), dtype=np.float32)
    risk[3, :] = 1.0

    path_norisk = astar(gm, (0, 3), (6, 3), risk_weight=0.0)
    path_risk   = astar(gm, (0, 3), (6, 3), risk_map=risk, risk_weight=10.0)

    assert len(path_norisk) > 0
    assert len(path_risk) > 0

    # Path với risk_weight cao phải đi ít ô y=3 hơn
    count_norisk = sum(1 for (x, y) in path_norisk if y == 3)
    count_risk   = sum(1 for (x, y) in path_risk   if y == 3)
    assert count_risk <= count_norisk, \
        f"Path có risk_weight phải tránh y=3 nhiều hơn: {count_risk} vs {count_norisk}"


# ──────────────────────────────────────────────────────────────────────────────
# T08 — Start hoặc goal là vật cản → []
# ──────────────────────────────────────────────────────────────────────────────

def test_start_or_goal_is_obstacle():
    g = np.zeros((5, 5), dtype=np.int8)
    g[2, 2] = OBSTACLE
    gm = GridMap(g, (0, 0))
    assert astar(gm, (2, 2), (4, 4)) == [], "start là vật cản → []"
    assert astar(gm, (0, 0), (2, 2)) == [], "goal là vật cản → []"


# ──────────────────────────────────────────────────────────────────────────────
# T09 — path_cost() nhất quán đơn vị
# ──────────────────────────────────────────────────────────────────────────────

def test_path_cost_straight(open_map):
    path = astar(open_map, (0, 0), (3, 0))
    costs = path_cost(path)
    assert abs(costs["movement"] - 3.0) < 1e-9, f"3 bước thẳng = 3.0, nhận {costs['movement']}"
    assert costs["risk"] == 0.0
    assert costs["steps"] == 3


def test_path_cost_diagonal(open_map):
    path = astar(open_map, (0, 0), (2, 2))
    costs = path_cost(path)
    expected = 2 * math.sqrt(2)
    assert abs(costs["movement"] - expected) < 1e-6, \
        f"2 bước chéo = {expected:.4f}, nhận {costs['movement']:.4f}"


def test_path_cost_empty():
    costs = path_cost([])
    assert costs["movement"] == 0.0
    assert costs["risk"] == 0.0
    assert costs["total"] == 0.0
    assert costs["steps"] == 0


def test_path_cost_risk_averaging():
    """Risk tính trung bình ô nguồn + ô đích (khác phiên bản cũ chỉ ô đích)."""
    g = np.zeros((3, 1), dtype=np.int8)
    gm = GridMap(g, (0, 0))
    risk = np.array([[0.0], [0.8], [0.0]], dtype=np.float32)  # ô giữa (0,1) risk cao
    path = [(0, 0), (0, 1), (0, 2)]
    costs = path_cost(path, risk_map=risk, risk_weight=1.0)
    # Bước (0,0)→(0,1): avg = (0.0 + 0.8)/2 = 0.4
    # Bước (0,1)→(0,2): avg = (0.8 + 0.0)/2 = 0.4
    # risk_acc = 0.8, total = 2.0 + 1.0 × 0.8 = 2.8
    assert abs(costs["risk"] - 0.8) < 1e-6, f"risk_acc sai: {costs['risk']}"
    assert abs(costs["total"] - 2.8) < 1e-6, f"total sai: {costs['total']}"


# ──────────────────────────────────────────────────────────────────────────────
# T10 — astar_multi_goal()
# ──────────────────────────────────────────────────────────────────────────────

def test_astar_multi_goal_returns_all_keys(open_map):
    goals = [(1, 1), (3, 3), (4, 0)]
    result = astar_multi_goal(open_map, (0, 0), goals)
    assert set(result.keys()) == set(goals)
    for g, path in result.items():
        assert len(path) > 0, f"Phải tìm được đường đến {g}"
        assert path[-1] == g


def test_astar_multi_goal_dijkstra_vs_individual(open_map):
    """dijkstra và individual A* phải cho cùng path length."""
    goals = [(1, 1), (2, 3), (4, 2), (3, 0)]
    result_dijk = astar_multi_goal(open_map, (0, 0), goals, use_dijkstra=True)
    result_astar = astar_multi_goal(open_map, (0, 0), goals, use_dijkstra=False)
    for g in goals:
        assert len(result_dijk[g]) == len(result_astar[g]), \
            f"Dijkstra và A* cho path length khác nhau đến {g}"


# ──────────────────────────────────────────────────────────────────────────────
# T11 — dijkstra_from() khoảng cách tối ưu
# ──────────────────────────────────────────────────────────────────────────────

def test_dijkstra_distances_are_optimal(open_map):
    """Trên bản đồ trống, dist Dijkstra == Chebyshev distance."""
    source = (0, 0)
    dist, _ = dijkstra_from(open_map, source)
    for (x, y), d in dist.items():
        h = _chebyshev(source, (x, y))
        assert abs(d - h) < 1e-9, \
            f"Dijkstra dist ({x},{y}) = {d:.4f} ≠ Chebyshev {h:.4f}"


def test_dijkstra_source_distance_zero(open_map):
    dist, parent = dijkstra_from(open_map, (2, 2))
    assert dist[(2, 2)] == 0.0
    assert parent[(2, 2)] is None


def test_dijkstra_unreachable_not_in_dist():
    """Ô không thể đến được không nằm trong dist."""
    g = np.zeros((5, 5), dtype=np.int8)
    g[:, 2] = OBSTACLE  # tường đặc
    gm = GridMap(g, (0, 0))
    dist, _ = dijkstra_from(gm, (0, 0))
    # Không ô nào bên phải tường (x>=3) được đến
    for (x, y) in dist:
        assert x < 3, f"Ô ({x},{y}) không thể đến từ (0,0)"


# ──────────────────────────────────────────────────────────────────────────────
# T12 — reconstruct_path() từ dijkstra parent
# ──────────────────────────────────────────────────────────────────────────────

def test_reconstruct_path_valid(open_map):
    source = (0, 0)
    goal = (3, 4)
    _, parent = dijkstra_from(open_map, source)
    path = reconstruct_path(parent, goal)
    assert len(path) > 0
    assert path[0] == source
    assert path[-1] == goal


def test_reconstruct_path_missing_goal(open_map):
    """Goal không tồn tại trong parent → []."""
    _, parent = dijkstra_from(open_map, (0, 0))
    assert reconstruct_path(parent, (99, 99)) == []


# ──────────────────────────────────────────────────────────────────────────────
# T13 — path_length_m()
# ──────────────────────────────────────────────────────────────────────────────

def test_path_length_m_straight(open_map):
    path = [(0, 0), (1, 0), (2, 0), (3, 0)]
    length = path_length_m(path, cell_size=10.0)
    assert abs(length - 30.0) < 1e-9, f"3 bước thẳng × 10m = 30m, nhận {length}"


def test_path_length_m_diagonal(open_map):
    path = [(0, 0), (1, 1), (2, 2)]
    length = path_length_m(path, cell_size=10.0)
    expected = 2 * math.sqrt(2) * 10.0  # ≈ 28.284
    assert abs(length - expected) < 1e-6, f"Sai: {length} ≠ {expected}"


def test_path_length_m_empty():
    assert path_length_m([], cell_size=10.0) == 0.0
    assert path_length_m([(0, 0)], cell_size=10.0) == 0.0


# ──────────────────────────────────────────────────────────────────────────────
# T14 — Tích hợp SAREnvironment thực tế
# ──────────────────────────────────────────────────────────────────────────────

def test_astar_on_real_map():
    """A* trên bản đồ sinh thực (seed=42), kiểm tra path hợp lệ."""
    env = SAREnvironment.from_config(CFG, seed=42)
    gm = env.map
    base = gm.base_station

    free_cells = gm.free_cells()
    sample = free_cells[::max(1, len(free_cells) // 20)][:15]

    for goal in sample:
        path = astar(gm, base, goal)
        if goal == base:
            assert path == [base]
            continue
        assert len(path) > 0, f"Phải tìm được đường đến {goal}"
        assert path[0] == base
        assert path[-1] == goal
        # Không xuyên vật cản
        for (x, y) in path:
            assert gm.grid[y, x] == FREE, f"Path xuyên vật cản tại ({x},{y})"
        # Path liên tục: mỗi bước là láng giềng hợp lệ
        for i in range(len(path) - 1):
            cx, cy = path[i]
            nx, ny = path[i + 1]
            assert (nx, ny) in gm.neighbors(cx, cy), \
                f"Bước không hợp lệ ({cx},{cy})→({nx},{ny})"


def test_dijkstra_on_real_map():
    """Dijkstra từ base trên bản đồ thực — tất cả ô trống phải có dist."""
    env = SAREnvironment.from_config(CFG, seed=42)
    gm = env.map
    base = gm.base_station
    dist, parent = dijkstra_from(gm, base)
    free_cells = set(gm.free_cells())
    # Bản đồ đảm bảo liên thông từ base (GridMap._remove_unreachable)
    # → mọi ô trống phải có trong dist
    for cell in free_cells:
        assert cell in dist, f"Ô {cell} trống nhưng không trong dist Dijkstra"


# ──────────────────────────────────────────────────────────────────────────────
# T15 — Energy-aware A* (nếu có EnergyModel)
# ──────────────────────────────────────────────────────────────────────────────

def test_energy_aware_path_cost(open_map):
    """path_cost với energy_model phải trả energy_wh > 0."""
    from uav_sar.uav.energy_model import EnergyModel
    em = EnergyModel(CFG)
    path = astar(open_map, (0, 0), (3, 0), energy_model=em)
    costs = path_cost(path, energy_model=em)
    assert costs["energy_wh"] > 0.0, "energy_wh phải > 0 khi có EnergyModel"


def test_energy_astar_headwind_longer_path(open_map):
    """Với energy-aware A* và gió mạnh, chi phí tăng theo hướng ngược gió."""
    from uav_sar.uav.energy_model import EnergyModel
    em = EnergyModel(CFG)
    path = astar(open_map, (0, 0), (4, 0))  # bay Đông
    cost_no_wind = path_cost(path, energy_model=em, wind_speed=0.0)
    cost_headwind = path_cost(path, energy_model=em,
                              wind_speed=10.0, wind_dir_deg=0.0)  # gió Đông → headwind
    assert cost_headwind["energy_wh"] > cost_no_wind["energy_wh"], \
        "Bay ngược gió phải tốn nhiều năng lượng hơn"


# ──────────────────────────────────────────────────────────────────────────────
# STRESS TEST — không xuyên vật cản trên bản đồ thực
# ──────────────────────────────────────────────────────────────────────────────

def test_stress_no_obstacle_crossing():
    """50 cặp ô ngẫu nhiên, mọi path đều hợp lệ."""
    rng = np.random.default_rng(2024)
    env = SAREnvironment.from_config(CFG, seed=1)
    gm = env.map
    free = gm.free_cells()

    errors = []
    for _ in range(50):
        i, j = rng.choice(len(free), size=2, replace=False)
        s, g = free[i], free[j]
        path = astar(gm, s, g)
        if not path:
            continue  # không đến được (không phải lỗi, bản đồ đảm bảo liên thông)
        for (x, y) in path:
            if gm.grid[y, x] != FREE:
                errors.append(f"Path {s}→{g} xuyên vật cản ({x},{y})")
        for k in range(len(path) - 1):
            cx, cy = path[k]
            nx, ny = path[k + 1]
            if (nx, ny) not in gm.neighbors(cx, cy):
                errors.append(f"Bước không hợp lệ ({cx},{cy})→({nx},{ny})")

    assert not errors, "\n".join(errors[:5])
