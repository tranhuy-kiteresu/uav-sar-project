"""Vòng lặp Genetic Algorithm cho lập quỹ đạo bay UAV — phiên bản v2.

Đây là M3 (GA thuần) — M4 dùng lại nhưng gọi từ replanner khi re-plan.

Flow:
  1. Khởi tạo quần thể ngẫu nhiên (Chromosome.random + repair).
  2. Evaluate fitness (FitnessEvaluator với wind-aware energy).
  3. Elitism: giữ top-k sau elitist_repair.
  4. Selection → Crossover (OX hoặc PMX) → Mutation (adaptive rate) → Repair.
  5. Lặp đến hết generations hoặc early stop.
  6. Trả về cá thể tốt nhất (full path đã decode).

Tham số đọc từ configs/ga_params.yaml + configs/fitness_weights.yaml.

Changelog (v2):
  [NEW] Adaptive mutation rate — tăng exploration khi stuck (Srinivas & Patnaik, 1994).
  [NEW] PMX crossover option — thêm lựa chọn crossover (CLAUDE.md §2.2).
  [NEW] Diversity tracking — entropy waypoint để phát hiện premature convergence.
  [NEW] elitist_repair() cho top-k trước khi giữ lại.
  [IMPROVE] Wind-aware fitness — truyền wind từ env.weather vào evaluate().
  [IMPROVE] Logging chi tiết hơn: diversity, wind, thống kê fitness.

Cơ sở lý thuyết:
  - Holland, J.H. (1975). "Adaptation in Natural and Artificial Systems." MIT Press.
  - Srinivas, M. & Patnaik, L.M. (1994). "Adaptive Probabilities of Crossover
    and Mutation in Genetic Algorithms." IEEE Trans. Systems, Man, Cybernetics.
  - Goldberg, D.E. & Deb, K. (1991). "A Comparative Analysis of Selection
    Schemes Used in Genetic Algorithms." FOGA.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from .chromosome import Chromosome
from .operators import (
    tournament_selection,
    order_crossover,
    pmx_crossover,
    mutate,
    repair_or_replace,
    elitist_repair,
    swap_mutation, insert_mutation, reverse_mutation,
)
from .fitness import FitnessEvaluator
from ..coverage import row_endpoints
from ...utils.seed import make_rng
from ...utils.logger import get_logger

if TYPE_CHECKING:
    from ...environment.sar_env import SAREnvironment

_log = get_logger("ga_planner")


@dataclass
class GAResult:
    """Kết quả chạy GA."""
    best_path: list[tuple[int, int]]
    best_fitness: float
    best_chromosome: Chromosome
    generations_run: int
    fitness_history: list[float]   # best fitness mỗi thế hệ
    avg_history: list[float]       # avg fitness mỗi thế hệ
    diversity_history: list[float] # đa dạng quần thể mỗi thế hệ
    elapsed_s: float               # thời gian chạy (giây)
    fitness_components: dict = field(default_factory=dict)
    routing_cache_entries: int = 0


class GAPlanner:
    """Genetic Algorithm planner cho quỹ đạo UAV SAR (M3).

    M3 = GA thuần (không có Risk AI re-planning).
    M4 = GAPlanner + replanner (gọi lại plan() từ vị trí hiện tại).
    """

    # Loại crossover hỗ trợ
    _CROSSOVER_OX  = "ox"
    _CROSSOVER_PMX = "pmx"

    def __init__(
        self,
        cfg: dict,
        env: "SAREnvironment",
        seed: int | None = None,
        crossover_type: str = "ox",
        mission_state: dict | None = None,
        scanned: np.ndarray | None = None,
    ) -> None:
        """
        Args:
            cfg           : cấu hình gộp (default + uav_params + ga_params + fitness_weights).
            env           : SAREnvironment instance.
            seed          : random seed (None → từ cfg["seed"]).
            crossover_type: "ox" (Order Crossover) hoặc "pmx" (PMX). Mặc định "ox".
        """
        self.cfg = cfg
        self.env = env
        self.rng = make_rng(cfg["seed"] if seed is None else seed)
        self.crossover_type = crossover_type.lower()

        ga = cfg["ga"]
        self.pop_size: int        = ga["population_size"]
        self.max_gen: int         = ga["generations"]
        self.pc: float            = ga["crossover_prob"]
        self.pm: float            = ga["mutation_prob"]
        self.elitism: int         = ga["elitism_count"]
        self.k_tournament: int    = ga["tournament_size"]

        ch_cfg = cfg["chromosome"]
        self.n_waypoints: int     = ch_cfg["n_waypoints"]
        self.waypoint_strategy = ch_cfg.get("waypoint_strategy", "random")
        if self.waypoint_strategy not in {"random", "row_endpoints"}:
            raise ValueError("Unknown waypoint_strategy")
        self.permutation_weights = np.asarray(
            ch_cfg.get("permutation_mutation_weights", [0.35,0.30,0.35]), dtype=float
        )
        if (self.permutation_weights.shape != (3,) or not np.isfinite(self.permutation_weights).all()
                or (self.permutation_weights < 0).any()
                or not np.isclose(self.permutation_weights.sum(),1)):
            raise ValueError("Permutation mutation weights must sum to one")
        if (self.pop_size < 2 or self.max_gen < 1 or not 0 <= self.pc <= 1
                or not 0 <= self.pm <= 1 or not 0 <= self.elitism < self.pop_size
                or not 1 <= self.k_tournament <= self.pop_size):
            raise ValueError("Invalid GA population/generation/operator parameters")
        self.repair_attempts: int = ch_cfg["repair_attempts"]

        es = cfg.get("early_stop", {})
        self.no_improve_limit: int  = es.get("no_improve_generations", 30)
        self.target_fitness: float  = es.get("target_fitness", 0.0)

        # Adaptive mutation parameters (Srinivas & Patnaik, 1994)
        self._mutation_boost: float = 1.0  # tăng khi stuck
        self._max_boost: float      = 3.0  # giới hạn trên

        self.evaluator = FitnessEvaluator(cfg, env,mission_state=mission_state,scanned=scanned)

    # ------------------------------------------------------------------
    def plan(
        self,
        start: tuple[int, int] | None = None,
        end: tuple[int, int] | None = None,
        candidate_cells: list[tuple[int, int]] | None = None,
        risk_map: np.ndarray | None = None,
        verbose: bool = False,
    ) -> GAResult:
        """Chạy GA và trả về quỹ đạo tốt nhất.

        Tự động đọc wind từ env.weather (nếu có) để tính wind-aware fitness.

        Args:
            start          : ô xuất phát. None → base_station.
            end            : ô kết thúc. None → base_station.
            candidate_cells: tập ô ứng viên cho waypoint. None → all free.
            risk_map       : risk map hiện tại (None = không có risk).
            verbose        : in log mỗi 10 thế hệ.

        Returns:
            GAResult — best_path, best_fitness, histories đầy đủ.
        """
        t0 = time.perf_counter()
        gm = self.env.map

        start = start or tuple(self.evaluator.initial_state.get("pos",gm.base_station))
        end   = end   or gm.base_station
        if candidate_cells is None:
            candidate_cells = [c for c in gm.free_cells()
                               if c != start and c != end and self.evaluator._search_area.target_mask[c[1], c[0]]]

        if self.evaluator.initial_scanned is not None:
            candidate_cells=[c for c in candidate_cells if not self.evaluator.initial_scanned[c[1],c[0]]]
        if self.waypoint_strategy == "row_endpoints":
            allowed = set(candidate_cells)
            candidate_cells = [cell for cell in row_endpoints(gm, self.evaluator._search_area.target_mask)
                               if cell in allowed and cell not in {start,end}]
        self._segment_cache = {}

        # Lấy wind từ môi trường (nếu có)
        wind_speed, wind_dir = self._current_wind()

        # Reset adaptive mutation
        self._mutation_boost = 1.0

        # ── 1. Khởi tạo quần thể ─────────────────────────────────────
        population = self._init_population(gm, start, end,
                                           candidate_cells, risk_map)

        # ── 2. Evaluate ban đầu ───────────────────────────────────────
        fitness_vals = self.evaluator.evaluate_population(
            population, risk_map, wind_speed, wind_dir
        )

        best_fitness = min(fitness_vals)
        best_idx     = fitness_vals.index(best_fitness)
        best_ch      = population[best_idx].copy()

        history_best: list[float] = [best_fitness]
        history_avg:  list[float] = [float(np.mean(fitness_vals))]
        history_div:  list[float] = [self._diversity(population)]

        no_improve = 0

        # ── 3. Vòng lặp GA ───────────────────────────────────────────
        gen = 0
        for gen in range(1, self.max_gen + 1):
            # Cập nhật wind mỗi thế hệ (môi trường động)
            wind_speed, wind_dir = self._current_wind()

            new_pop = self._evolve(
                population, fitness_vals, candidate_cells, risk_map,
                wind_speed, wind_dir,
            )

            population = new_pop
            fitness_vals = self.evaluator.evaluate_population(
                population, risk_map, wind_speed, wind_dir
            )

            gen_best = min(fitness_vals)
            if gen_best < best_fitness - 1e-9:
                best_fitness = gen_best
                best_idx     = fitness_vals.index(gen_best)
                best_ch      = population[best_idx].copy()
                no_improve   = 0
                self._mutation_boost = max(1.0, self._mutation_boost * 0.9)
            else:
                no_improve += 1
                # Adaptive mutation: tăng boost khi stuck
                self._mutation_boost = min(
                    self._max_boost,
                    self._mutation_boost * (1.0 + 0.05 * no_improve / self.no_improve_limit)
                )

            div = self._diversity(population)
            history_best.append(best_fitness)
            history_avg.append(float(np.mean(fitness_vals)))
            history_div.append(div)

            if verbose and gen % 10 == 0:
                _log.info(
                    f"Gen {gen:3d} | best={best_fitness:.4f} "
                    f"avg={float(np.mean(fitness_vals)):.4f} "
                    f"div={div:.3f} "
                    f"no_imp={no_improve} "
                    f"mut_boost={self._mutation_boost:.2f} "
                    f"wind={wind_speed:.1f}m/s"
                )

            # Early stop — không cải thiện
            if no_improve >= self.no_improve_limit:
                if verbose:
                    _log.info(f"Early stop: no improvement for {no_improve} gens")
                break
            # Early stop — đạt target
            if best_fitness <= self.target_fitness:
                if verbose:
                    _log.info(f"Target fitness {self.target_fitness} reached at gen {gen}")
                break

        elapsed = time.perf_counter() - t0
        details = self.evaluator.evaluate_components(best_ch,risk_map,wind_speed,wind_dir)
        best_path = details["path"]
        best_fitness = details["fitness"]

        if verbose:
            _log.info(
                f"GA done: {gen} gens, best={best_fitness:.4f}, "
                f"path_len={len(best_path)}, elapsed={elapsed:.2f}s"
            )

        return GAResult(
            best_path=best_path,
            best_fitness=best_fitness,
            best_chromosome=best_ch,
            generations_run=gen,
            fitness_history=history_best,
            avg_history=history_avg,
            diversity_history=history_div,
            elapsed_s=elapsed,
            fitness_components={key:value for key,value in details.items() if key != "path"},
            routing_cache_entries=len(self._segment_cache),
        )

    # ------------------------------------------------------------------
    # Nội bộ
    # ------------------------------------------------------------------
    def _init_population(
        self, gm, start, end, candidate_cells, risk_map
    ) -> list[Chromosome]:
        """Sinh quần thể ban đầu, đảm bảo tất cả valid."""
        pop = []
        for index in range(self.pop_size):
            if self.waypoint_strategy == "row_endpoints":
                points = list(candidate_cells)
                if index:
                    self.rng.shuffle(points)
                ch = Chromosome(points,gm,start,end,segment_cache=self._segment_cache)
            else:
                ch = Chromosome.random(gm,start,end,self.n_waypoints,self.rng,
                                       candidate_cells,segment_cache=self._segment_cache)
            ch = repair_or_replace(ch,self.rng,self.repair_attempts,candidate_cells)
            pop.append(ch)
        return pop

    def _mutate(self, ch: Chromosome, candidate_cells: list) -> Chromosome:
        if self.waypoint_strategy == "row_endpoints":
            operators = (swap_mutation,insert_mutation,reverse_mutation)
            operator = operators[int(self.rng.choice(3,p=self.permutation_weights))]
            return operator(ch,self.rng)
        return mutate(ch,self.rng,candidate_cells,mutation_boost=self._mutation_boost)

    def _evolve(
        self,
        population: list[Chromosome],
        fitness_vals: list[float],
        candidate_cells: list[tuple[int, int]],
        risk_map: np.ndarray | None,
        wind_speed: float = 0.0,
        wind_dir_deg: float = 0.0,
    ) -> list[Chromosome]:
        """Tạo thế hệ mới từ thế hệ hiện tại."""
        new_pop: list[Chromosome] = []

        # Elitism: giữ top-k (sau elitist_repair để đảm bảo valid)
        ranked = sorted(range(len(population)), key=lambda i: fitness_vals[i])
        for i in ranked[:self.elitism]:
            elite = elitist_repair(population[i].copy(), self.rng, candidate_cells)
            new_pop.append(elite)

        # Sinh phần còn lại
        while len(new_pop) < self.pop_size:
            # Selection
            p1 = tournament_selection(population, fitness_vals,
                                      self.k_tournament, self.rng)
            p2 = tournament_selection(population, fitness_vals,
                                      self.k_tournament, self.rng)

            # Crossover (OX hoặc PMX theo config)
            if self.rng.random() < self.pc:
                if self.crossover_type == self._CROSSOVER_PMX:
                    c1, c2 = pmx_crossover(p1, p2, self.rng)
                else:
                    c1, c2 = order_crossover(p1, p2, self.rng)
            else:
                c1, c2 = p1.copy(), p2.copy()

            if self.waypoint_strategy == "row_endpoints":
                allowed = set(candidate_cells)
                for child in (c1,c2):
                    seen = set()
                    repaired = []
                    for point in child.waypoints:
                        if point in allowed and point not in seen:
                            repaired.append(point)
                            seen.add(point)
                    repaired.extend(point for point in candidate_cells if point not in seen)
                    child.waypoints = repaired
                    child.segment_cache = self._segment_cache
                    child.invalidate_cache()
            mutation_probability = (min(1.0,self.pm*self._mutation_boost)
                                    if self.waypoint_strategy == "row_endpoints" else self.pm)
            if self.rng.random() < mutation_probability:
                c1 = self._mutate(c1,candidate_cells)
            if self.rng.random() < mutation_probability:
                c2 = self._mutate(c2,candidate_cells)

            # Repair
            c1 = repair_or_replace(c1, self.rng, self.repair_attempts,
                                   candidate_cells)
            c2 = repair_or_replace(c2, self.rng, self.repair_attempts,
                                   candidate_cells)

            new_pop.append(c1)
            if len(new_pop) < self.pop_size:
                new_pop.append(c2)

        return new_pop[:self.pop_size]

    def _diversity(self, population: list[Chromosome]) -> float:
        """Đo độ đa dạng quần thể = tỷ lệ waypoint unique trên tổng.

        Nếu diversity < 0.2 → quần thể hội tụ sớm (premature convergence).
        Có thể kích hoạt restart / tăng mutation.

        Returns:
            float [0..1] — 1.0 = tất cả chromosome hoàn toàn khác nhau.
        """
        if not population:
            return 0.0
        all_wps: set = set()
        total = 0
        for ch in population:
            for wp in ch.waypoints:
                all_wps.add(wp)
                total += 1
        if total == 0:
            return 0.0
        return min(1.0, len(all_wps) / total)

    def _current_wind(self) -> tuple[float, float]:
        """Đọc trạng thái gió từ Weather."""
        weather = self.env.weather
        return float(weather.wind_speed), float(weather.wind_dir)
