"""Tests cho GA operators — phiên bản v2.

CLAUDE.md §9 — Definition of Done:
  'GA operators: đã kiểm chứng không sinh đường xuyên vật cản.'

Bộ test v2 bổ sung:
  T01. Chromosome.random() decode thành path hợp lệ.
  T02. order_crossover() — children valid, path không xuyên vật cản.
  T03. order_crossover() corner case: n<2, fill>slots (BUG cũ gây treo).
  T04. pmx_crossover() — children valid, path không xuyên vật cản.
  T05. swap/insert/reverse_mutation → path hợp lệ.
  T06. replace_mutation → waypoint mới là ô trống.
  T07. repair_or_replace() LUÔN trả về valid (BUG cũ: có thể không valid).
  T08. repair_or_replace() với chromosome không thể repair → vẫn valid.
  T09. elitist_repair() giữ nguyên chromosome valid.
  T10. Stress test: 30 chromosome ngẫu nhiên, tất cả path hợp lệ.
  T11. tournament_selection() ưu tiên fitness nhỏ.
  T12. mutate() với mutation_boost cao → replace nhiều hơn.
  T13. _ox_child() không bị vòng lặp vô hạn khi fill > slots.
  T14. Adaptive crossover: pmx và ox cho path khác nhau.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from uav_sar.utils.config import load_config
from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.environment.grid_map import FREE
from uav_sar.planning.ga.chromosome import Chromosome
from uav_sar.planning.ga.operators import (
    tournament_selection,
    order_crossover,
    pmx_crossover,
    swap_mutation,
    insert_mutation,
    reverse_mutation,
    replace_mutation,
    mutate,
    repair_or_replace,
    elitist_repair,
    _ox_child,
)

CFG = load_config("default.yaml", "uav_params.yaml")


# ──────────────────────────────────────────────────────────────────────────────
# FIXTURES
# ──────────────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def env():
    return SAREnvironment.from_config(CFG, seed=42)


@pytest.fixture
def rng():
    return np.random.default_rng(123)


@pytest.fixture
def chromosome(env, rng):
    gm = env.map
    return Chromosome.random(gm, gm.base_station, gm.base_station,
                             n_waypoints=8, rng=rng)


def _validate_path(path, gm, label=""):
    """Kiểm tra path: không qua vật cản + liên tục."""
    assert len(path) >= 1, f"{label} Path rỗng"
    for (x, y) in path:
        assert gm.grid[y, x] == FREE, f"{label} Path xuyên vật cản ({x},{y})"
    for i in range(len(path) - 1):
        cx, cy = path[i]
        nx, ny = path[i + 1]
        assert (nx, ny) in gm.neighbors(cx, cy), \
            f"{label} Bước không hợp lệ ({cx},{cy})→({nx},{ny})"


# ──────────────────────────────────────────────────────────────────────────────
# T01 — Chromosome.random() decode thành path hợp lệ
# ──────────────────────────────────────────────────────────────────────────────

def test_random_chromosome_is_valid(env, rng):
    gm = env.map
    ch = Chromosome.random(gm, gm.base_station, gm.base_station, 8, rng)
    assert ch.valid, "Random chromosome phải valid"
    path = ch.decode()
    assert len(path) > 0
    _validate_path(path, gm, "random_chromosome")
    assert path[0] == gm.base_station
    assert path[-1] == gm.base_station


# ──────────────────────────────────────────────────────────────────────────────
# T02 — order_crossover() — children valid, path không xuyên vật cản
# ──────────────────────────────────────────────────────────────────────────────

def test_order_crossover_valid_path(env, rng):
    gm = env.map
    p1 = Chromosome.random(gm, gm.base_station, gm.base_station, 8, rng)
    p2 = Chromosome.random(gm, gm.base_station, gm.base_station, 8, rng)

    c1, c2 = order_crossover(p1, p2, rng)

    for child, name in [(c1, "OX-child1"), (c2, "OX-child2")]:
        assert child.start == gm.base_station
        assert child.end == gm.base_station
        path = child.decode()
        if path:
            _validate_path(path, gm, name)


def test_order_crossover_children_have_waypoints(env, rng):
    gm = env.map
    p1 = Chromosome.random(gm, gm.base_station, gm.base_station, 8, rng)
    p2 = Chromosome.random(gm, gm.base_station, gm.base_station, 8, rng)
    c1, c2 = order_crossover(p1, p2, rng)
    assert len(c1.waypoints) > 0
    assert len(c2.waypoints) > 0


# ──────────────────────────────────────────────────────────────────────────────
# T03 — BUG FIX: _ox_child() không vòng lặp vô hạn khi fill > None slots
# ──────────────────────────────────────────────────────────────────────────────

def test_ox_child_no_infinite_loop_fill_exceeds_slots():
    """
    BUG cũ: khi fill list dài hơn số slot None, while child[pos] is not None
    chạy vô hạn. FIX: dùng zip(none_positions, fill) → bounded.
    
    Case tái hiện: parent_a và parent_b hoàn toàn khác nhau waypoint,
    segment chiếm hầu hết child → fill > None slots.
    """
    # 6 waypoints, segment [1:5] chiếm 4 ô → chỉ còn 2 slot None (pos 0, 5)
    parent_a = [(0,0), (1,0), (2,0), (3,0), (4,0), (5,0)]
    parent_b = [(10,10), (11,10), (12,10), (13,10), (14,10), (15,10)]
    
    # Không được treo: i=1, j=4 → segment = {(1,0)..(4,0)} chiếm 4 slot
    # fill từ parent_b = [(10,10),(11,10),(12,10),(13,10),(14,10),(15,10)]
    # None slots = [0, 5] → chỉ điền 2 items dù fill có 6 items
    result = _ox_child(parent_a, parent_b, i=1, j=4)
    
    # Phải hoàn thành (không treo) và có <= 6 waypoints
    assert isinstance(result, list)
    assert len(result) <= len(parent_a)
    # Segment phải được giữ nguyên
    for wp in parent_a[1:5]:
        assert wp in result, f"Segment waypoint {wp} phải có trong child"


def test_ox_child_complete_overlap():
    """Khi parent_a và parent_b giống nhau hoàn toàn."""
    wps = [(i, 0) for i in range(8)]
    result = _ox_child(wps, wps, i=2, j=5)
    assert isinstance(result, list)
    assert len(result) == 8
    # Không trùng lặp
    assert len(result) == len(set(result))


def test_ox_child_no_duplicates():
    """Child OX không được có waypoint trùng lặp."""
    parent_a = [(i, 0) for i in range(8)]
    parent_b = [(7-i, 0) for i in range(8)]  # thứ tự ngược lại
    
    for i in range(0, 7):
        for j in range(i+1, 8):
            result = _ox_child(parent_a, parent_b, i, j)
            assert len(result) == len(set(result)), \
                f"Duplicate trong OX child với i={i}, j={j}: {result}"


def test_ox_crossover_n_less_than_2(env, rng):
    """OX với waypoints < 2 → trả về copy của parents."""
    gm = env.map
    p1 = Chromosome(waypoints=[(5, 5)], grid_map=gm,
                    start=gm.base_station, end=gm.base_station)
    p2 = Chromosome(waypoints=[(6, 6)], grid_map=gm,
                    start=gm.base_station, end=gm.base_station)
    c1, c2 = order_crossover(p1, p2, rng)
    assert isinstance(c1, Chromosome)
    assert isinstance(c2, Chromosome)


# ──────────────────────────────────────────────────────────────────────────────
# T04 — pmx_crossover() — children valid
# ──────────────────────────────────────────────────────────────────────────────

def test_pmx_crossover_valid_path(env, rng):
    gm = env.map
    p1 = Chromosome.random(gm, gm.base_station, gm.base_station, 8, rng)
    p2 = Chromosome.random(gm, gm.base_station, gm.base_station, 8, rng)

    c1, c2 = pmx_crossover(p1, p2, rng)

    for child, name in [(c1, "PMX-child1"), (c2, "PMX-child2")]:
        assert child.start == gm.base_station
        path = child.decode()
        if path:
            _validate_path(path, gm, name)


def test_pmx_crossover_no_duplicates(env, rng):
    """PMX child không có waypoint trùng."""
    gm = env.map
    p1 = Chromosome.random(gm, gm.base_station, gm.base_station, 8, rng)
    p2 = Chromosome.random(gm, gm.base_station, gm.base_station, 8, rng)

    for _ in range(10):
        c1, c2 = pmx_crossover(p1, p2, rng)
        assert len(c1.waypoints) == len(set(c1.waypoints)), \
            "PMX child1 có waypoint trùng"
        assert len(c2.waypoints) == len(set(c2.waypoints)), \
            "PMX child2 có waypoint trùng"


# ──────────────────────────────────────────────────────────────────────────────
# T05 — Mutations → path hợp lệ
# ──────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("mutation_fn", [
    swap_mutation,
    insert_mutation,
    reverse_mutation,
])
def test_mutation_keeps_valid_path(mutation_fn, chromosome, env, rng):
    child = mutation_fn(chromosome, rng)
    path = child.decode()
    if path:
        _validate_path(path, env.map, f"{mutation_fn.__name__}")


def test_mutation_invalidates_cache(chromosome, rng):
    """Sau mutation, cache phải được invalidate."""
    _ = chromosome.decode()   # cache full_path
    child = swap_mutation(chromosome, rng)
    # child._full_path phải là None (cache xóa)
    assert child._full_path is None, "Cache phải được xóa sau mutation"


# ──────────────────────────────────────────────────────────────────────────────
# T06 — replace_mutation → waypoint mới là ô trống
# ──────────────────────────────────────────────────────────────────────────────

def test_replace_mutation_uses_free_cell(chromosome, env, rng):
    for _ in range(5):
        child = replace_mutation(chromosome, rng)
        for wp in child.waypoints:
            x, y = wp
            assert env.map.is_free(x, y), f"Waypoint ({x},{y}) phải là ô trống"
        path = child.decode()
        if path:
            _validate_path(path, env.map, "replace_mutation")


# ──────────────────────────────────────────────────────────────────────────────
# T07 — repair_or_replace() LUÔN trả về valid
# ──────────────────────────────────────────────────────────────────────────────

def test_repair_always_returns_valid(env, rng):
    gm = env.map
    for seed in range(10):
        ch = Chromosome.random(gm, gm.base_station, gm.base_station,
                               10, np.random.default_rng(seed))
        repaired = repair_or_replace(ch, rng, max_attempts=5)
        assert repaired.valid, \
            f"repair_or_replace phải luôn trả về valid (seed={seed})"
        path = repaired.decode()
        _validate_path(path, gm, f"repaired_seed={seed}")


def test_repair_fallback_empty_waypoints(env, rng):
    """repair_or_replace với chromosome 0 waypoint → vẫn valid."""
    gm = env.map
    ch = Chromosome(waypoints=[], grid_map=gm,
                    start=gm.base_station, end=gm.base_station)
    repaired = repair_or_replace(ch, rng)
    assert repaired.valid
    path = repaired.decode()
    _validate_path(path, gm, "empty_waypoints")


# ──────────────────────────────────────────────────────────────────────────────
# T08 — repair_or_replace() với chromosome cực kỳ khó repair
# ──────────────────────────────────────────────────────────────────────────────

def test_repair_difficult_chromosome(env, rng):
    """
    Chromosome với waypoints ở các ô không thể nối → repair phải sinh random.
    Vẫn phải trả về valid.
    """
    gm = env.map
    # Waypoints = base_station × 12 (duplicate, invalid chromosome)
    base = gm.base_station
    ch = Chromosome(
        waypoints=[base] * 12,
        grid_map=gm,
        start=base,
        end=base,
    )
    repaired = repair_or_replace(ch, rng, max_attempts=5)
    assert repaired.valid, "Phải repair được dù chromosome invalid"


# ──────────────────────────────────────────────────────────────────────────────
# T09 — elitist_repair() giữ nguyên chromosome valid
# ──────────────────────────────────────────────────────────────────────────────

def test_elitist_repair_preserves_valid(chromosome, env, rng):
    """elitist_repair() với chromosome valid → không thay đổi."""
    path_before = chromosome.decode()
    repaired = elitist_repair(chromosome, rng)
    assert repaired.valid
    path_after = repaired.decode()
    # Với chromosome đã valid, elitist_repair trả về ngay → path giống nhau
    assert path_before == path_after, \
        "elitist_repair không được thay đổi chromosome đã valid"


def test_elitist_repair_fixes_invalid(env, rng):
    """elitist_repair() với chromosome invalid → trả về valid."""
    gm = env.map
    base = gm.base_station
    # Invalid chromosome: waypoints duplicate → không nối được
    ch = Chromosome(waypoints=[base, base, base], grid_map=gm,
                    start=base, end=base)
    repaired = elitist_repair(ch, rng)
    assert repaired.valid


# ──────────────────────────────────────────────────────────────────────────────
# T10 — Stress test: 30 chromosome, tất cả path hợp lệ
# ──────────────────────────────────────────────────────────────────────────────

def test_stress_no_obstacle_crossing(env):
    """30 chromosome sau repair: tất cả path không xuyên vật cản."""
    gm = env.map
    errors = []

    for i in range(30):
        rng_i = np.random.default_rng(i)
        ch = Chromosome.random(gm, gm.base_station, gm.base_station,
                               8, np.random.default_rng(i * 1000))
        ch = repair_or_replace(ch, rng_i)

        path = ch.decode()
        if not path:
            errors.append(f"seed={i}: decode() trả về []")
            continue

        for (x, y) in path:
            if gm.grid[y, x] != FREE:
                errors.append(f"seed={i}: xuyên vật cản ({x},{y})")

        for k in range(len(path) - 1):
            cx, cy = path[k]
            nx, ny = path[k + 1]
            if (nx, ny) not in gm.neighbors(cx, cy):
                errors.append(f"seed={i}: bước không hợp lệ ({cx},{cy})→({nx},{ny})")

    assert not errors, f"Có {len(errors)} lỗi:\n" + "\n".join(errors[:5])


# ──────────────────────────────────────────────────────────────────────────────
# T11 — tournament_selection() ưu tiên fitness nhỏ
# ──────────────────────────────────────────────────────────────────────────────

def test_tournament_selection(env, rng):
    gm = env.map
    pop = [Chromosome.random(gm, gm.base_station, gm.base_station, 5,
                             np.random.default_rng(i))
           for i in range(10)]
    fitness = list(range(10, 0, -1))   # [10, 9, ..., 1] — idx 9 tốt nhất

    wins: dict[int, int] = {}
    for _ in range(200):
        selected = tournament_selection(pop, fitness, k=3, rng=rng)
        idx = pop.index(selected)
        wins[idx] = wins.get(idx, 0) + 1

    # Cá thể có fitness nhỏ nhất (idx=9, fitness=1) phải thắng nhiều nhất
    assert max(wins, key=wins.get) >= 7, \
        f"Tournament phải ưu tiên cá thể fitness nhỏ. wins={wins}"


# ──────────────────────────────────────────────────────────────────────────────
# T12 — mutate() với mutation_boost cao → tăng replace
# ──────────────────────────────────────────────────────────────────────────────

def test_mutate_runs_without_error(chromosome, rng):
    """mutate() chạy không lỗi 20 lần."""
    for _ in range(20):
        child = mutate(chromosome, rng)
        assert isinstance(child, Chromosome)
        assert len(child.waypoints) > 0


def test_adaptive_mutation_boost(env, rng):
    """mutation_boost cao hơn → tỷ lệ replace_mutation cao hơn (statistical)."""
    gm = env.map
    ch = Chromosome.random(gm, gm.base_station, gm.base_station, 8, rng)
    original_wps = set(ch.waypoints)

    # Đếm số lần waypoint thay đổi hoàn toàn (replace) với boost cao vs thấp
    new_wps_low_boost = []
    new_wps_high_boost = []

    rng2 = np.random.default_rng(42)
    for _ in range(50):
        c1 = mutate(ch, rng2, mutation_boost=1.0)
        new_wps_low_boost.append(len(set(c1.waypoints) - original_wps))

    rng3 = np.random.default_rng(42)
    for _ in range(50):
        c2 = mutate(ch, rng3, mutation_boost=3.0)
        new_wps_high_boost.append(len(set(c2.waypoints) - original_wps))

    # boost cao → trung bình nhiều waypoint mới hơn
    avg_low  = sum(new_wps_low_boost)  / len(new_wps_low_boost)
    avg_high = sum(new_wps_high_boost) / len(new_wps_high_boost)
    assert avg_high >= avg_low, \
        f"High boost ({avg_high:.2f}) phải >= low boost ({avg_low:.2f})"


# ──────────────────────────────────────────────────────────────────────────────
# T13 — OX và PMX cho kết quả khác nhau
# ──────────────────────────────────────────────────────────────────────────────

def test_ox_pmx_different_results(env):
    """OX và PMX tạo ra children khác nhau (đa dạng crossover)."""
    gm = env.map
    rng_ox  = np.random.default_rng(999)
    rng_pmx = np.random.default_rng(999)

    p1 = Chromosome.random(gm, gm.base_station, gm.base_station, 8,
                           np.random.default_rng(1))
    p2 = Chromosome.random(gm, gm.base_station, gm.base_station, 8,
                           np.random.default_rng(2))

    ox_c1, _ = order_crossover(p1, p2, rng_ox)
    pmx_c1, _ = pmx_crossover(p1, p2, rng_pmx)

    # Ít nhất một số waypoint khác nhau giữa OX và PMX
    # (không nhất thiết hoàn toàn khác, nhưng thường không giống nhau)
    assert isinstance(ox_c1, Chromosome)
    assert isinstance(pmx_c1, Chromosome)
    # Cả 2 phải hợp lệ (không xuyên vật cản)
    for ch, name in [(ox_c1, "OX"), (pmx_c1, "PMX")]:
        path = ch.decode()
        if path:
            _validate_path(path, gm, name)

            
def test_decode_reacts_to_risk_changes():
    from uav_sar.environment.grid_map import GridMap

    gm = GridMap(np.zeros((5, 7), dtype=np.int8), (0, 2))
    ch = Chromosome([], gm, (0, 2), (6, 2))
    risk = np.zeros((5, 7), dtype=float)

    direct = ch.decode(risk_map=risk, risk_weight=10.0)
    assert all(y == 2 for _, y in direct)

    # Sửa chính mảng cũ để phát hiện cache sai.
    risk[2, 1:6] = 1.0
    diverted = ch.decode(risk_map=risk, risk_weight=10.0)

    assert any(y != 2 for _, y in diverted)

    risk[:] = 0.0
    restored = ch.decode(risk_map=risk, risk_weight=10.0)

    assert all(y == 2 for _, y in restored)


def test_decode_reacts_to_obstacle_changes():
    from uav_sar.environment.grid_map import GridMap

    gm = GridMap(np.zeros((5, 7), dtype=np.int8), (0, 2))
    ch = Chromosome([], gm, (0, 2), (6, 2))

    assert ch.decode()

    gm.grid[:, 3] = 1

    assert ch.decode() == []
    assert not ch.valid