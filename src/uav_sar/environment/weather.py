"""Mô hình thời tiết theo thời gian: gió (tốc độ + hướng), nhiệt độ.

Hỗ trợ các profile:
  - 'constant'  : gió/nhiệt độ không đổi.
  - 'ramp'      : tăng tuyến tính (kịch bản S02 gió tăng dần).
  - 'sine'      : dao động sin (mô phỏng thời tiết thực tế hơn).

Tất cả tham số đọc từ configs/scenarios/*.yaml.
"""
from __future__ import annotations
import math
from copy import deepcopy


class Weather:
    """Trạng thái thời tiết tại thời điểm t."""

    def __init__(self, cfg: dict | None = None) -> None:
        c = deepcopy(cfg or {})
        self.config = c
        self.wind_speed: float = float(c.get("wind_speed", 0.0))      # m/s
        self.wind_dir: float = float(c.get("wind_dir_deg", 0.0))       # độ
        self.temperature: float = float(c.get("temperature", 30.0))    # °C

        # Profile
        self._profile: str = c.get("wind_speed_profile", "constant")
        self._wind_base: float = self.wind_speed
        self._wind_max: float = float(c.get("wind_max", 20.0))
        self._ramp_duration: float = float(c.get("wind_ramp_duration_s", 300.0))
        self._sine_period: float = float(c.get("wind_sine_period_s", 120.0))
        if self._profile not in {"constant", "ramp", "sine"}:
            raise ValueError("Unsupported wind profile")
        if (not all(math.isfinite(v) for v in (self.wind_speed,self.wind_dir,self.temperature))
                or self.wind_speed < 0):
            raise ValueError("Weather values must be finite, with nonnegative wind")
        if self._profile != "constant":
            if not math.isfinite(self._wind_max) or self._wind_max < self._wind_base:
                raise ValueError("wind_max must be finite and >= wind_speed")
            duration = self._ramp_duration if self._profile == "ramp" else self._sine_period
            if not math.isfinite(duration) or duration <= 0:
                raise ValueError("Wind period/duration must be finite and positive")


    # ------------------------------------------------------------------
    def step(self, t: float) -> "Weather":
        """Cập nhật trạng thái thời tiết tại thời điểm t (giây). Trả về self."""
        if not math.isfinite(t) or t < 0:
            raise ValueError("Weather time must be finite and nonnegative")
        if self._profile == "constant":
            pass  # không thay đổi

        elif self._profile == "ramp":
            # Tăng tuyến tính từ wind_base → wind_max trong ramp_duration giây
            ratio = min(1.0, t / self._ramp_duration)
            self.wind_speed = self._wind_base + ratio * (self._wind_max - self._wind_base)

        elif self._profile == "sine":
            # Dao động sin quanh giá trị trung bình
            mid = (self._wind_base + self._wind_max) / 2.0
            amp = (self._wind_max - self._wind_base) / 2.0
            self.wind_speed = max(0.0, mid + amp * math.sin(2 * math.pi * t / self._sine_period))

        return self

    # ------------------------------------------------------------------
    def as_dict(self) -> dict:
        return {
            "wind_speed": self.wind_speed,
            "wind_dir": self.wind_dir,
            "temperature": self.temperature,
        }
