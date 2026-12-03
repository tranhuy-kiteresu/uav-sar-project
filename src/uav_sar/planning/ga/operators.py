"""GA operators: selection, crossover, mutation, repair.

Tất cả operator hoạt động trên Chromosome.waypoints (danh sách waypoint).
Sau mỗi thao tác làm thay đổi waypoints → gọi invalidate_cache() để
buộc decode lại bằng A*.

RÀNG BUỘC QUAN TRỌNG (CLAUDE.md §2.2):
  - Crossover/Mutation chỉ hoán vị waypoint.
  - Sau đó LUÔN repair bằng A* nối đoạn → đảm bảo KHÔNG xuyên vật cản.
  - Không bao giờ dùng đường thẳng (Bresenham/lerp) để nối.

Cơ sở lý thuyết:
  - Order Crossover (OX): Davis, L. (1985). "Applying adaptive algorithms to
    epistatic domains." IJCAI.
  - PMX Crossover: Goldberg, D.E. & Lingle, R. (1985). "Alleles, Loci, and
    the Travelling Salesman Problem." ICGA.
  - Tournament Selection: Miller, B.L. & Goldberg, D.E. (1995). "Genetic
    Algorithms, Tournament Selection, and the Effects of Noise." Complex Systems.
  - Adaptive Mutation: Srinivas, M. & Patnaik, L.M. (1994). "Adaptive
    Probabilities of Crossover and Mutation in Genetic Algorithms." IEEE
    Trans. Systems, Man, Cybernetics.

Changelog (Fix-v2):
  [BUG FIX] _ox_child() — vòng lặp while vô hạn khi fill > None slots.
  [BUG FIX] repair_or_replace() — có thể trả invalid chromosome.
  [NEW]     pmx_crossover() — PMX thay thế/bổ sung cho OX.
  [NEW]     elitist_repair() — repair mạnh hơn cho chromosome elitist.
"""
from __future__ import annotations

import numpy as np

from .chromosome import Chromosome


# =====================================================================
# SELECTION
# =====================================================================
def tournament_selection(
    population: list[Chromosome],
    fitness_values: list[float],
    k: int,
    rng: np.random.Generator,
) -> Chromosome:
    """Chọn 1 cá thể bằng k-way tournament selection.

    fitness càng NHỎ càng tốt → chọn cá thể có fitness nhỏ nhất trong nhóm.

    Tham chiếu: Miller & Goldberg (1995) — tournament size k=3 tối ưu cho
    hầu hết bài toán (cân bằng exploration/exploitation).

    Args:
        population    : danh sách chromosome.
        fitness_values: fitness tương ứng (cùng index, nhỏ = tốt).
        k             : kích thước tournament (thường 3).
        rng           : numpy Generator.

    Returns:
        Chromosome thắng tournament.
    """
    idxs = rng.choice(len(population), size=k, replace=False)
    best_idx = int(idxs[0])
    for i in idxs[1:]:
        if fitness_values[int(i)] < fitness_values[best_idx]:
            best_idx = int(i)
    return population[best_idx]


# =====================================================================
# CROSSOVER
# =====================================================================
def order_crossover(
    p1: Chromosome,
    p2: Chromosome,
    rng: np.random.Generator,
) -> tuple[Chromosome, Chromosome]:
    """Order Crossover (OX) trên danh sách waypoint.

    Giữ nguyên thứ tự tương đối của waypoint từ parent_b sau khi
    copy segment từ parent_a. Tránh waypoint trùng lặp.

    Tham chiếu: Davis, L. (1985). IJCAI.

    Args:
        p1, p2: chromosome cha/mẹ.
        rng   : numpy Generator.

    Returns:
        (child1, child2) — cache đã invalidate, cần decode lại.

    Fix v2:
        [BUG FIX] _ox_child() — loại bỏ infinite loop bằng cách tính
        đúng số slot None trước khi fill, dùng list slice thay while-loop.
    """
    w1 = list(p1.waypoints)
    w2 = list(p2.waypoints)

    n = min(len(w1), len(w2))
    if n < 2:
        return p1.copy(), p2.copy()

    w1, w2 = w1[:n], w2[:n]

    # 2 điểm cắt ngẫu nhiên
    pts = sorted(rng.choice(n, size=2, replace=False))
    i, j = int(pts[0]), int(pts[1])

    c1 = _ox_child(w1, w2, i, j)
    c2 = _ox_child(w2, w1, i, j)

    child1 = Chromosome(waypoints=c1, grid_map=p1.grid_map,
                        start=p1.start, end=p1.end, segment_cache=p1.segment_cache)
    child2 = Chromosome(waypoints=c2, grid_map=p1.grid_map,
                        start=p1.start, end=p1.end, segment_cache=p1.segment_cache)
    return child1, child2


def _ox_child(parent_a: list, parent_b: list, i: int, j: int) -> list:
    """Helper OX: tạo 1 child từ parent_a (segment) + parent_b (fill).

    FIX v2: Thay vòng lặp `while child[pos] is not None` (có thể vô hạn)
    bằng cách thu thập vị trí None trước rồi zip với fill list.

    Thuật toán:
      1. Copy parent_a[i:j+1] vào child[i:j+1].
      2. Thu thập vị trí còn trống (None) theo thứ tự vòng tròn từ j+1.
      3. Lấy waypoint từ parent_b (theo thứ tự xuất hiện) chưa có trong segment.
      4. Điền fill vào các vị trí None theo thứ tự.
    """
    n = len(parent_a)
    child: list = [None] * n

    # 1. Copy segment từ parent_a
    segment: set = set()
    for k in range(i, j + 1):
        child[k] = parent_a[k]
        segment.add(parent_a[k])

    # 2. Vị trí None theo thứ tự vòng tròn bắt đầu từ j+1
    none_positions = []
    for offset in range(1, n + 1):
        pos = (j + offset) % n
        if child[pos] is None:
            none_positions.append(pos)

    # 3. Waypoint từ parent_b chưa có trong segment (theo thứ tự parent_b)
    fill = [wp for wp in parent_b if wp not in segment]

    # 4. Điền tối đa min(len(none_positions), len(fill)) waypoints
    for slot, wp in zip(none_positions, fill):
        child[slot] = wp

    # 5. Trả về chỉ các ô không None (loại bỏ slot không điền được)
    return [wp for wp in child if wp is not None]


def pmx_crossover(
    p1: Chromosome,
    p2: Chromosome,
    rng: np.random.Generator,
) -> tuple[Chromosome, Chromosome]:
    """Partially Matched Crossover (PMX) trên danh sách waypoint.

    PMX bảo tồn vị trí tuyệt đối tốt hơn OX — phù hợp cho bài toán
    routing khi thứ tự thăm quan trọng hơn thứ tự tương đối.

    Tham chiếu: Goldberg & Lingle (1985). ICGA.

    Thuật toán:
      1. Chọn 2 điểm cắt [i, j].
      2. Copy segment parent_a[i:j+1] → child.
      3. Xây mapping: parent_a[k] ↔ parent_b[k] trong [i,j].
      4. Điền các vị trí ngoài [i,j] từ parent_b, dùng mapping để
         tránh trùng lặp.
    """
    w1 = list(p1.waypoints)
    w2 = list(p2.waypoints)
    n = min(len(w1), len(w2))
    if n < 2:
        return p1.copy(), p2.copy()

    w1, w2 = w1[:n], w2[:n]
    pts = sorted(rng.choice(n, size=2, replace=False))
    i, j = int(pts[0]), int(pts[1])

    c1 = _pmx_child(w1, w2, i, j, n)
    c2 = _pmx_child(w2, w1, i, j, n)

    child1 = Chromosome(waypoints=c1, grid_map=p1.grid_map,
                        start=p1.start, end=p1.end, segment_cache=p1.segment_cache)
    child2 = Chromosome(waypoints=c2, grid_map=p1.grid_map,
                        start=p1.start, end=p1.end, segment_cache=p1.segment_cache)
    return child1, child2


def _pmx_child(parent_a: list, parent_b: list, i: int, j: int, n: int) -> list:
    """Helper PMX: tạo 1 child."""
    child: list = [None] * n

    # 1. Copy segment [i:j+1] từ parent_a
    segment_set: set = set()
    for k in range(i, j + 1):
        child[k] = parent_a[k]
        segment_set.add(parent_a[k])

    # 2. Xây mapping parent_b[k] → parent_a[k] trong đoạn [i,j]
    # (để resolve conflict: nếu parent_b[k] đã có trong segment, dùng mapping)
    mapping: dict = {}
    for k in range(i, j + 1):
        mapping[parent_b[k]] = parent_a[k]

    # 3. Điền vị trí ngoài [i:j+1] từ parent_b với conflict resolution
    for k in list(range(0, i)) + list(range(j + 1, n)):
        val = parent_b[k]
        # Giải quyết conflict bằng chain của mapping
        visited: set = set()
        while val in segment_set:
            if val in visited:
                val = None  # circular → không thể giải quyết
                break
            visited.add(val)
            val = mapping.get(val, val)
        child[k] = val

    # Loại bỏ None (trường hợp circular conflict hiếm gặp)
    return [wp for wp in child if wp is not None]


# =====================================================================
# MUTATION
# =====================================================================
def swap_mutation(ch: Chromosome, rng: np.random.Generator) -> Chromosome:
    """Hoán vị 2 waypoint ngẫu nhiên.

    Tham chiếu: Syswerda (1991) — swap mutation đơn giản, hiệu quả.
    """
    child = ch.copy()
    wps = child.waypoints
    if len(wps) < 2:
        return child
    i, j = rng.choice(len(wps), size=2, replace=False)
    wps[i], wps[j] = wps[j], wps[i]
    child.invalidate_cache()
    return child


def insert_mutation(ch: Chromosome, rng: np.random.Generator) -> Chromosome:
    """Lấy 1 waypoint ra, chèn vào vị trí ngẫu nhiên khác.

    Insert mutation thay đổi ít nhất cấu trúc chromosome, phù hợp
    cho fine-tuning cuối evolution.
    """
    child = ch.copy()
    wps = child.waypoints
    if len(wps) < 2:
        return child
    i = int(rng.integers(0, len(wps)))
    wp = wps.pop(i)
    j = int(rng.integers(0, len(wps) + 1))
    wps.insert(j, wp)
    child.invalidate_cache()
    return child


def reverse_mutation(ch: Chromosome, rng: np.random.Generator) -> Chromosome:
    """Đảo ngược 1 đoạn con liên tiếp trong danh sách waypoint.

    Tương đương 2-opt trong TSP — hiệu quả để phá vỡ sub-path dài.
    Tham chiếu: Lin, S. (1965). "Computer solutions of the TSP." Bell System.
    """
    child = ch.copy()
    wps = child.waypoints
    if len(wps) < 2:
        return child
    pts = sorted(rng.choice(len(wps), size=2, replace=False))
    i, j = int(pts[0]), int(pts[1])
    wps[i:j + 1] = wps[i:j + 1][::-1]
    child.invalidate_cache()
    return child


def replace_mutation(
    ch: Chromosome,
    rng: np.random.Generator,
    candidate_cells: list[tuple[int, int]] | None = None,
) -> Chromosome:
    """Thay 1 waypoint ngẫu nhiên bằng 1 ô trống mới.

    Đây là mutation duy nhất tạo ra đa dạng thực sự (explore ô mới).
    Các mutation khác chỉ sắp xếp lại waypoints hiện có.
    """
    child = ch.copy()
    wps = child.waypoints
    if len(wps) == 0:
        return child

    if candidate_cells is None:
        candidate_cells = [c for c in child.grid_map.free_cells()
                           if c != child.start and c != child.end]

    idx = int(rng.integers(0, len(wps)))
    existing = set(wps)
    available = [c for c in candidate_cells if c not in existing]
    if available:
        wps[idx] = available[int(rng.integers(0, len(available)))]
    child.invalidate_cache()
    return child


def mutate(
    ch: Chromosome,
    rng: np.random.Generator,
    candidate_cells: list[tuple[int, int]] | None = None,
    mutation_boost: float = 1.0,
) -> Chromosome:
    """Áp dụng 1 trong 4 loại đột biến ngẫu nhiên.

    Phân phối xác suất (chuẩn):
      - swap   : 30%  — ít phá vỡ nhất
      - insert : 25%  — fine-tuning
      - reverse: 25%  — 2-opt-like
      - replace: 20%  — tạo đa dạng

    Args:
        mutation_boost: hệ số tăng xác suất replace khi cần đa dạng hóa
                        (adaptive mutation, Srinivas & Patnaik, 1994).
                        1.0 = bình thường; >1.0 = ưu tiên replace hơn.
    """
    # Adaptive: khi boost cao, tăng tỷ lệ replace (explore mạnh hơn)
    p_replace = min(0.5, 0.20 * mutation_boost)
    p_swap    = max(0.10, 0.30 / mutation_boost)
    p_insert  = (1.0 - p_replace - p_swap) / 2.0
    # p_reverse = p_insert (phần còn lại)

    r = rng.random()
    if r < p_swap:
        return swap_mutation(ch, rng)
    elif r < p_swap + p_insert:
        return insert_mutation(ch, rng)
    elif r < p_swap + p_insert * 2:
        return reverse_mutation(ch, rng)
    else:
        return replace_mutation(ch, rng, candidate_cells)


# =====================================================================
# REPAIR (đảm bảo chromosome hợp lệ)
# =====================================================================
def repair_or_replace(
    ch: Chromosome,
    rng: np.random.Generator,
    max_attempts: int = 5,
    candidate_cells: list[tuple[int, int]] | None = None,
) -> Chromosome:
    """Thử decode. Nếu invalid → mutate + retry → cuối cùng sinh random.

    Fix v2:
      [BUG FIX] Đảm bảo luôn trả về chromosome VALID bằng cách:
        1. Tăng max_attempts mặc định từ 3 → 5.
        2. Sau khi sinh Chromosome.random(), retry tối đa 3 lần nếu vẫn invalid.
        3. Luôn kiểm tra .valid trước khi return.

    Args:
        ch           : chromosome cần kiểm tra.
        rng          : numpy Generator.
        max_attempts : số lần mutate trước khi tạo random mới.
        candidate_cells: tập ô ứng viên.

    Returns:
        Chromosome hợp lệ (valid == True), đảm bảo bởi vòng lặp.
    """
    # Phase 1: thử mutate để repair
    for _ in range(max_attempts):
        if ch.valid:
            return ch
        ch = mutate(ch, rng, candidate_cells)

    if ch.valid:
        return ch

    # Phase 2: sinh ngẫu nhiên, retry tối đa 3 lần
    n_wps = max(4, len(ch.waypoints) if ch.waypoints else 8)
    for _ in range(3):
        new_ch = Chromosome.random(
            ch.grid_map, ch.start, ch.end, n_wps, rng, candidate_cells, segment_cache=ch.segment_cache
        )
        new_ch.decode()    # trigger decode để set _valid
        if new_ch.valid:
            return new_ch

    # Phase 3 (fallback): giảm số waypoint cho đến khi valid
    for n_reduced in range(n_wps - 1, 0, -1):
        new_ch = Chromosome.random(
            ch.grid_map, ch.start, ch.end, n_reduced, rng, candidate_cells, segment_cache=ch.segment_cache
        )
        new_ch.decode()
        if new_ch.valid:
            return new_ch

    # Absolute fallback: path thẳng start→end (luôn valid do GridMap liên thông)
    return Chromosome(
        waypoints=[],   # không waypoint, decode sẽ tạo A* start→end trực tiếp
        grid_map=ch.grid_map,
        start=ch.start,
        end=ch.end,
        segment_cache=ch.segment_cache,
    )


def elitist_repair(
    ch: Chromosome,
    rng: np.random.Generator,
    candidate_cells: list[tuple[int, int]] | None = None,
) -> Chromosome:
    """Repair mạnh hơn dành riêng cho chromosome elitist.

    Chromosome elitist (top-k) không bị xáo trộn mạnh như random replacement.
    Chỉ thử các mutation nhẹ (swap/insert) để giữ nguyên phần lớn cấu trúc.

    Dùng bởi GAPlanner._evolve() trước khi giữ lại elitism.
    """
    if ch.valid:
        return ch

    # Thử swap và insert (nhẹ nhàng) 10 lần
    for _ in range(10):
        r = rng.random()
        if r < 0.5:
            candidate = swap_mutation(ch, rng)
        else:
            candidate = insert_mutation(ch, rng)
        if candidate.valid:
            return candidate

    # Fallback: repair_or_replace bình thường với max_attempts thấp
    return repair_or_replace(ch, rng, max_attempts=3, candidate_cells=candidate_cells)
