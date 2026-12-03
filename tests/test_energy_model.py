"""Energy accounting and admissible energy-search regressions."""
import math

import numpy as np
import pytest

from uav_sar.environment.grid_map import GridMap
from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.planning.astar import astar, dijkstra_from, path_cost
from uav_sar.uav.energy_model import EnergyModel
from uav_sar.uav.uav_model import UAV
from uav_sar.utils.config import load_config


def test_return_bound_contains_scan_and_bounds_actual_route():
    energy = EnergyModel(load_config("default.yaml", "uav_params.yaml"))
    path = [(0, 0), (1, 0), (2, 1), (2, 2)]
    _, _, actual = energy.path_cost(path, wind_speed=2, wind_dir_deg=180)
    _, _, bound = energy.path_cost(path, wind_speed=2, worst_case=True)
    assert bound >= actual
    assert energy.return_cost_wh(3, 2) >= bound
    assert energy.return_cost_wh(0, 2) == 0
    flight_only = energy.move_cost(1, 1, 2, 45)[2] * 3
    assert energy.return_cost_wh(3, 2) == pytest.approx(
        flight_only + 3 * energy.scan_cost()[1]
    )


def test_exact_action_budget_is_accepted_without_negative_battery():
    cfg = load_config("default.yaml", "uav_params.yaml")
    env = SAREnvironment.from_config(cfg, seed=42)
    uav = UAV(env, cfg, seed=42)
    nx, ny = env.map.neighbors(*uav.state.pos)[0]
    _, _, flight = uav.energy.move_cost(nx-uav.state.x, ny-uav.state.y)
    uav.state.battery_wh = flight + uav.energy.scan_cost()[1]
    assert uav.move_to(nx, ny)
    assert uav.state.battery_wh == 0
    assert env.t == uav.state.time_s


@pytest.mark.parametrize("wind", [0.0, 2.0, 8.0])
@pytest.mark.parametrize("direction", [0.0, 90.0, 180.0])
def test_energy_astar_matches_dijkstra_with_obstacles_risk_and_wind(wind, direction):
    energy = EnergyModel(load_config("default.yaml", "uav_params.yaml"))
    rng = np.random.default_rng(6)
    grid = np.zeros((7, 9), dtype=np.int8)
    grid[1:6, 4] = 1
    gm = GridMap(grid, (0, 3))
    risk = rng.uniform(0, 1, size=grid.shape)
    kwargs = dict(energy_model=energy, wind_speed=wind, wind_dir_deg=direction,
                  risk_map=risk, risk_weight=0.7)
    route = astar(gm, (0, 3), (8, 3), **kwargs)
    distances, _ = dijkstra_from(gm, (0, 3), **kwargs)
    cost = path_cost(route, **kwargs)
    assert route
    assert cost["total"] == pytest.approx(distances[(8, 3)])
    actual = energy.path_cost(route, wind, direction)
    assert cost["energy_wh"] == pytest.approx(actual[2])
    assert actual[0] == pytest.approx(
        math.fsum(math.hypot(nx-x, ny-y) * energy.cell
                  for (x,y),(nx,ny) in zip(route, route[1:]))
    )


def test_energy_parameters_and_path_are_validated():
    cfg = load_config("default.yaml", "uav_params.yaml")
    cfg["uav"]["speed"] = 0
    with pytest.raises(ValueError):
        EnergyModel(cfg)
    cfg["uav"]["speed"] = 5
    with pytest.raises(ValueError):
        EnergyModel(cfg).path_cost([(0, 0), (2, 0)])
