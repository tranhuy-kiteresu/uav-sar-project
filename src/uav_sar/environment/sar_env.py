"""Môi trường Search & Rescue tổng hợp.

Chứa:
  - GridMap         : bản đồ lưới + vật cản
  - PriorityZones   : vùng ưu tiên P1/P2/P3
  - Victims         : nạn nhân ẩn
  - Weather         : thời tiết theo thời gian
  - DynamicEvents   : sự kiện động (vùng nguy hiểm mới, ...)
  - risk_map        : ndarray(H, W) [0..1] — cập nhật mỗi bước

API công khai:
  SAREnvironment.from_config(cfg, seed, scenario_cfg=None)
  env.step(dt)          — cập nhật toàn bộ môi trường 1 bước thời gian
  env.reset()           — reset về trạng thái ban đầu (giữ map/zones/victims)
  env.victims_in(cells) — nạn nhân chưa tìm thấy trong tập ô
"""
from __future__ import annotations
import numpy as np
import math
from copy import deepcopy

from .grid_map import GridMap
from .priority_zones import PriorityZones
from .victims import generate_victims
from .weather import Weather
from .dynamic_events import DynamicEvents
from ..utils.seed import make_rng


class SAREnvironment:
    """Môi trường SAR động: map + zones + victims + weather + events + risk_map."""

    def __init__(
        self,
        grid_map: GridMap,
        zones: PriorityZones,
        victims: list,
        weather: Weather,
        dynamic_events: DynamicEvents,
        cfg: dict,
    ) -> None:
        self.map = grid_map
        self.zones = zones
        self.victims = victims
        self.weather = weather
        self._initial_weather = deepcopy(weather.config)
        self.dynamic_events = dynamic_events
        self.cfg = cfg

        # risk_map: [0..1] cho từng ô lưới, cập nhật bởi dynamic_events
        self.risk_map: np.ndarray = np.zeros(
            (grid_map.height, grid_map.width), dtype=np.float32
        )
        self._t: float = 0.0  # thời gian mô phỏng tích lũy (giây)

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------
    @classmethod
    def from_config(
        cls,
        cfg: dict,
        seed: int | None = None,
        scenario_cfg: dict | None = None,
    ) -> "SAREnvironment":
        """Tạo môi trường từ cấu hình.

        Args:
            cfg         : cấu hình chung (default.yaml + uav_params.yaml).
            seed        : random seed; None → dùng cfg['seed'].
            scenario_cfg: cấu hình kịch bản (configs/scenarios/*.yaml).
                          None → môi trường tĩnh (S01).
        """
        rng = make_rng(cfg["seed"] if seed is None else seed)
        gm = GridMap.generate(cfg, rng)
        zones = PriorityZones.generate(gm, cfg, rng)
        victims = generate_victims(gm, zones, cfg, rng)

        sc = scenario_cfg or {}
        weather = Weather(sc.get("weather", {}))
        events_raw = sc.get("dynamic_events", [])
        dynamic_events = DynamicEvents(events_raw)

        return cls(gm, zones, victims, weather, dynamic_events, cfg)

    # ------------------------------------------------------------------
    # Vòng lặp mô phỏng
    # ------------------------------------------------------------------
    def step(self, dt: float = 1.0) -> dict:
        """Cập nhật toàn bộ môi trường 1 bước thời gian dt giây.

        Thứ tự:
          1. Cập nhật thời gian tích lũy.
          2. Cập nhật thời tiết.
          3. Cập nhật risk_map từ dynamic_events.

        Returns:
            dict chứa snapshot trạng thái môi trường tại bước này.
        """
        if not math.isfinite(dt) or dt < 0:
            raise ValueError("Environment dt must be finite and nonnegative")
        self._t += dt
        self.weather.step(self._t)
        self.dynamic_events.update_risk_map(self.risk_map, self.map, self._t)

        return {
            "t": self._t,
            "wind_speed": self.weather.wind_speed,
            "wind_dir": self.weather.wind_dir,
            "temperature": self.weather.temperature,
            "new_events": self.dynamic_events.newly_activated(self._t),
        }

    def reset(self) -> None:
        """Reset trạng thái động (không thay đổi map/zones/victims)."""
        self._t = 0.0
        self.risk_map[:] = 0.0
        self.weather = Weather(self._initial_weather)
        self.dynamic_events.reset()
        self.step(0.0)
        for v in self.victims:
            v.found = False

    # ------------------------------------------------------------------
    # Truy vấn nạn nhân
    # ------------------------------------------------------------------
    def victims_in(self, cells: list[tuple[int, int]]) -> list:
        """Nạn nhân chưa tìm thấy nằm trong tập ô `cells`."""
        cs = set(cells)
        return [v for v in self.victims if not v.found and (v.x, v.y) in cs]

    # ------------------------------------------------------------------
    # Tiện ích
    # ------------------------------------------------------------------
    @property
    def t(self) -> float:
        """Thời gian mô phỏng hiện tại (giây)."""
        return self._t

    def risk_at(self, x: int, y: int) -> float:
        """Mức rủi ro tại ô (x, y) từ dynamic_events, [0..1]."""
        return float(self.risk_map[y, x])
