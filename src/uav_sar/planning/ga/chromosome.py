"""Mã hóa chromosome cho Genetic Algorithm.

Chromosome = danh sách waypoint trung gian theo thứ tự thăm.
Full path = [start] + A*-repair(waypoints) + [end].

Quy ước:
  - Waypoint là tọa độ (x, y) trên ô trống.
  - Chromosome KHÔNG chứa start và end (chúng cố định).
  - Full-path sau repair luôn là đường hợp lệ (không xuyên vật cản).

API:
  ch = Chromosome(waypoints, grid_map, start, end)
  full = ch.decode()          # → list[(x,y)] đường bay hoàn chỉnh
  ch_new = Chromosome.random(grid_map, start, end, n_waypoints, rng)
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from typing import TYPE_CHECKING

import numpy as np

from ..astar import astar

if TYPE_CHECKING:
    from ...environment.grid_map import GridMap


@dataclass
class Chromosome:
    """Cá thể trong quần thể GA — chuỗi waypoint cần thăm.

    Attributes:
        waypoints : danh sách (x, y) waypoint trung gian.
        grid_map  : tham chiếu GridMap để repair/decode.
        start     : ô xuất phát (cố định).
        end       : ô kết thúc (cố định — thường là base_station).
        _full_path: cache kết quả decode (invalidate khi waypoints thay đổi).
        _valid    : True nếu repair thành công → đường bay hợp lệ.
    """

    waypoints: list[tuple[int, int]]
    grid_map: object                    # GridMap (không dùng type hint do circular)
    start: tuple[int, int]
    end: tuple[int, int]
    _full_path: list[tuple[int, int]] | None = field(default=None, repr=False)
    _valid: bool | None = field(default=None, repr=False)
    segment_cache: dict | None = field(default=None, repr=False, compare=False)

    # ------------------------------------------------------------------
    # Decode: waypoints → full path (repair bằng A*)
    # ------------------------------------------------------------------
    def decode(self, risk_map: np.ndarray | None = None,
               risk_weight: float = 0.0, diagonal: bool = True,
               corner_cutting: bool = False) -> list[tuple[int, int]]:
        """Biến waypoint thành đường bay hoàn chỉnh bằng A* nối đoạn.

        start → wp[0] → wp[1] → … → wp[n-1] → end

        Mỗi đoạn nối bằng A*. Nếu bất kỳ đoạn nào không có đường
        → chromosome invalid → trả về [].

        Returns:
            Full path (bao gồm start và end), hoặc [] nếu invalid.
        """
        
        context = self.routing_context(risk_map, risk_weight, diagonal, corner_cutting)
        sequence = [self.start] + list(self.waypoints) + [self.end]
        full = [sequence[0]]
        for a, b in zip(sequence, sequence[1:]):
            segment = self.segment(a, b, risk_map, risk_weight, diagonal,
                                   corner_cutting, context)
            if not segment:
                self._full_path, self._valid = [], False
                return []
            full.extend(segment[1:])

        self._full_path = full
        self._valid = True
        return full

    def routing_context(self, risk_map: np.ndarray | None, risk_weight: float,
                        diagonal: bool, corner_cutting: bool) -> tuple:
        """Fingerprint current routing inputs, including in-place map/risk changes."""
        grid_key = hashlib.sha256(self.grid_map.grid.tobytes()).digest()
        risk_key = hashlib.sha256(risk_map.tobytes()).digest() if risk_map is not None else None
        return grid_key, risk_key, risk_weight if risk_map is not None else 0.0, diagonal, corner_cutting

    def segment(self, start: tuple[int, int], end: tuple[int, int],
                risk_map: np.ndarray | None = None, risk_weight: float = 0.0,
                diagonal: bool = True, corner_cutting: bool = False,
                context: tuple | None = None) -> list[tuple[int, int]]:
        """Connect two points using a snapshot-keyed cache local to a GA plan."""
        if context is None:
            context = self.routing_context(risk_map, risk_weight, diagonal, corner_cutting)
        key = context + (start, end)
        if self.segment_cache is not None and key in self.segment_cache:
            return self.segment_cache[key]
        path = astar(self.grid_map, start, end, risk_map=risk_map,
                     risk_weight=risk_weight, diagonal=diagonal, corner_cutting=corner_cutting)
        if self.segment_cache is not None:
            self.segment_cache[key] = path
        return path

    @property
    def valid(self) -> bool:
        """Kiểm tra khả thi hình học trên bản đồ hiện tại."""
        return bool(self.decode())

    def invalidate_cache(self) -> None:
        """Xóa cache khi waypoints thay đổi (sau crossover/mutation)."""
        self._full_path = None
        self._valid = None

    # ------------------------------------------------------------------
    # Factory: tạo chromosome ngẫu nhiên
    # ------------------------------------------------------------------
    @classmethod
    def random(
        cls,
        grid_map,
        start: tuple[int, int],
        end: tuple[int, int],
        n_waypoints: int,
        rng: np.random.Generator,
        candidate_cells: list[tuple[int, int]] | None = None,
        segment_cache: dict | None = None,
    ) -> "Chromosome":
        """Sinh 1 chromosome ngẫu nhiên.

        Args:
            grid_map       : GridMap instance.
            start, end     : ô bắt đầu / kết thúc (cố định).
            n_waypoints    : số waypoint trung gian.
            rng            : numpy Generator.
            candidate_cells: tập ô ứng viên. None → tất cả ô trống.
        """
        if candidate_cells is None:
            candidate_cells = [c for c in grid_map.free_cells()
                               if c != start and c != end]

        n = min(n_waypoints, len(candidate_cells))
        idxs = rng.choice(len(candidate_cells), size=n, replace=False)
        waypoints = [candidate_cells[i] for i in idxs]

        return cls(waypoints=waypoints, grid_map=grid_map,
                   start=start, end=end, segment_cache=segment_cache)

    # ------------------------------------------------------------------
    # Tiện ích
    # ------------------------------------------------------------------
    def copy(self) -> "Chromosome":
        """Deep copy (waypoints list mới, xóa cache)."""
        return Chromosome(
            waypoints=list(self.waypoints),
            grid_map=self.grid_map,
            start=self.start,
            end=self.end,
            segment_cache=self.segment_cache,
        )

    def __len__(self) -> int:
        return len(self.waypoints)

    def __repr__(self) -> str:
        v = "valid" if self.valid else "INVALID"
        return f"Chromosome({len(self.waypoints)} wps, {v})"
