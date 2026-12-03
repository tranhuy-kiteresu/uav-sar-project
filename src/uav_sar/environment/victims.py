"""Nạn nhân: vị trí ẩn, chỉ 'found' khi UAV quét trúng."""
from dataclasses import dataclass
import numpy as np


@dataclass
class Victim:
    id: int
    x: int
    y: int
    zone: int
    found: bool = False


def generate_victims(grid_map, zones, cfg, rng):
    if cfg.get("assignment", {}).get("version") == "assignment-p1p2-v1":
        return _assignment_victims(grid_map, zones, cfg, rng)
    v = cfg["victims"]
    prior = v["prior_by_zone"]
    probs = np.array([prior["P1"], prior["P2"], prior["P3"]], dtype=float)
    probs /= probs.sum()

    free = [c for c in grid_map.free_cells() if c != grid_map.base_station]
    by_zone = {1: [], 2: [], 3: []}
    for (x, y) in free:
        by_zone[zones.zone_of(x, y)].append((x, y))

    victims, tries = [], 0
    while len(victims) < v["count"] and tries < 5000:
        tries += 1
        zone = int(rng.choice([1, 2, 3], p=probs))
        if not by_zone[zone]:
            continue
        x, y = by_zone[zone][int(rng.integers(0, len(by_zone[zone])))]
        if all(max(abs(x - o.x), abs(y - o.y)) >= v["min_separation"] for o in victims):
            victims.append(Victim(len(victims), x, y, zone))
    return victims


def _assignment_victims(grid_map, zones, cfg: dict, rng) -> list[Victim]:
    """Guarantee one hidden victim per P1 component and no P3 victim, or fail."""
    v = cfg["victims"]
    if v["prior_by_zone"]["P3"] != 0:
        raise ValueError("Assignment P3 prior must be zero")
    regions = zones.region_ids(grid_map)
    ids = sorted(set(regions.ravel()) - {0})
    if not ids or len(ids) > v["count"]:
        raise ValueError("Victim count cannot satisfy all P1 regions")
    cells = [c for c in grid_map.free_cells() if c != grid_map.base_station and zones.zone_of(*c) in (1, 2)]
    groups = [[c for c in cells if regions[c[1], c[0]] == i] for i in ids]
    if any(not g for g in groups):
        raise ValueError("P1 region has no non-base target location")
    weights = np.array([v["prior_by_zone"][f"P{zones.zone_of(*c)}"] for c in cells], float)
    if not np.isfinite(weights).all() or (weights < 0).any() or weights.sum() <= 0:
        raise ValueError("Invalid assignment victim priors")
    weights /= weights.sum()
    for _ in range(cfg["assignment"]["placement_attempts"]):
        selected = []
        def add(cell):
            if all(max(abs(cell[0]-x), abs(cell[1]-y)) >= v["min_separation"] for x, y in selected):
                selected.append(cell)
                return True
            return False
        for group in sorted(groups, key=len):
            for index in rng.permutation(len(group)):
                if add(group[index]):
                    break
            else:
                break
        else:
            for _ in range(cfg["assignment"]["placement_draws"]):
                if len(selected) == v["count"]:
                    return [Victim(i, x, y, zones.zone_of(x, y)) for i, (x, y) in enumerate(selected)]
                add(cells[int(rng.choice(len(cells), p=weights))])
    raise ValueError("Assignment victim placement exhausted bounded attempts")
