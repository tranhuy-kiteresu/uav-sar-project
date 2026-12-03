"""Xác định KHU VỰC CẦN TÌM KIẾM và đo độ bao phủ (coverage).
- Ô cần quét = ô trống (không phải vật cản).
- Coverage có trọng số: P1 > P2 > P3.
Dùng lại ở re-plan: 'các ô chưa quét còn lại'."""
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from ..environment.grid_map import GridMap


class SearchArea:
    def __init__(self, env):
        self.env = env
        self.target_mask = env.map.free_mask.copy()          # ô cần quét
        if env.cfg.get("assignment", {}).get("version") == "assignment-p1p2-v1":
            self.target_mask &= np.isin(env.zones.priority, (1, 2))
        self.weights = env.zones.weight_map() * self.target_mask

    def remaining_mask(self, scanned):
        return self.target_mask & ~scanned

    def remaining_cells(self, scanned, zone=None):
        """Danh sách (x, y) chưa quét; lọc theo vùng ưu tiên nếu zone ∈ {1,2,3}."""
        mask = self.remaining_mask(scanned)
        if zone is not None:
            mask &= (self.env.zones.priority == zone)
        ys, xs = np.nonzero(mask)
        return list(zip(xs.tolist(), ys.tolist()))

    def coverage(self, scanned):
        """Tỉ lệ ô đã quét (không trọng số), 0..1."""
        total = self.target_mask.sum()
        return float((scanned & self.target_mask).sum() / total) if total else 0.0

    def weighted_coverage(self, scanned):
        """Coverage có trọng số ưu tiên, 0..1."""
        tot = self.weights.sum()
        return float(self.weights[scanned & self.target_mask].sum() / tot) if tot else 0.0

    def coverage_by_zone(self, scanned):
        out = {}
        for z in (1, 2, 3):
            m = self.target_mask & (self.env.zones.priority == z)
            out[f"P{z}"] = float((scanned & m).sum() / m.sum()) if m.sum() else 1.0
        return out


def lawnmower_order(grid_map: "GridMap") -> list[tuple[int, int]]:
    """List free cells in alternating row directions; connectors still need A*."""
    cells = []
    for y in range(grid_map.height):
        xs = range(grid_map.width) if y % 2 == 0 else range(grid_map.width-1, -1, -1)
        cells.extend((x, y) for x in xs if grid_map.is_free(x, y))
    return cells


def row_endpoints(grid_map: "GridMap", target_mask=None) -> list[tuple[int, int]]:
    """Return each free horizontal interval's ends, in alternating row order."""
    eligible = lambda x, y: grid_map.is_free(x, y) and (target_mask is None or target_mask[y, x])
    points = []
    for y in range(grid_map.height):
        ends = []
        x = 0
        while x < grid_map.width:
            if not eligible(x, y):
                x += 1
                continue
            start = x
            while x + 1 < grid_map.width and eligible(x + 1, y):
                x += 1
            ends.append((start, y))
            if x != start:
                ends.append((x, y))
            x += 1
        points.extend(ends if y % 2 == 0 else ends[::-1])
    return points
