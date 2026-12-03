"""Sự kiện động trong môi trường SAR: vùng nguy hiểm mới, bão cục bộ, v.v.

Mỗi event là một dict với schema:
  {
    "type"  : "danger_zone" | "obstacle" | "no_fly",
    "start" : <giây>,          # thời điểm xuất hiện
    "end"   : <giây> | None,   # None = tồn tại đến hết nhiệm vụ
    "center": [x, y],          # tọa độ tâm (ô lưới)
    "radius": <ô>,             # bán kính ảnh hưởng
    "risk"  : 0..1,            # mức rủi ro thêm vào risk_map
  }

SAREnvironment.step() gọi DynamicEvents.update() để cập nhật risk_map.
"""
from __future__ import annotations
import numpy as np
import math
from copy import deepcopy


class DynamicEvents:
    """Quản lý danh sách sự kiện động và cập nhật risk_map."""

    def __init__(self, events: list[dict] | None = None) -> None:
        self._events: list[dict] = deepcopy(events or [])
        for event in self._events:
            start,end = event.get("start",0),event.get("end")
            if (not math.isfinite(start) or start < 0
                    or (end is not None and (not math.isfinite(end) or end < start))):
                raise ValueError("Invalid event interval")
            radius,risk = event.get("radius",3),event.get("risk",0.8)
            if (not isinstance(radius,int) or isinstance(radius,bool) or radius < 0
                    or not math.isfinite(risk) or not 0 <= risk <= 1):
                raise ValueError("Invalid event radius/risk")
            if "center" in event and (len(event["center"]) != 2 or any(
                    not isinstance(v,int) or isinstance(v,bool) for v in event["center"])):
                raise ValueError("Event center must have two integer coordinates")
        self._activated: set[int] = set()   # chỉ số event đã kích hoạt

    def reset(self) -> None:
        """Allow activation notifications again after resetting mission time."""
        self._activated.clear()

    # ------------------------------------------------------------------
    def active_at(self, t: float) -> list[dict]:
        """Trả về danh sách event đang hoạt động tại thời điểm t."""
        result = []
        for e in self._events:
            start = e.get("start", 0.0)
            end = e.get("end")
            if start <= t and (end is None or t < end):
                result.append(e)
        return result

    def newly_activated(self, t: float) -> list[dict]:
        """Trả về event vừa xuất hiện tại bước thời gian này (chưa báo trước)."""
        new = []
        for i, e in enumerate(self._events):
            if i not in self._activated and e.get("start", 0) <= t:
                self._activated.add(i)
                new.append(e)
        return new

    # ------------------------------------------------------------------
    def update_risk_map(
        self,
        risk_map: np.ndarray,
        grid_map,
        t: float,
    ) -> np.ndarray:
        """Cập nhật risk_map dựa trên các event đang hoạt động.

        - Chỉ cộng risk vào ô trống (không ghi đè vật cản).
        - Clamp giá trị ở [0, 1].

        Args:
            risk_map : ndarray shape (H, W) float, thay đổi in-place.
            grid_map : GridMap để kiểm tra in_bounds và is_free.
            t        : thời gian hiện tại (giây).

        Returns:
            risk_map đã cập nhật.
        """
        # Reset về 0 trước khi tính lại (tránh tích lũy qua các bước)
        risk_map[:] = 0.0

        for e in self.active_at(t):
            cx, cy = e["center"]
            r = int(e.get("radius", 3))
            risk_val = float(e.get("risk", 0.8))

            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    # Giảm dần risk theo khoảng cách (Gaussian-like falloff)
                    dist = (dx ** 2 + dy ** 2) ** 0.5
                    if dist > r:
                        continue
                    falloff = 1.0 - dist / (r + 1)
                    x, y = cx + dx, cy + dy
                    if grid_map.in_bounds(x, y) and grid_map.is_free(x, y):
                        risk_map[y, x] = min(1.0, risk_map[y, x] + risk_val * falloff)

        return risk_map

    # ------------------------------------------------------------------
    def on_path(self, path: list[tuple[int, int]], t: float) -> bool:
        """Kiểm tra xem có event nào đang hoạt động nằm trên path không.

        Dùng bởi trigger.py để quyết định re-plan.
        """
        active = self.active_at(t)
        if not active:
            return False
        path_set = set(path)
        for e in active:
            cx, cy = e["center"]
            r = int(e.get("radius", 3))
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    if dx*dx + dy*dy <= r*r and (cx + dx, cy + dy) in path_set:
                        return True
        return False
