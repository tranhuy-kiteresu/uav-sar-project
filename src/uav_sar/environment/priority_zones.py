"""Vùng ưu tiên P1 > P2 > P3.
priority[y, x] ∈ {1, 2, 3}; 1 = ưu tiên cao nhất. Vật cản vẫn mang nhãn nhưng không bị quét."""
import numpy as np

P1, P2, P3 = 1, 2, 3


class PriorityZones:
    def __init__(self, priority, weights):
        self.priority = np.asarray(priority, dtype=np.int8)
        self.weights = {P1: weights["P1"], P2: weights["P2"], P3: weights["P3"]}

    def weight_map(self):
        """Ma trận trọng số coverage theo từng ô."""
        wm = np.zeros(self.priority.shape, dtype=float)
        for p, w in self.weights.items():
            wm[self.priority == p] = w
        return wm

    def zone_of(self, x, y):
        return int(self.priority[y, x])

    def region_ids(self, grid_map) -> np.ndarray:
        """Number connected free P1 regions; IDs reveal regions, never target positions."""
        ids = np.zeros(self.priority.shape, dtype=int)
        next_id = 0
        for x, y in grid_map.free_cells():
            if self.priority[y, x] != P1 or ids[y, x]:
                continue
            next_id += 1
            ids[y, x] = next_id
            queue = [(x, y)]
            for cx, cy in queue:
                for nx, ny in ((cx-1, cy), (cx+1, cy), (cx, cy-1), (cx, cy+1)):
                    if grid_map.is_free(nx, ny) and self.priority[ny, nx] == P1 and not ids[ny, nx]:
                        ids[ny, nx] = next_id
                        queue.append((nx, ny))
        return ids

    @classmethod
    def generate(cls, grid_map, cfg, rng):
        z = cfg["zones"]
        h, w = grid_map.height, grid_map.width
        yy, xx = np.mgrid[0:h, 0:w]
        pri = np.full((h, w), P3, dtype=np.int8)

        free = grid_map.free_cells()
        centers = []
        for _ in range(z["p1_count"]):
            cx, cy = free[int(rng.integers(0, len(free)))]
            r = int(rng.integers(z["p1_radius"][0], z["p1_radius"][1] + 1))
            centers.append((cx, cy, r))

        # P2 trước (vòng ngoài), rồi P1 ghi đè (lõi)
        for cx, cy, r in centers:
            d = np.hypot(xx - cx, yy - cy)
            pri[(d <= r + z["p2_margin"]) & (pri > P2)] = P2
        for cx, cy, r in centers:
            d = np.hypot(xx - cx, yy - cy)
            pri[d <= r] = P1
        return cls(pri, z["weights"])
