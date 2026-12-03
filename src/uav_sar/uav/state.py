"""Trạng thái UAV — đầu vào cho AI Risk Model.

Mọi field đều là nguồn đặc trưng (feature) cho risk/features.py.
"""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class UAVState:
    # --- Vị trí & quỹ đạo ---
    x: int
    y: int
    battery_wh: float
    battery_capacity_wh: float

    # --- Metric bay ---
    time_s: float = 0.0
    distance_m: float = 0.0
    energy_used_wh: float = 0.0

    # --- Internal Risk sources (kích hoạt ở scenarios S04-S06) ---
    motor_ok: bool = True           # False → lỗi động cơ (Critical)
    gps_quality: float = 1.0        # 0..1; 0 = mất GPS hoàn toàn
    battery_drain_factor: float = 1.0  # > 1 → tụt pin nhanh hơn bình thường
    altitude_m: float = 50.0        # m AGL — ảnh hưởng gió và GPS

    # --- Lịch sử bay ---
    path: list = field(default_factory=list)

    # ------------------------------------------------------------------
    # Properties tiện ích
    # ------------------------------------------------------------------
    @property
    def pos(self) -> tuple[int, int]:
        """Vị trí hiện tại (x, y)."""
        return (self.x, self.y)

    @property
    def battery_ratio(self) -> float:
        """Tỉ lệ pin còn lại [0..1]."""
        return self.battery_wh / self.battery_capacity_wh

    @property
    def battery_used_ratio(self) -> float:
        """Tỉ lệ pin đã dùng [0..1]."""
        return self.energy_used_wh / self.battery_capacity_wh
