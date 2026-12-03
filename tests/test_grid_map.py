from uav_sar.utils.config import load_config
from uav_sar.environment.sar_env import SAREnvironment

CFG = load_config("default.yaml", "uav_params.yaml")


def make(seed=42):
    return SAREnvironment.from_config(CFG, seed=seed)


def test_same_seed_same_map():
    a, b = make(7), make(7)
    assert (a.map.grid == b.map.grid).all()
    assert [(v.x, v.y) for v in a.victims] == [(v.x, v.y) for v in b.victims]


def test_base_station_is_free():
    env = make()
    assert env.map.is_free(*env.map.base_station)


def test_all_free_cells_reachable_from_base():
    env = make()
    reach = env.map.reachable_from(env.map.base_station)
    assert set(env.map.free_cells()) == reach


def test_victims_on_free_cells_and_separated():
    env = make()
    sep = CFG["victims"]["min_separation"]
    assert len(env.victims) > 0
    for v in env.victims:
        assert env.map.is_free(v.x, v.y)
        assert (v.x, v.y) != env.map.base_station
    for i, a in enumerate(env.victims):
        for b in env.victims[i + 1:]:
            assert max(abs(a.x - b.x), abs(a.y - b.y)) >= sep


def test_priority_zones_valid():
    env = make()
    assert set(env.zones.priority.flatten().tolist()) <= {1, 2, 3}
    assert (env.zones.priority == 1).any()


def test_no_corner_cutting():
    from uav_sar.environment.grid_map import GridMap
    import numpy as np
    g = np.zeros((3, 3), dtype=int)
    g[0, 1] = 1                      # vật cản ở (1,0)
    gm = GridMap(g, (0, 0))
    assert (1, 1) not in gm.neighbors(0, 0, diagonal=True, corner_cutting=False)
    assert (1, 1) in gm.neighbors(0, 0, diagonal=True, corner_cutting=True)
