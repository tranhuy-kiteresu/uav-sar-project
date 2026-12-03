"""UAV mô phỏng: di chuyển trên lưới, quét, tiêu hao pin, phát hiện nạn nhân.

Quy ước:
  - Tọa độ (x, y); mảng truy cập arr[y, x].
  - footprint(): hình tròn Euclidean (thực tế hơn hình vuông).
  - move_to() gồm bay và quét; scan() riêng chỉ dùng khi chủ động quét tại chỗ.
  - must_return() dùng return_cost_wh() từ EnergyModel — đúng semantics.
"""
from __future__ import annotations
import math
import hashlib
import json
import numpy as np

from .sensors import InternalFaults
from .state import UAVState
from .energy_model import EnergyModel
from .mission_budget import WindBudget, runtime_wind_reason
from ..utils.seed import make_rng


class UAV:
    """UAV multirotor bay trên GridMap, quét vùng tìm kiếm và phát hiện nạn nhân."""

    def __init__(self, env, cfg: dict, seed: int | None = None, initial_scan: bool = True,
                 faults: dict | None = None) -> None:
        self.env = env
        self.cfg = cfg
        u, b = cfg["uav"], cfg["battery"]

        self.scan_radius: int = u["scan_radius"]
        self.diagonal: bool = u["allow_diagonal"]
        self.corner_cutting: bool = u["allow_corner_cutting"]
        self.detect_prob: float = u["detection_prob"]
        self.reserve_ratio: float = b["reserve_ratio"]
        self.energy = EnergyModel(cfg)
        self.gps_min_quality = u["gps_navigation_min_quality"]
        if not math.isfinite(self.gps_min_quality) or not 0 <= self.gps_min_quality <= 1:
            raise ValueError("Invalid GPS navigation quality threshold")
        self.rng = make_rng(cfg["seed"] if seed is None else seed)
        self.search_sensor = cfg.get("search_study")
        self.sensor_seed = (cfg["seed"] if seed is None else seed) + (self.search_sensor["sensor_seed_offset"] if self.search_sensor else 0)
        self.scan_visits: dict[tuple, int] = {}
        self.last_scan: dict | None = None
        self.scan_index = 0

        h, w = env.map.height, env.map.width
        self.scanned: np.ndarray = np.zeros((h, w), dtype=bool)

        bx, by = env.map.base_station
        self.state = UAVState(
            bx, by,
            battery_wh=b["capacity_wh"],
            battery_capacity_wh=b["capacity_wh"],
            path=[(bx, by)],
            time_s=env.t,
        )
        self.found_ids: set[int] = set()
        self.faults = InternalFaults(faults)
        self.sync_faults()

        # Quét tại vị trí xuất phát (không tính dwell energy cho lần khởi động)
        if initial_scan:
            self._mark_scanned()
            self._detect_victims()
    def sync_faults(self) -> None:
        """Observe current boundary and share the same cost factor with planning."""
        self.faults.update(self.state)
        self.energy.drain_factor = self.state.battery_drain_factor

    def navigation_stop_reason(self) -> str | None:
        """Reject navigation without a modeled functioning motor/localization source."""
        if not self.state.motor_ok:
            return "motor_fault_navigation_unavailable"
        if self.state.gps_quality < self.gps_min_quality:
            return "gps_navigation_unavailable"
        return None

    def _advance_time(self, dt: float) -> None:
        """Tiến đồng hồ mô phỏng theo thời lượng hành động."""
        self.env.step(dt)
        self.state.time_s = self.env.t
    # ------------------------------------------------------------------
    # Di chuyển
    # ------------------------------------------------------------------
    def can_move_to(self, nx: int, ny: int) -> bool:
        """Kiểm tra ô (nx, ny) có phải láng giềng hợp lệ không."""
        return (nx, ny) in self.env.map.neighbors(
            self.state.x, self.state.y,
            diagonal=self.diagonal,
            corner_cutting=self.corner_cutting,
        )


    def move_to(self, nx: int, ny: int) -> bool:
        """Di chuyển và quét; từ chối nếu thiếu tổng năng lượng."""
        if self.navigation_stop_reason() or not self.can_move_to(nx, ny):
            return False

        s = self.state
        wind_speed, wind_dir = self._current_wind()
        if "mission_budget" in self.cfg and runtime_wind_reason(
                self.cfg,WindBudget.from_dict(self.cfg["mission_budget"]),wind_speed):
            return False

        dist_m, fly_s, fly_wh = self.energy.move_cost(
            nx - s.x,
            ny - s.y,
            wind_speed=wind_speed,
            wind_dir_deg=wind_dir,
        )
        scan_s, scan_wh = self.energy.scan_cost()

        if fly_wh + scan_wh > s.battery_wh:
            return False

        s.x, s.y = nx, ny
        s.distance_m += dist_m
        # Charge the atomic action once to preserve the exact-budget boundary.
        s.energy_used_wh += fly_wh + scan_wh
        s.battery_wh -= fly_wh + scan_wh
        s.path.append((nx, ny))

        self._advance_time(fly_s)
        self._advance_time(scan_s)
        cells = self.footprint()
        self._mark_scanned(cells)
        self._detect_victims(cells)
        self.sync_faults()
        return True

    def hover(self, duration_s: float) -> bool:
        """Wait without scanning; consume hover power and advance the shared clock."""
        if not math.isfinite(duration_s) or duration_s < 0:
            raise ValueError("Hover duration must be finite and nonnegative")
        if self.navigation_stop_reason():
            return False
        cost=self.energy.hover_w*duration_s*self.energy.drain_factor/3600.
        if cost>self.state.battery_wh:
            return False
        self.state.battery_wh-=cost
        self.state.energy_used_wh+=cost
        self._advance_time(duration_s)
        self.sync_faults()
        return True

    def follow_path(self, path: list[tuple[int, int]]) -> bool:
        """Bay theo danh sách ô kế tiếp (không gồm ô hiện tại).

        Dừng và trả False nếu bất kỳ bước nào thất bại.
        """
        for (x, y) in path:
            if not self.move_to(x, y):
                return False
        return True

    # ------------------------------------------------------------------
    # Quét
    # ------------------------------------------------------------------
    def footprint(self) -> list[tuple[int, int]]:
        """Các ô nằm trong vùng quét hình tròn Euclidean quanh vị trí hiện tại.

        Chỉ trả về ô trống (không tính vật cản).
        """
        s, r, m = self.state, self.scan_radius, self.env.map
        cells = []
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if dx * dx + dy * dy <= r * r:   # hình tròn Euclidean
                    x, y = s.x + dx, s.y + dy
                    if m.in_bounds(x, y) and m.grid[y, x] == 0:
                        cells.append((x, y))
        return cells

    def scan(self) -> list:
        """Quét và cập nhật trạng thái nếu đủ năng lượng."""
        if self.navigation_stop_reason():
            raise ValueError("Navigation unavailable for controlled scan hover")
        dt, energy_wh = self.energy.scan_cost()

        if energy_wh > self.state.battery_wh:
            raise ValueError("Không đủ năng lượng để quét")

        cells = self.footprint()

        self.state.energy_used_wh += energy_wh
        self.state.battery_wh -= energy_wh
        self._advance_time(dt)

        self._mark_scanned(cells)
        found = self._detect_victims(cells)
        self.sync_faults()
        return found

    # ------------------------------------------------------------------
    # Kiểm tra pin
    # ------------------------------------------------------------------
    def must_return(
        self,
        dist_cells_to_base: int,
        wind_speed: float = 0.0,
    ) -> bool:
        """Kiểm tra xem UAV có đủ pin để bay về trạm an toàn không.

        Args:
            dist_cells_to_base: số ô BFS từ vị trí hiện tại đến trạm.
            wind_speed        : tốc độ gió hiện tại (m/s) cho worst-case.

        Returns:
            True nếu PHẢI về trạm ngay (pin không đủ cho thêm bất kỳ nhiệm vụ nào).
        """
        need_wh = self.energy.return_cost_wh(dist_cells_to_base, wind_speed)
        floor_wh = self.reserve_ratio * self.state.battery_capacity_wh
        return self.state.battery_wh - need_wh <= floor_wh

    # ------------------------------------------------------------------
    # Helpers nội bộ
    # ------------------------------------------------------------------
    def _current_wind(self) -> tuple[float, float]:
        """Lấy (wind_speed, wind_dir_deg) từ môi trường nếu có."""
        w = getattr(self.env, "weather", None)
        if w is None:
            return 0.0, 0.0
        return getattr(w, "wind_speed", 0.0), getattr(w, "wind_dir", 0.0)

    def _mark_scanned(self, cells: list[tuple[int, int]] | None = None) -> None:
        """Đánh dấu tập ô đã quét. Nếu cells=None thì dùng footprint() hiện tại."""
        if cells is None:
            cells = self.footprint()
        for (x, y) in cells:
            self.scanned[y, x] = True

    def _detect_victims(
        self, cells: list[tuple[int, int]] | None = None
    ) -> list:
        """Phát hiện nạn nhân trong tập ô. Trả về danh sách nạn nhân mới."""
        if cells is None:
            cells = self.footprint()
        new = []
        position = self.state.pos
        visit = self.scan_visits.get(position, 0)
        if self.search_sensor:
            self.scan_visits[position] = visit + 1
        for v in self.env.victims_in(cells):
            if self.search_sensor:
                key = json.dumps([self.sensor_seed, v.id, list(position), visit]).encode("utf-8")
                draw = int.from_bytes(hashlib.sha256(key).digest()[:8], "big") / 2**64
            else:
                draw = self.rng.random()
            if draw < self.detect_prob if self.search_sensor else draw <= self.detect_prob:
                v.found = True
                self.found_ids.add(v.id)
                new.append(v)
        if self.search_sensor:
            self.last_scan = {"scan_index": self.scan_index, "time_s": self.state.time_s,
                              "position": list(position), "position_visit": visit,
                              "footprint": [list(c) for c in cells], "detection_probability": self.detect_prob,
                              "detections": [{"id": v.id, "x": v.x, "y": v.y} for v in new]}
            self.scan_index += 1
        return new
    