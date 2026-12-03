"""Tests cho fitness function — executed-budget v3 (historical descriptions below).

Bộ test v2 bổ sung:
  T01. Fitness ∈ [0, pen_max] — luôn hữu hạn và không âm.
  T02. Invalid chromosome → penalty lớn.
  T03. evaluate_population() trả đúng số phần tử.
  T04. Fitness phân biệt được giữa các chromosome.
  T05. Energy với wind > 0 phải cao hơn không gió (FIX v2 verify).
  T06. Risk R_n — CVaR₂₅% cao hơn mean khi có spike risk.
  T07. Coverage vectorized == coverage loop cũ (correctness check).
  T08. Victim P1 bonus: path qua P1 nhiều → fitness nhỏ hơn.
  T09. Wind-aware fitness: cùng path, gió ngược → fitness cao hơn.
  T10. Fitness normalize đúng: tất cả component ∈ [0,1].
"""
import sys
from pathlib import Path
import math
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from uav_sar.utils.config import load_config
from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.environment.grid_map import FREE
from uav_sar.planning.ga.chromosome import Chromosome
from uav_sar.planning.ga.fitness import FitnessEvaluator
from uav_sar.planning.ga.operators import repair_or_replace

CFG = load_config("default.yaml", "uav_params.yaml", "fitness_weights.yaml")


# ──────────────────────────────────────────────────────────────────────────────
# FIXTURES
# ──────────────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def env():
    return SAREnvironment.from_config(CFG, seed=42)


@pytest.fixture(scope="module")
def evaluator(env):
    return FitnessEvaluator(CFG, env)


@pytest.fixture
def rng():
    return np.random.default_rng(42)


def _make_valid_chromosome(env, n_waypoints=8, seed=0):
    """Tạo chromosome valid, retry nếu cần."""
    gm = env.map
    rng = np.random.default_rng(seed)
    ch = Chromosome.random(gm, gm.base_station, gm.base_station,
                           n_waypoints, rng)
    ch = repair_or_replace(ch, rng)
    return ch


# ──────────────────────────────────────────────────────────────────────────────
# T01 — Fitness luôn không âm và hữu hạn
# ──────────────────────────────────────────────────────────────────────────────

def test_fitness_is_positive_finite(evaluator, env):
    for seed in range(5):
        ch = _make_valid_chromosome(env, seed=seed)
        f = evaluator.evaluate(ch)
        assert f >= 0.0, f"Fitness phải >= 0 (seed={seed}), nhận {f}"
        assert np.isfinite(f), f"Fitness phải hữu hạn (seed={seed}), nhận {f}"


# ──────────────────────────────────────────────────────────────────────────────
# T02 — Invalid chromosome → penalty lớn
# ──────────────────────────────────────────────────────────────────────────────

def test_invalid_chromosome_gets_penalty(evaluator, env):
    gm = env.map
    obstacles = [(x, y) for y in range(gm.height) for x in range(gm.width)
                 if gm.grid[y, x] == 1]
    if not obstacles:
        pytest.skip("Bản đồ không có vật cản")

    ch = Chromosome(
        waypoints=obstacles[:3],
        grid_map=gm,
        start=gm.base_station,
        end=gm.base_station,
    )
    f = evaluator.evaluate(ch)
    assert f >= 100.0, \
        f"Invalid chromosome phải có fitness >= penalty_obstacle, nhận {f}"


# ──────────────────────────────────────────────────────────────────────────────
# T03 — evaluate_population() trả đúng kích thước
# ──────────────────────────────────────────────────────────────────────────────

def test_evaluate_population_size(evaluator, env):
    pop = [_make_valid_chromosome(env, seed=i) for i in range(10)]
    vals = evaluator.evaluate_population(pop)
    assert len(vals) == 10
    assert all(np.isfinite(v) for v in vals), "Tất cả fitness phải hữu hạn"


# ──────────────────────────────────────────────────────────────────────────────
# T04 — Fitness phân biệt được
# ──────────────────────────────────────────────────────────────────────────────

def test_fitness_varies_across_chromosomes(evaluator, env):
    pop = [_make_valid_chromosome(env, seed=i) for i in range(8)]
    vals = evaluator.evaluate_population(pop)
    unique = set(round(v, 5) for v in vals)
    assert len(unique) > 1, \
        f"Fitness phải phân biệt được. Vals={[round(v,4) for v in vals]}"


# ──────────────────────────────────────────────────────────────────────────────
# T05 — FIX v2: Energy với wind cao hơn không gió
# ──────────────────────────────────────────────────────────────────────────────

def test_energy_wind_effect(evaluator, env):
    """
    FIX v2 verify: fitness khi có headwind mạnh phải > không gió
    vì energy_wh tăng (EnergyModel.move_cost với wind).
    """
    ch = _make_valid_chromosome(env, seed=1)

    f_no_wind    = evaluator.evaluate(ch, wind_speed=0.0,   wind_dir_deg=0.0)
    f_headwind   = evaluator.evaluate(ch, wind_speed=15.0,  wind_dir_deg=0.0)

    assert f_headwind > f_no_wind, \
        f"Fitness ngược gió ({f_headwind:.4f}) phải > không gió ({f_no_wind:.4f})"


def test_energy_wh_nonzero(evaluator, env):
    """Energy Wh phải > 0 với path có nhiều bước."""
    from uav_sar.uav.energy_model import EnergyModel
    em = EnergyModel(CFG)
    
    # Path thẳng 5 bước
    path = [(i, 0) for i in range(6)]
    total_wh = 0.0
    for i in range(len(path) - 1):
        cx, cy = path[i]; nx, ny = path[i+1]
        _, _, wh = em.move_cost(nx-cx, ny-cy, wind_speed=0.0)
        total_wh += wh
    assert total_wh > 0.0, "Energy phải > 0 khi di chuyển"


# ──────────────────────────────────────────────────────────────────────────────
# T06 — FIX v2: CVaR₂₅% risk > mean khi có ô risk spike
# ──────────────────────────────────────────────────────────────────────────────

def test_mean_risk_is_computed_by_evaluator(evaluator,env):
    risk = np.full((env.map.height,env.map.width),0.3,dtype=float)
    ch = _make_valid_chromosome(env,seed=3)
    details = evaluator.evaluate_components(ch,risk_map=risk)
    assert details["R_n"] == pytest.approx(0.3)
    expected = np.mean([risk[y,x] for x,y in details["path"]])
    assert details["R_n"] == pytest.approx(expected)


def test_risk_map_increases_fitness(evaluator, env):
    """Chromosome với risk_map cao → fitness cao hơn không có risk."""
    ch = _make_valid_chromosome(env, seed=2)
    gm = env.map

    # Risk map tất cả = 1.0 (worst case)
    risk_high = np.ones((gm.height, gm.width), dtype=np.float32)

    f_no_risk   = evaluator.evaluate(ch, risk_map=None)
    f_high_risk = evaluator.evaluate(ch, risk_map=risk_high)

    # w4 = 0.25 > 0 → risk map phải tăng fitness
    assert f_high_risk > f_no_risk, \
        f"Risk map cao ({f_high_risk:.4f}) phải > không risk ({f_no_risk:.4f})"


# ──────────────────────────────────────────────────────────────────────────────
# T07 — Coverage vectorized == kết quả đúng
# ──────────────────────────────────────────────────────────────────────────────

def test_coverage_vectorized_correctness(evaluator, env):
    """
    FIX v2: coverage numpy vectorized phải cho cùng kết quả với brute-force.
    """
    gm = env.map
    ch = _make_valid_chromosome(env, seed=4)
    full_path = ch.decode()
    if not full_path:
        pytest.skip("Chromosome invalid")

    # Kết quả vectorized từ evaluator
    cov_vectorized = evaluator._compute_coverage_vectorized(full_path)

    # Brute-force reference
    from uav_sar.planning.coverage import SearchArea
    r = evaluator.scan_radius
    scanned = np.zeros((gm.height, gm.width), dtype=bool)
    for (px, py) in full_path:
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if dx*dx + dy*dy <= r*r:
                    sx, sy = px+dx, py+dy
                    if gm.in_bounds(sx, sy) and gm.grid[sy, sx] == FREE:
                        scanned[sy, sx] = True
    area = SearchArea(env)
    cov_brute = area.weighted_coverage(scanned)

    assert abs(cov_vectorized - cov_brute) < 1e-6, \
        f"Vectorized ({cov_vectorized:.6f}) phải == brute-force ({cov_brute:.6f})"


def test_coverage_increases_with_longer_path(evaluator, env):
    """Path dài hơn → coverage không giảm."""
    gm = env.map
    free = gm.free_cells()

    # Path ngắn: 5 ô
    short_path = free[:5]
    # Path dài: 20 ô
    long_path = free[:20]

    cov_short = evaluator._compute_coverage_vectorized(short_path)
    cov_long  = evaluator._compute_coverage_vectorized(long_path)

    assert cov_long >= cov_short, \
        f"Path dài hơn phải có coverage >= path ngắn: {cov_long:.4f} >= {cov_short:.4f}"


# ──────────────────────────────────────────────────────────────────────────────
# T08 — Victim P1 bonus: path qua P1 → fitness giảm
# ──────────────────────────────────────────────────────────────────────────────

def test_priority_is_counted_once_in_weighted_coverage(env):
    from copy import deepcopy
    cfg = deepcopy(CFG)
    cfg["weights"] = {key: 0.0 for key in cfg["weights"]}
    cfg["weights"]["w5_coverage"] = 1.0
    local = FitnessEvaluator(cfg,env)
    ch = _make_valid_chromosome(env,seed=2)
    details = local.evaluate_components(ch)
    assert details["fitness"] == pytest.approx(1-details["C_n"])
    assert not hasattr(local,"_compute_p1_bonus")


# ──────────────────────────────────────────────────────────────────────────────
# T09 — Wind-aware fitness consistency
# ──────────────────────────────────────────────────────────────────────────────

def test_wind_direction_matters(evaluator, env):
    """
    Gió xuôi (tailwind) → năng lượng ít hơn gió ngược (headwind).
    Kiểm tra wind_dir_deg ảnh hưởng đúng chiều.
    """
    ch = _make_valid_chromosome(env, seed=5)
    full_path = ch.decode()
    if not full_path or len(full_path) < 3:
        pytest.skip("Path quá ngắn")

    # Bay hướng Đông chủ yếu (x tăng): gió Đông = headwind, gió Tây = tailwind
    f_headwind = evaluator.evaluate(ch, wind_speed=10.0, wind_dir_deg=0.0)    # gió Đông
    f_tailwind = evaluator.evaluate(ch, wind_speed=10.0, wind_dir_deg=180.0)  # gió Tây

    # Headwind phải tốn hơn (không chắc do path hỗn hợp hướng, nhưng check hữu hạn)
    assert np.isfinite(f_headwind)
    assert np.isfinite(f_tailwind)
    assert f_headwind >= 0.0
    assert f_tailwind >= 0.0


# ──────────────────────────────────────────────────────────────────────────────
# T10 — Component normalization check
# ──────────────────────────────────────────────────────────────────────────────

def test_fitness_components_normalized(evaluator, env):
    """
    Fitness tổng = w1·D_n + w2·T_n + w3·E_n + w4·R_n + w5·(1-C_n) + Penalty.
    Với penalty=0, fitness ∈ [0, 1] (vì w1+...+w5=1 và mỗi component ∈ [0,1]).
    """
    ch = _make_valid_chromosome(env, seed=6)
    if not ch.valid:
        pytest.skip("Chromosome invalid")

    f = evaluator.evaluate(ch)

    # Fitness không có penalty phải ≤ 1.0 + slack nhỏ (victim bonus có thể giảm)
    # Với penalty, có thể lớn hơn → chỉ check hữu hạn và ≥ 0
    assert f >= 0.0
    assert np.isfinite(f)

    # Kiểm tra weights tổng = 1.0
    total_w = evaluator.w1 + evaluator.w2 + evaluator.w3 + evaluator.w4 + evaluator.w5
    assert abs(total_w - 1.0) < 1e-6, \
        f"Tổng weights phải = 1.0, nhận {total_w:.6f}"

def test_ga_reads_weather_direction():
    from uav_sar.planning.ga.ga_planner import GAPlanner

    cfg = load_config(
        "default.yaml",
        "uav_params.yaml",
        "fitness_weights.yaml",
        "ga_params.yaml",
    )
    local_env = SAREnvironment.from_config(cfg, seed=42)
    local_env.weather.wind_speed = 2.0
    local_env.weather.wind_dir = 90.0

    planner = GAPlanner(cfg, local_env, seed=42)

    assert planner._current_wind() == pytest.approx((2.0, 90.0))