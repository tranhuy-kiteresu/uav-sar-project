"""Bản đồ lưới 2D: ô trống / vật cản. Sinh ngẫu nhiên có seed, đảm bảo liên thông."""
from collections import deque
import math
import numpy as np

FREE = 0
OBSTACLE = 1

# 8 hướng di chuyển: (dx, dy, chi phí tương đối)
NEIGHBORS_4 = [(1, 0), (-1, 0), (0, 1), (0, -1)]
NEIGHBORS_8 = NEIGHBORS_4 + [(1, 1), (1, -1), (-1, 1), (-1, -1)]


class GridMap:
    """grid[y, x]: 0 = trống, 1 = vật cản. Tọa độ dùng (x, y)."""

    def __init__(self, grid, base_station):
        self.grid = np.asarray(grid, dtype=np.int8)
        self.height, self.width = self.grid.shape
        self.base_station = tuple(base_station)

    # ---------- truy vấn ----------
    def in_bounds(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    def is_free(self, x, y):
        return self.in_bounds(x, y) and self.grid[y, x] == FREE

    @property
    def free_mask(self):
        return self.grid == FREE

    def free_cells(self):
        ys, xs = np.nonzero(self.free_mask)
        return list(zip(xs.tolist(), ys.tolist()))

    def neighbors(self, x, y, diagonal=True, corner_cutting=False):
        """Các ô láng giềng hợp lệ. Mặc định cấm cắt chéo qua góc vật cản."""
        dirs = NEIGHBORS_8 if diagonal else NEIGHBORS_4
        out = []
        for dx, dy in dirs:
            nx, ny = x + dx, y + dy
            if not self.is_free(nx, ny):
                continue
            if dx != 0 and dy != 0 and not corner_cutting:
                if not (self.is_free(x + dx, y) and self.is_free(x, y + dy)):
                    continue
            out.append((nx, ny))
        return out

    def reachable_from(self, start, **kw):
        """BFS: tập ô có thể đến được từ start."""
        seen = {start}
        q = deque([start])
        while q:
            cx, cy = q.popleft()
            for n in self.neighbors(cx, cy, **kw):
                if n not in seen:
                    seen.add(n)
                    q.append(n)
        return seen

    # ---------- sinh bản đồ ----------
    @classmethod
    def generate(cls, cfg: dict, rng: np.random.Generator) -> "GridMap":
        """Preserve legacy RNG, or apply an explicit bounded map-quality distribution."""
        m = cfg["map"]
        version = m.get("generator_version", "legacy-connected-v1")
        if version == "legacy-connected-v1":
            return cls._generate_candidate(cfg, rng)
        if version != "connected-quality-v2":
            raise ValueError("Unsupported map generator version")
        gate = m.get("quality_gate", {})
        if not isinstance(gate, dict) or set(gate) != {
                "min_reachable_fraction", "max_attempts", "max_placement_draws"}:
            raise ValueError("Explicit map quality_gate fields required")
        fraction = gate["min_reachable_fraction"]
        if (isinstance(fraction, bool) or not isinstance(fraction, (int, float)) or
                not math.isfinite(fraction) or not 0 < fraction <= 1):
            raise ValueError("Invalid minimum reachable fraction")
        integers = [m["width"], m["height"], *m["obstacle_blob_size"],
                    gate["max_attempts"], gate["max_placement_draws"]]
        if any(isinstance(v, bool) or not isinstance(v, int) or v < 1 for v in integers):
            raise ValueError("Positive integer dimensions/blob sizes/attempt limits required")
        density = m["obstacle_density"]
        lo, hi = m["obstacle_blob_size"]
        base = m["base_station"]
        if (len(base) != 2 or any(isinstance(v, bool) or not isinstance(v, int) for v in base)
                or not 0 <= base[0] < m["width"] or not 0 <= base[1] < m["height"]
                or not lo <= hi <= min(m["width"], m["height"])
                or isinstance(density, bool) or not math.isfinite(density) or not 0 <= density < 1):
            raise ValueError("Invalid quality-map geometry/density")
        attempts = []
        for index in range(gate["max_attempts"]):
            gm = cls._generate_candidate(cfg, rng, gate["max_placement_draws"])
            accepted = gm.generation_info["reachable_fraction"] >= fraction
            attempts.append({"attempt": index + 1, **gm.generation_info,
                             "accepted": accepted,
                             "reason": None if accepted else "reachable_fraction_below_gate"})
            if accepted:
                gm.generation_info = {"version": version, "quality_gate": dict(gate),
                                      "accepted_attempt": index + 1, "attempts": attempts,
                                      "reachable_cells": len(gm.free_cells()),
                                      "reachable_fraction": len(gm.free_cells()) / gm.grid.size}
                return gm
        raise ValueError("Map quality gate exhausted; attempts=" + str(attempts))

    @classmethod
    def _generate_candidate(cls, cfg, rng, placement_limit=None):
        m = cfg["map"]
        w, h = m["width"], m["height"]
        base = tuple(m["base_station"])
        grid = np.zeros((h, w), dtype=np.int8)

        target = int(m["obstacle_density"] * w * h)
        lo, hi = m["obstacle_blob_size"]
        placed = 0
        draws = 0
        while placed < target:
            draws += 1
            if placement_limit is not None and draws > placement_limit:
                raise ValueError("Map obstacle placement exhausted before quality check")
            bw, bh = rng.integers(lo, hi + 1, size=2)
            x0 = int(rng.integers(0, max(1, w - bw)))
            y0 = int(rng.integers(0, max(1, h - bh)))
            grid[y0:y0 + bh, x0:x0 + bw] = OBSTACLE
            placed = int(grid.sum())

        # Luôn chừa vùng an toàn quanh trạm điều khiển
        bx, by = base
        grid[max(0, by - 1):by + 2, max(0, bx - 1):bx + 2] = FREE

        gm = cls(grid, base)
        raw_free = int((grid == FREE).sum())
        gm._remove_unreachable()
        gm.generation_info = {"version": "legacy-connected-v1", "raw_free_cells": raw_free,
                              "reachable_cells": len(gm.free_cells()),
                              "reachable_fraction": len(gm.free_cells()) / grid.size}
        return gm

    def _remove_unreachable(self):
        """Ô trống không với tới được từ trạm → chuyển thành vật cản
        (tránh nạn nhân/vùng quét nằm ở nơi UAV không bao giờ đến)."""
        reach = self.reachable_from(self.base_station)
        for (x, y) in self.free_cells():
            if (x, y) not in reach:
                self.grid[y, x] = OBSTACLE
