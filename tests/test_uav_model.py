# pyrefly: ignore[missing-import]
from uav_sar.utils.config import load_config
# pyrefly: ignore[missing-import]
from uav_sar.environment.sar_env import SAREnvironment
# pyrefly: ignore[missing-import]
from uav_sar.uav.uav_model import UAV
# pyrefly: ignore[missing-import]
from uav_sar.planning.coverage import SearchArea
from copy import deepcopy
import pytest

CFG = load_config("default.yaml", "uav_params.yaml")


def setup(seed=42):
    env = SAREnvironment.from_config(CFG, seed=seed)
    return env, UAV(env, CFG, seed=seed), SearchArea(env)


def test_uav_starts_at_base_and_scans():
    env, uav, _ = setup()
    assert uav.state.pos == env.map.base_station
    assert uav.scanned.any()


def test_uav_cannot_enter_obstacle_or_jump():
    env, uav, _ = setup()
    ox, oy = [(x, y) for y in range(env.map.height) for x in range(env.map.width)
              if env.map.grid[y, x] == 1][0]
    assert not uav.move_to(ox, oy)
    assert not uav.move_to(uav.state.x + 5, uav.state.y)
    assert uav.state.pos == env.map.base_station


def test_move_updates_state_and_battery():
    env, uav, _ = setup()
    b0 = uav.state.battery_wh
    nx, ny = env.map.neighbors(*uav.state.pos)[0]
    assert uav.move_to(nx, ny)
    assert uav.state.pos == (nx, ny)
    assert uav.state.battery_wh < b0
    assert uav.state.distance_m > 0
    assert len(uav.state.path) == 2


def test_coverage_increases_and_remaining_decreases():
    env, uav, area = setup()
    c0 = area.coverage(uav.scanned)
    r0 = len(area.remaining_cells(uav.scanned))
    for n in env.map.neighbors(*uav.state.pos):
        uav.move_to(*n)
        break
    assert area.coverage(uav.scanned) >= c0
    assert len(area.remaining_cells(uav.scanned)) <= r0


def test_remaining_cells_exclude_obstacles():
    env, uav, area = setup()
    for (x, y) in area.remaining_cells(uav.scanned):
        assert env.map.grid[y, x] == 0


def test_victim_detected_when_in_footprint():
    env, uav, _ = setup()
    v = env.victims[0]
    # Dịch chuyển UAV (bằng cách đặt state) tới cạnh nạn nhân để kiểm tra quét
    uav.state.x, uav.state.y = v.x, v.y
    uav.scan()
    assert v.found and v.id in uav.found_ids
def test_move_rejected_when_only_flight_energy_is_available():
    env, uav, _ = setup()
    nx, ny = env.map.neighbors(*uav.state.pos)[0]

    _, _, fly_wh = uav.energy.move_cost(
        nx - uav.state.x,
        ny - uav.state.y,
    )
    _, scan_wh = uav.energy.scan_cost()

    uav.state.battery_wh = fly_wh + scan_wh / 2
    before = deepcopy(uav.state)
    scanned_before = uav.scanned.copy()
    time_before = env.t

    assert not uav.move_to(nx, ny)
    assert uav.state == before
    assert (uav.scanned == scanned_before).all()
    assert env.t == time_before


def test_scan_without_energy_changes_nothing():
    env, uav, _ = setup()
    uav.state.battery_wh = 0.0

    before = deepcopy(uav.state)
    scanned_before = uav.scanned.copy()
    time_before = env.t

    with pytest.raises(ValueError, match="năng lượng"):
        uav.scan()

    assert uav.state == before
    assert (uav.scanned == scanned_before).all()
    assert env.t == time_before


def test_move_and_scan_share_simulation_clock():
    env, uav, _ = setup()
    nx, ny = env.map.neighbors(*uav.state.pos)[0]

    _, fly_s, _ = uav.energy.move_cost(
        nx - uav.state.x,
        ny - uav.state.y,
    )
    scan_s, _ = uav.energy.scan_cost()

    assert uav.move_to(nx, ny)

    assert env.t == pytest.approx(fly_s + scan_s)
    assert uav.state.time_s == pytest.approx(env.t)
    assert uav.state.battery_wh >= 0.0
    
def test_wind_prediction_matches_execution():
    env, uav, _ = setup()
    env.weather.wind_speed = 2.0
    env.weather.wind_dir = 90.0

    nx, ny = env.map.neighbors(*uav.state.pos)[0]
    _, fly_s, fly_wh = uav.energy.move_cost(
        nx - uav.state.x,
        ny - uav.state.y,
        wind_speed=2.0,
        wind_dir_deg=90.0,
    )
    scan_s, scan_wh = uav.energy.scan_cost()

    battery_before = uav.state.battery_wh
    time_before = uav.state.time_s

    assert uav.move_to(nx, ny)

    assert battery_before - uav.state.battery_wh == pytest.approx(
        fly_wh + scan_wh
    )
    assert uav.state.time_s - time_before == pytest.approx(
        fly_s + scan_s
    )    

def test_s03_event_appears_on_uav_clock():
    from uav_sar.utils.config import load_yaml

    scenario = load_yaml("scenarios/s03_new_danger_zone.yaml")
    env = SAREnvironment.from_config(
        CFG, seed=42, scenario_cfg=scenario
    )
    env.step(0.0)
    uav = UAV(env, CFG, seed=42)

    start = scenario["dynamic_events"][0]["start"]
    scan_s, _ = uav.energy.scan_cost()
    assert scan_s > 0.0

    while env.t < start:
        assert env.risk_map.max() == 0.0
        uav.scan()
        assert uav.state.time_s == pytest.approx(env.t)

    assert env.risk_map.max() > 0.0
    assert uav.state.battery_wh >= 0.0    