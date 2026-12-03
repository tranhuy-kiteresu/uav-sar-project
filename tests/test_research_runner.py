"""Windows-spawn compatible independent research workers."""
from concurrent.futures import ProcessPoolExecutor

from uav_sar.experiments.run_scenarios import load_experiment_config,run_case
from uav_sar.experiments.run_store import read_run
from uav_sar.utils.config import load_yaml


def test_independent_research_workers_keep_pairing_and_artifacts(tmp_path):
    cfg=load_experiment_config(["experiments_smoke.yaml","experiments_research.yaml"])
    cfg["map"].update(width=6,height=6,obstacle_density=0)
    cfg["ga"].update(population_size=4,generations=1,elitism_count=1)
    cfg["research"]["workers_effective"]=2
    scenario=load_yaml("scenarios/s01_static_clear.yaml")
    with ProcessPoolExecutor(max_workers=2) as executor:
        a=executor.submit(run_case,cfg,scenario,42,"m1",tmp_path/"a")
        b=executor.submit(run_case,cfg,scenario,42,"m3",tmp_path/"b")
        rows=[a.result(timeout=60),b.result(timeout=60)]
    assert all(row["status"] != "error" for row in rows)
    saved=[read_run(row["path"]) for row in rows]
    assert len({run["metadata"]["pair_key"] for run in saved})==1
    assert all(run["metadata"]["execution_workers"]==2 for run in saved)
    assert all(run["summary"]["returned_to_base"] for run in saved)
