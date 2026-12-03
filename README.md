
## Cài đặt và kiểm thử

```powershell
pip install -r requirements.txt
python -B -m pytest tests -q -p no:cacheprovider
```


## Chạy một lần

```powershell
python scripts/run_demo.py --help
python scripts/run_demo.py --method m1 --seed 42
python scripts/run_demo.py --method m2 --seed 42
python scripts/run_demo.py --method m3 --seed 42
python scripts/run_demo.py --method m2 --seed 42 --scenario configs/scenarios/s03_new_danger_zone.yaml
```

## Chạy batch và điều chỉnh cấu hình

Bắt đầu bằng smoke nhỏ để kiểm tra cài đặt và pipeline:

```powershell
python scripts/run_all_experiments.py --config configs/experiments_smoke.yaml --methods m1 m2 m3 --seeds 42 43
```

Smoke không phải benchmark nghiên cứu. Cấu hình research đã đăng ký phải nạp tường minh:

```powershell
python scripts/run_research.py --mode pilot
python scripts/run_research.py --mode evaluation
```


## Kho dữ liệu


```powershell
python scripts/run_demo.py --method m2 --seed 7 --runs-dir data/scenarios_output/custom
python scripts/run_demo.py --method m2 --seed 42 --out results/figures/preview
$latestRun = Get-ChildItem data/scenarios_output -Filter metadata.json -File -Recurse | Sort-Object LastWriteTime -Descending | Select-Object -First 1
python scripts/inspect_run.py "$($latestRun.DirectoryName)"
```

## Web thống kê

```powershell
python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501
```

Mở http://127.0.0.1:8501. Web chỉ đọc dữ liệu và có:

- Lọc kịch bản/nhóm tương thích/phương pháp, xem cả lịch sử lỗi và tải CSV.
- Mean/std mẫu, tỷ lệ coverage/về trạm, số run và số seed môi trường độc lập.
- Ghép cặp theo cùng điều kiện; báo rõ run trùng, thiếu hoặc chưa đạt coverage mục tiêu.
- Chi tiết ảnh, pin, coverage, risk môi trường và cấu hình/summary của một lần chạy.

## Ablation cùng waypoint và replay môi trường động

```powershell
python scripts/run_research.py --config configs/experiments_ablation.yaml --mode validation
python scripts/run_research.py --config configs/experiments_ablation.yaml --mode evaluation
```


## V5: giới hạn gió và luật re-plan

```powershell
python scripts/run_demo.py --config configs/experiments_dynamic.yaml --method row_rule --seed 1200 --scenario configs/scenarios/s03_bounded_danger.yaml
python scripts/run_research.py --config configs/experiments_dynamic.yaml --mode evaluation
python scripts/run_research.py --config configs/experiments_dynamic.yaml --mode validation
```


## AI quan sát và benchmark GA động

```powershell
python -B scripts/run_risk_learning.py
python -B scripts/run_research.py --config configs/experiments_ga_dynamic.yaml --mode evaluation
```


## : cùng bộ chạy M1/M2/M3/greedy

```powershell
python -B scripts/run_all_experiments.py --config configs/experiments_baselines.yaml
python -B scripts/run_demo.py --config configs/experiments_baselines.yaml --method m2 --seed 42
```


## : web thống kê cơ bản

```powershell
python -B -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501
```

http://127.0.0.1:8501/ có lịch sử/lọc, chi tiết, so2run/overlay vàCSV; không cần mô
phỏng đang chạy. Giao diện nghiên cứu/AI cũ chuyển sang dashboard/research_app.py.
Hướng dẫn4chức năng, kiểm chứngrunlỗi và cácCSV: [docs/dashboard_v1.md](docs/dashboard_v1.md).


## : trước/sau có kiểm soát

```powershell
python -B scripts/run_research.py --config configs/experiments_before_after.yaml --mode pilot
python -B scripts/run_research.py --config configs/experiments_before_after.yaml --mode evaluation
```



## Step 8 — luật và sự cố nội tại


```powershell
python -B scripts/run_demo.py --config configs/experiments_faults.yaml --method row_rule --seed 9600 --scenario configs/scenarios/s04_battery_drop.yaml
python -B scripts/run_research.py --config configs/experiments_faults.yaml --mode validation
python -B -m pytest tests -q -p no:cacheprovider
```


```powershell
python -B scripts/run_research.py --config configs/experiments_faults_quality.yaml --mode evaluation
```


```powershell
python -B scripts/run_risk_learning_v2.py --config configs/risk_learning_v2.yaml
```
