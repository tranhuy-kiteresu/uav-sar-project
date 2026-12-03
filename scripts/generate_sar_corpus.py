"""Generate a versioned SAR corpus and validate every scenario before publishing its index."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np
from scipy.ndimage import distance_transform_edt, label, maximum_filter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from uav_sar.environment.grid_map import GridMap
from uav_sar.planning.astar import astar
from uav_sar.uav.energy_model import EnergyModel
from uav_sar.utils.config import load_config
from uav_sar.visualization.plot_map import plot_environment

VERSION = "sar-corpus-v1"
SIZE = 40
ALTITUDE_M = 50
SEED = 20261129
MIN_SEPARATION = 8
MIN_JACCARD_DISTANCE = .60
COUNTS = ((8, 13), (16, 23), (27, 36))
TIERS = ("easy", "medium", "hard")
KINDS = ("house", "structure", "trees", "boulder", "debris", "terrain_obstacle")
COLORS = ("#262626", "#55505d", "#284f36", "#655951", "#825835", "#786744")
ZONE_COLORS = ("#f4b6b6", "#f9d8a7", "#d9ead3")
PHASE_COLORS = ("#001f7f", "#802a87")
Y, X = np.mgrid[0:SIZE, 0:SIZE]
CROSS = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]])


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8")


def objects(rng, tier, base):
    codes = np.zeros((SIZE, SIZE), dtype=np.uint8)
    obstacle_id = np.zeros_like(codes)
    descriptions = []
    count = int(rng.integers(COUNTS[tier][0], COUNTS[tier][1] + 1))
    kinds = rng.permutation(np.resize(rng.permutation(len(KINDS)), count))
    for kind in kinds:
        for _ in range(250):
            w, h = map(int, rng.integers(2, 6 + (tier == 2), size=2))
            x, y = int(rng.integers(SIZE-w+1)), int(rng.integers(SIZE-h+1))
            dy, dx = np.mgrid[:h, :w]
            if kind in (0, 1):
                shape = np.ones((h, w), dtype=bool)
            else:
                shape = ((dx-(w-1)/2)/(w/2))**2 + ((dy-(h-1)/2)/(h/2))**2 <= 1
                if kind == 4:
                    shape &= rng.random((h, w)) > .24
            xx, yy = x+dx[shape], y+dy[shape]
            if (len(xx) < 3 or codes[yy, xx].any()
                    or np.any(np.maximum(abs(xx-base[0]), abs(yy-base[1])) <= 2)):
                continue
            oid = len(descriptions) + 1
            codes[yy, xx] = int(kind)+1
            obstacle_id[yy, xx] = oid
            descriptions.append(dict(id=oid, kind=KINDS[kind], bbox_xywh=[x,y,w,h],
                                     cells_xy=list(zip(xx.tolist(), yy.tolist()))))
            break
        else:
            return None
    return codes, obstacle_id, descriptions


def environment(rng, tier, blocked):
    def blobs(n, lo, hi, signed=False):
        field = np.zeros_like(X, dtype=float)
        for _ in range(n):
            x, y = rng.uniform(0, SIZE-1, 2)
            sx, sy = rng.uniform(lo, hi, 2)
            bump = np.exp(-.5 * (((X-x)/sx)**2 + ((Y-y)/sy)**2))
            field += bump * (rng.choice([-1, 1]) if signed else 1)
        return field

    def unit(field):
        return (field-field.min()) / max(np.ptp(field), 1e-8)

    # Fine ripples are added to hills and depressions to vary local slopes.
    roughness = rng.uniform(.04, .14) * np.sin(X*rng.uniform(.3,.8)+Y*rng.uniform(.2,.7))
    elevation = (14+7*tier) * unit(blobs(5, 3, 12, True) + roughness)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(elevation, 10))))
    turbulence = (.34+.25*tier) * unit(blobs(3+tier, 2, 7))
    angle = rng.uniform(0, 2*np.pi) + (0.9+.35*tier)*(unit(blobs(5, 3, 10, True))-.5)
    speed = (.35+.45*tier) + (.95+.47*tier)*unit(blobs(4, 3, 11, True))
    temperature = rng.uniform(19, 29) + (9+3*tier)*(unit(blobs(5, 3, 10, True))-.5)
    clouds = np.stack([blobs(2+tier, 2, 6) for _ in range(3)])
    obscurant_type = clouds.argmax(axis=0) + 1
    obscurant_type[clouds.max(axis=0) < .58] = 0
    visibility = 1 - (.45+.19*tier)*np.where(obscurant_type, unit(clouds.max(axis=0)), 0)
    # Local obstruction proxy for remote sensing. It combines obstacle screening
    # and relief. It is not a sensor-origin line-of-sight computation.
    near_obstacle = np.exp(-distance_transform_edt(~blocked)/1.65)
    relief = maximum_filter(elevation, size=7) - elevation
    occlusion = np.clip(.66*near_obstacle+.38*unit(relief), 0, 1)
    interference = unit(blobs(3+tier, 2, 8))
    gps = np.clip(1-(.48+.20*tier)*interference-.13*occlusion, .08, 1)
    link = np.clip(1-(.50+.19*tier)*unit(blobs(3+tier, 2, 7))-.17*occlusion, .08, 1)
    steering_cost = (.25*speed/4 + .25*turbulence + .25*(1-visibility)
                     + .16*occlusion + .24*(1-np.minimum(gps,link))
                     + .14*np.minimum(slope/25,1) + .08*unit(temperature))
    fields = dict(elevation_m=elevation, slope_deg=slope, turbulence=turbulence,
                  wind_x_m_s=speed*np.cos(angle), wind_y_m_s=speed*np.sin(angle),
                  wind_speed_m_s=speed, temperature_c=temperature, visibility=visibility,
                  obscurant_type=obscurant_type.astype(np.uint8), occlusion=occlusion,
                  gps_quality=gps, link_quality=link, traversal_risk=steering_cost)
    return {k: v.astype(np.float32) if v.dtype.kind == "f" else v for k,v in fields.items()}


def place_victims(rng, free, base):
    victims = []
    # Eight strata of equal area, with margins and pairwise separation.
    sectors = list(rng.permutation(8))
    p1_sectors = {int(rng.choice(pair)) for pair in ([0,1],[2,3],[4,5],[6,7])}
    for sector in sectors:
        col, row = sector % 4, sector // 4
        area = (free & (X >= col*10+1) & (X < col*10+9)
                & (Y >= row*20+1) & (Y < row*20+19))
        for px, py in [base, *((v["x"],v["y"]) for v in victims)]:
            area &= (X-px)**2 + (Y-py)**2 >= MIN_SEPARATION**2
        choices = np.argwhere(area)
        if not len(choices):
            return None
        y, x = map(int, choices[rng.integers(len(choices))])
        victims.append(dict(id=f"V{int(sector)+1:02}", x=x, y=y,
                            sector=int(sector)+1, priority=1 if sector in p1_sectors else 2))
    return sorted(victims, key=lambda v: v["id"])


def priority_zones(rng, free, victims):
    zones = np.full((SIZE, SIZE), 3, dtype=np.uint8)
    regions = []
    for victim in victims:
        offset_x, offset_y = map(int, rng.integers(-2,3,2))
        cx, cy = victim["x"]+offset_x, victim["y"]+offset_y
        radius = int(rng.integers(3,6))
        distance_sq = (X-cx)**2+(Y-cy)**2
        regions.append((radius, distance_sq))
        zones[distance_sq <= (radius+int(rng.integers(2,5)))**2] = 2
    # Add unconfirmed areas independently of the true positives.
    for _ in range(3):
        x,y = rng.integers(0,SIZE,2)
        zones[(X-x)**2+(Y-y)**2 <= int(rng.integers(3,6))**2] = 2
    for v, (radius, distance_sq) in zip(victims, regions):
        if v["priority"] == 1:
            x,y = v["x"],v["y"]
            components, _ = label(free & (distance_sq <= radius**2), CROSS)
            zones[components == components[y,x]] = 1
    return zones


def reference_route(grid, victims, fields, cfg):
    base = grid.base_station
    points = [base]
    visits = []
    pending = [(v["x"],v["y"],v["id"]) for v in victims]
    risk = fields["traversal_risk"]
    while pending:
        x,y = points[-1]
        choice = min(pending, key=lambda v: math.hypot(x-v[0],y-v[1])*(1+float(risk[v[1],v[0]])))
        pending.remove(choice)
        leg = astar(grid, (x,y), choice[:2], risk_map=risk, risk_weight=2.4)
        if not leg:
            return None
        points.extend(leg[1:])
        visits.append(dict(victim_id=choice[2], point_index=len(points)-1))
    return_to_base = astar(grid, points[-1], base, risk_map=risk, risk_weight=2.4)
    if len(return_to_base) < 2:
        return None
    search_end = len(points)-1
    points.extend(return_to_base[1:])
    energy = EnergyModel(cfg)
    dwell = {v["point_index"] for v in visits}
    distance = seconds = wh = 0.
    timeline = [0.]
    for i, ((x,y),(xx,yy)) in enumerate(zip(points, points[1:]), 1):
        u = .5*(float(fields["wind_x_m_s"][y,x])+float(fields["wind_x_m_s"][yy,xx]))
        v = .5*(float(fields["wind_y_m_s"][y,x])+float(fields["wind_y_m_s"][yy,xx]))
        # EnergyModel accepts the direction FROM which wind arrives.
        d,t,e = energy.move_cost(xx-x,yy-y,math.hypot(u,v),math.degrees(math.atan2(-v,-u)))
        distance += d
        seconds += t
        wh += e
        if i in dwell:
            t,e = energy.scan_cost()
            seconds += t
            wh += e
        timeline.append(round(seconds,4))
    if wh > cfg["battery"]["capacity_wh"]*(1-cfg["battery"]["reserve_ratio"]):
        return None
    return dict(method="oracle_victim_waypoints_risk_weighted_astar", points_xy=points,
                search_end_index=search_end, return_start_index=search_end,
                waypoint_visits=visits, elapsed_s=timeline, distance_m=round(distance,3),
                duration_s=round(seconds,3), energy_wh=round(wh,3))


def validate(grid, power, victims, route):
    positions = {(v["x"],v["y"]) for v in victims}
    path = route["points_xy"]
    reachable = grid.reachable_from(grid.base_station)
    components, _ = label((power == 1) & grid.free_mask, CROSS)
    assert positions <= reachable and len(positions)==8 and len({v["sector"] for v in victims})==8
    assert all(math.dist(a,b) >= MIN_SEPARATION for a in positions for b in positions if a!=b)
    assert set(np.unique(power))=={1,2,3} and all(power[v["y"],v["x"]]==v["priority"] for v in victims)
    assert set(np.unique(components))-{0} <= {components[y,x] for x,y in positions}
    assert path[0]==path[-1]==grid.base_station and positions <= set(path[:route["search_end_index"]+1])
    assert all(b in grid.neighbors(*a) for a,b in zip(path,path[1:]))


def render(path, grid, zones, codes, fields, victims, route, map_id, difficulty):
    fig = plt.figure(figsize=(12,7.5))
    gs = fig.add_gridspec(4,6,width_ratios=[1,1,1,.85,.85,.85],
                          height_ratios=[1,1,1,.36],left=.055,right=.965,
                          top=.92,bottom=.025,wspace=.28,hspace=.34)
    ax = fig.add_subplot(gs[:3,:3])
    proxy = SimpleNamespace(map=grid, zones=SimpleNamespace(priority=zones), victims=[])
    plot_environment(proxy, ax=ax, show_legend=False)
    cm = ListedColormap([(0,0,0,0), *COLORS])
    ax.imshow(codes,cmap=cm,vmin=0,vmax=len(COLORS),interpolation="nearest")
    for z in (1,2,3):
        yy,xx = np.nonzero((zones==z) & (codes==0))
        index = ((xx%5==2)&(yy%5==2))
        ax.scatter(xx[index],yy[index],c="#4c4242",marker={1:"o",2:"+",3:"."}[z],
                   alpha=.42,s=7,linewidths=.5)
    coords = np.asarray(route["points_xy"])
    boundary = route["search_end_index"]
    for segment,color,style in zip((coords[:boundary+1],coords[boundary:]),PHASE_COLORS,("-","--")):
        ax.plot(*segment.T,style,color=color,lw=1.65,zorder=4)
        indices = np.unique(np.linspace(0,len(segment)-2,max(1,len(segment)//5),dtype=int))
        a,b = segment[indices],segment[indices+1]
        delta = b-a
        ax.quiver(a[:,0],a[:,1],delta[:,0],delta[:,1],angles="xy",scale_units="xy",scale=.61,
                  width=.006,headaxislength=4,color=color,zorder=5)
    ax.scatter([v["x"] for v in victims],[v["y"] for v in victims],marker="x",
               c="#cb0815",lw=1.7,s=53,zorder=6)
    ax.scatter(*grid.base_station,marker="s",s=125,c="#ffd700",edgecolors="black",zorder=8)
    ax.set(xticks=range(0,SIZE,5),yticks=range(0,SIZE,5),xlabel="x (cell)",ylabel="y (cell)")
    legend = [Patch(facecolor=c,label=f"P{i}  {symbol}") for i,c,symbol in
              zip((1,2,3),ZONE_COLORS,("○","+","·"))]
    legend += [Patch(facecolor=c,label=k.replace("_"," ").title()) for k,c in zip(KINDS,COLORS)]
    legend += [Line2D([],[],color=PHASE_COLORS[0],label="Search →"),
               Line2D([],[],color=PHASE_COLORS[1],ls="--",label="Return →"),
               Line2D([],[],color="#cb0815",ls="",marker="x",label="Victim"),
               Line2D([],[],color="#ffd700",ls="",marker="s",markeredgecolor="black",label="Base")]
    key = fig.add_subplot(gs[3,:])
    key.set_axis_off()
    key.legend(handles=legend,loc="center",ncol=7,frameon=False,fontsize=8,handlelength=1.4)
    layers = [
        ("Wind · m/s","wind_speed_m_s","YlGnBu",0,4),
        ("Turbulence","turbulence","Purples",0,1),
        ("Temperature · °C","temperature_c","coolwarm",12,39),
        ("Visibility","visibility","Greys_r",0,1),
        ("Occlusion","occlusion","Oranges",0,1),
        ("GPS quality","gps_quality","cividis",0,1),
        ("Link quality","link_quality","cividis",0,1),
        ("Elevation · m","elevation_m","terrain",0,35),
        ("Slope · °","slope_deg","copper",0,35),
    ]
    for i,(title,key,cmap,lo,hi) in enumerate(layers):
        panel = fig.add_subplot(gs[i//3,3+i%3])
        image = panel.imshow(fields[key],cmap=cmap,vmin=lo,vmax=hi)
        panel.set(title=title,xticks=[],yticks=[])
        panel.title.set_fontsize(9)
        if i==0:
            q = np.s_[3::8,3::8]
            panel.quiver(X[q],Y[q],fields["wind_x_m_s"][q],fields["wind_y_m_s"][q],
                         angles="xy",scale_units="xy",scale=.45,color="#152235",width=.012)
        bar = fig.colorbar(image,ax=panel,fraction=.055,pad=.035,ticks=[lo,hi])
        bar.ax.tick_params(labelsize=6)
    fig.suptitle(f"{map_id}   |   {difficulty.title()}   |   SAR 400 × 400 m",fontsize=15,y=.977)
    fig.savefig(path,dpi=105,facecolor="white")
    plt.close(fig)


def summarize_output(folder, scenario, labels, blocked):
    route = labels["reference_route"]
    files = {name:hashlib.sha256((folder/name).read_bytes()).hexdigest()
             for name in ("scenario.json","labels.json","layers.npz","map.png")}
    return dict(map_id=scenario["map_id"],path=f'{scenario["split"]}/{scenario["map_id"]}',
                split=scenario["split"],difficulty=scenario["difficulty"],seed=scenario["seed"],
                obstacles=len(scenario["obstacles"]),blocked_fraction=float(blocked.mean()),
                base_xy=scenario["base_xy"],minimum_spacing_m=labels["minimum_victim_spacing_m"],
                route_m=route["distance_m"],route_s=route["duration_s"],route_wh=route["energy_wh"],
                files_sha256=files), int.from_bytes(np.packbits(blocked).tobytes(),"little")


def generate(args):
    index,tier,split,seed,output,resume = args
    map_id = f"SAR-{index:04}"
    folder = output/split/map_id
    if resume and all((folder/name).is_file() for name in ("scenario.json","labels.json","layers.npz","map.png")):
        scenario = json.loads((folder/"scenario.json").read_text(encoding="utf-8"))
        labels = json.loads((folder/"labels.json").read_text(encoding="utf-8"))
        if (scenario["map_id"],scenario["seed"],scenario["difficulty"],scenario["split"],scenario["version"]) != (
                map_id,seed,TIERS[tier],split,VERSION):
            raise ValueError(f"Incompatible saved map: {folder}")
        with np.load(folder/"layers.npz",allow_pickle=False) as layers:
            blocked = layers["blocked"]
        return summarize_output(folder,scenario,labels,blocked)
    cfg = load_config("default.yaml","uav_params.yaml")
    rng = np.random.default_rng(seed)
    for attempt in range(1,501):
        base = tuple(map(int,rng.integers(2,SIZE-2,2)))
        obstacle = objects(rng,tier,base)
        if obstacle is None:
            continue
        codes, obstacle_ids, descriptions = obstacle
        blocked = codes!=0
        grid = GridMap(blocked,base)
        if len(grid.reachable_from(base)) != int(grid.free_mask.sum()):
            continue
        fields = environment(rng,tier,blocked)
        victims = place_victims(rng,grid.free_mask,base)
        if victims is None:
            continue
        zones = priority_zones(rng,grid.free_mask,victims)
        route = reference_route(grid,victims,fields,cfg)
        if route is not None:
            break
    else:
        raise RuntimeError(f"Generation constraints exhausted for SAR-{index:04}")
    validate(grid,zones,victims,route)
    assert set(np.unique(codes))==set(range(7))
    assert all(np.isfinite(f).all() for f in fields.values())
    assert np.all(fields["wind_speed_m_s"]<4) and np.max(fields["elevation_m"]) < ALTITUDE_M-10
    folder.mkdir(parents=True,exist_ok=resume)
    np.savez_compressed(folder/"layers.npz",blocked=blocked,priority=zones,
                        obstacle_type=codes,obstacle_id=obstacle_ids,**fields)
    scenario = dict(map_id=map_id,version=VERSION,seed=seed,attempt=attempt,split=split,
                    difficulty=TIERS[tier],width=SIZE,height=SIZE,cell_size_m=10,
                    coordinate_convention="zero-based xy; arrays[y,x]; +x right / +y down",
                    base_xy=base,cruise_altitude_m_reference=ALTITUDE_M,
                    minimum_terrain_clearance_m=round(ALTITUDE_M-float(fields["elevation_m"].max()),3),
                    obstacles=descriptions,priority_codes={"1":"confirmed","2":"suspected","3":"empty"},
                    obscurant_codes={"0":"clear","1":"fog","2":"smoke","3":"dust"},
                    wind_convention="vectors point toward direction of flow in grid axes",
                    units={"wind":"m/s","temperature":"°C","slope":"degrees","elevation":"m"},
                    raster_file="layers.npz")
    write_json(folder/"scenario.json",scenario)
    separation = min(math.hypot(a["x"]-b["x"],a["y"]-b["y"])
                     for i,a in enumerate(victims) for b in victims[i+1:])
    labels = dict(map_id=map_id,victims=victims,reference_route=route,
                  minimum_victim_spacing_m=round(10*separation,3),
                  route_scope="Oracle demonstration; exact victim coordinates are privileged labels.")
    write_json(folder/"labels.json",labels)
    image = folder/"map.png"
    temporary_image = image.with_name("rendering.png")
    render(temporary_image,grid,zones,codes,fields,victims,route,map_id,TIERS[tier])
    temporary_image.replace(image)
    return summarize_output(folder,scenario,labels,blocked)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--count",type=int,default=1000)
    parser.add_argument("--seed",type=int,default=SEED)
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--resume",action="store_true",help="Resume an incomplete corpus with the same seed and count")
    args = parser.parse_args()
    if args.count < 3 or args.workers < 1 or args.seed < 0:
        parser.error("count >= 3, workers >= 1, seed >= 0 required")
    output = args.output.resolve()
    if args.resume and (output/"manifest.json").exists():
        parser.error("Cannot resume a completed corpus")
    output.mkdir(parents=True,exist_ok=args.resume)
    seeds = np.random.SeedSequence(args.seed).generate_state(args.count,dtype=np.uint64)
    rng = np.random.default_rng(args.seed)
    split_by_idx = {}
    for tier in range(3):
        group = rng.permutation(np.arange(tier,args.count,3))
        for rank,index in enumerate(group):
            split_by_idx[int(index)] = ("test" if rank%10==0 else "validation" if rank%10==1 else "train")
    tasks = [(i+1,i%3,split_by_idx[i],int(seeds[i]),output,args.resume) for i in range(args.count)]
    samples = []
    masks = []
    nearest = (1.,None,None)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for sample,mask in pool.map(generate,tasks,chunksize=3):
            for previous,other_mask in zip(samples,masks):
                distance = 1-(mask&other_mask).bit_count()/(mask|other_mask).bit_count()
                if distance < MIN_JACCARD_DISTANCE:
                    raise ValueError(f"Near-identical obstacle grids: {sample['map_id']}, {previous['map_id']}")
                if distance < nearest[0]:
                    nearest=(distance,previous["map_id"],sample["map_id"])
            masks.append(mask)
            samples.append(sample)
            if len(samples)%25 == 0 or len(samples)==args.count:
                print(f"{len(samples)}/{args.count} generated and checked",flush=True)
    split_counts = Counter((s["split"],s["difficulty"]) for s in samples)
    inventory = dict(version=VERSION,count=len(samples),seed=args.seed,
                     split_counts={s:{t:split_counts[s,t] for t in TIERS}
                                   for s in sorted(set(s["split"] for s in samples))},
                     pairwise_obstacle_check=dict(pairs=len(samples)*(len(samples)-1)//2,
                                                  required_distance=MIN_JACCARD_DISTANCE,
                                                  observed_min_distance=nearest[0],map_ids=nearest[1:]),
                     checks=["P1 components contain victims","no victims in P3",
                             "one victim per sector with minimum pair spacing",
                             "all free cells reachable","legal steps and return to base",
                             "oracle visits every victim and retains battery reserve"],
                     maps=samples)
    (output/"README.md").write_text("""# Bộ dữ liệu SAR 2D

Mỗi thư mục bản đồ có bốn tệp.

- `scenario.json` chứa metadata quan sát được, trạm, quy ước tọa độ và danh sách vật cản.
- `layers.npz` chứa các lưới 40 × 40. Đọc bằng `numpy.load(path, allow_pickle=False)` và truy cập lưới bằng `[y, x]`.
- `labels.json` chứa tọa độ thật của nạn nhân, quỹ đạo tham chiếu và thời gian tích lũy tại từng điểm.
- `map.png` minh họa vùng ưu tiên, vật cản, trạm, hai chặng bay, mũi tên và chín lớp môi trường.

`manifest.json` liệt kê bản đồ theo tập train/validation/test, mã SHA-256 từng tệp và phép kiểm tra khoảng cách Jaccard trên lưới vật cản. Tái tạo bằng `python -B scripts/generate_sar_corpus.py --output <thu-muc-moi>`, dùng seed và count trong manifest nếu khác mặc định.

## Dùng trong học máy và học tăng cường

Dùng `scenario.json` và những lớp quan sát được phù hợp với thiết kế cảm biến. Giữ `labels.json` cho môi trường chấm điểm hoặc dữ liệu chuyên gia. Ảnh PNG hiển thị nhãn thật. Quỹ đạo tham chiếu được lập với tọa độ nạn nhân đã biết nên các điểm đích của nó tiết lộ nhãn và kết quả không đại diện cho tìm kiếm mù. P1/P2 được sinh để tương quan với sự có mặt của nạn nhân. Tránh đưa độ che khuất, GPS hoặc các trường đầy đủ vào quan sát nếu tác nhân chỉ có cảm biến cục bộ.

## Quy ước mô phỏng

Mỗi ô 10 m. Giá trị visibility, occlusion, turbulence, gps_quality và link_quality là chỉ số 0–1. Độ che khuất ước lượng từ vị trí vật cản và chênh cao cục bộ. Gió và môi trường là trường không gian tĩnh trong mỗi chuyến. Mô hình bay lưới 8 hướng ở độ cao 50 m so với mốc bản đồ, né các cột vật cản và cấm cắt góc. A* dùng chi phí rủi ro theo ô, còn ước tính thời gian và năng lượng dùng thành phần gió theo hướng bay. Thời gian bao gồm dừng quét tại các điểm đích. Cấp khó kiểm soát mật độ vật cản và cường độ môi trường theo dải sinh dữ liệu. Độ khó thực nghiệm còn phụ thuộc thuật toán và mô hình cảm biến.
""",encoding="utf-8")
    write_json(output/"manifest.json",inventory)
    print(json.dumps({"validated_corpus":str(output),"count":len(samples)},ensure_ascii=True),flush=True)


if __name__ == "__main__":
    main()

