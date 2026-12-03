"""Mô hình năng lượng UAV.

Công thức cơ bản: E = P · t  (Wh)
Hỗ trợ wind effect đơn giản: headwind làm tăng công suất tương ứng.
Tham số đọc hoàn toàn từ configs/uav_params.yaml — không hard-code.
"""
from __future__ import annotations
import math


class EnergyModel:
    """Tính chi phí di chuyển và quét cho 1 UAV multirotor."""

    def __init__(self, cfg: dict) -> None:
        self.drain_factor = 1.0
        b, u = cfg["battery"], cfg["uav"]
        self.cruise_w: float = b["cruise_power_w"]   # W khi bay bằng
        self.hover_w: float = b["hover_power_w"]      # W khi lơ lửng/quét
        self.speed: float = u["speed"]                # m/s (không khí tĩnh)
        self.cell: float = u["cell_size"]             # m/ô lưới
        self.dwell_s: float = u.get("scan_dwell_s", 1.0)  # thời gian quét/ô (s)
        self.min_speed = float(b.get("min_ground_speed_m_s", 0.5))
        self.wind_coefficient = float(b.get("wind_power_coefficient", 0.1))
        positive = (self.speed, self.cell, self.cruise_w, self.min_speed)
        nonnegative = (self.hover_w, self.dwell_s, self.wind_coefficient)
        if (any(not math.isfinite(v) or v <= 0 for v in positive)
                or any(not math.isfinite(v) or v < 0 for v in nonnegative)):
            raise ValueError("Invalid energy model parameters")


    # ------------------------------------------------------------------
    # Chi phí di chuyển
    # ------------------------------------------------------------------
    def move_cost(
        self,
        dx: int | float,
        dy: int | float,
        wind_speed: float = 0.0,
        wind_dir_deg: float = 0.0,
    ) -> tuple[float, float, float]:
        """Tính (quãng đường m, thời gian s, năng lượng Wh) cho 1 bước di chuyển.

        Args:
            dx, dy      : chênh lệch tọa độ ô lưới (±1 hoặc 0).
            wind_speed  : tốc độ gió m/s (0 = không gió).
            wind_dir_deg: góc FROM trong lưới: 0° = +x, 90° = +y (y tăng xuống).

        Returns:
            (dist_m, time_s, energy_wh)
        """
        dist_m = math.hypot(dx, dy) * self.cell

        # --- ảnh hưởng gió ---
        if wind_speed > 0.0 and dist_m > 0.0:
            move_dir_rad = math.atan2(dy, dx)
            wind_dir_rad = math.radians(wind_dir_deg)
            # headwind: dương = bay ngược gió → chậm + tốn điện
            headwind = wind_speed * math.cos(move_dir_rad - wind_dir_rad)
            effective_speed = max(self.min_speed, self.speed - headwind)
            # công suất tỉ lệ với headwind (xấp xỉ tuyến tính cho bảo vệ)
            wind_factor = 1.0 + self.wind_coefficient * max(0.0, headwind)
        else:
            effective_speed = self.speed
            wind_factor = 1.0

        time_s = dist_m / effective_speed
        energy_wh = self.cruise_w * wind_factor * time_s * self.drain_factor / 3600.0
        return dist_m, time_s, energy_wh

    # ------------------------------------------------------------------
    # Chi phí quét
    # ------------------------------------------------------------------
    def scan_cost(self, dwell_s: float | None = None) -> tuple[float, float]:
        """Năng lượng lơ lửng khi quét 1 vị trí.

        Args:
            dwell_s: thời gian dừng quét (s). None → dùng giá trị từ config.

        Returns:
            (time_s, energy_wh)
        """
        dt = dwell_s if dwell_s is not None else self.dwell_s
        return dt, self.hover_w * dt * self.drain_factor / 3600.0

    # ------------------------------------------------------------------
    # Ước tính chi phí về trạm (dùng cho must_return)
    # ------------------------------------------------------------------
    def return_cost_wh(self, dist_cells: int, wind_speed: float = 0.0) -> float:
        """Ước tính năng lượng cần để bay về trạm (worst-case diagonal).

        Args:
            dist_cells: số ô BFS đến trạm.
            wind_speed : tốc độ gió hiện tại (m/s) cho worst-case.

        Returns:
            energy_wh cần thiết (worst-case).
        """
        if (not isinstance(dist_cells, int) or dist_cells < 0
                or not math.isfinite(wind_speed) or wind_speed < 0):
            raise ValueError("Expected nonnegative hop count and wind speed")
        _, fly_s, fly_wh = self.move_cost(1, 1, wind_speed, 45.0)
        _, scan_wh = self.scan_cost()
        return dist_cells * (fly_wh + scan_wh)

    def path_cost(self, path: list[tuple[int, int]], wind_speed: float = 0.0,
                  wind_dir_deg: float = 0.0, worst_case: bool = False
                  ) -> tuple[float, float, float]:
        """Return meters, seconds and Wh including one scan per flown edge.

        worst_case uses a headwind of wind_speed on every edge, an upper bound
        within the declared wind envelope rather than a forecast of actual wind.
        """
        if not math.isfinite(wind_speed) or wind_speed < 0:
            raise ValueError("Wind speed must be finite and nonnegative")
        distances, durations, energies = [], [], []
        scan_s, scan_wh = self.scan_cost()
        for (x, y), (nx, ny) in zip(path, path[1:]):
            dx, dy = nx - x, ny - y
            if max(abs(dx), abs(dy)) != 1:
                raise ValueError("Energy path must contain adjacent distinct cells")
            direction = math.degrees(math.atan2(dy, dx)) if worst_case else wind_dir_deg
            dist, seconds, energy = self.move_cost(dx, dy, wind_speed, direction)
            distances.append(dist)
            durations.append(seconds + scan_s)
            energies.append(energy + scan_wh)
        return math.fsum(distances), math.fsum(durations), math.fsum(energies)
