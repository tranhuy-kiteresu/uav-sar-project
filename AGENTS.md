# AGENTS.md — UAV Search & Rescue: AI Risk Assessment + Trajectory Optimization

> File này là "nguồn sự thật" (single source of truth) cho toàn bộ project.
> Mọi thay đổi về kiến trúc, quy ước, cấu trúc thư mục phải được cập nhật tại đây trước khi code.

---

## 1. Tổng quan project

**Tên đề tài:** Ứng dụng AI đánh giá rủi ro và tối ưu quỹ đạo bay UAV cho nhiệm vụ tìm kiếm cứu nạn trong môi trường động (Chủ đề 5 + 6).

**Ý tưởng cốt lõi:** Không bay theo 1 quỹ đạo cố định từ đầu đến cuối, mà chạy vòng lặp:

```
Theo dõi trạng thái → AI đánh giá Risk → Cảnh báo → Đánh giá lại quỹ đạo → Re-plan khi cần
```

**Tối ưu đa mục tiêu (5 tiêu chí):** Quãng đường + Thời gian + Tiêu hao năng lượng + Mức độ rủi ro + Độ bao phủ (Coverage).

**Hạn nộp / bảo vệ hiện tại:** 03/12/2026 (người dùng cập nhật ngày 07/11/2026). Bắt đầu: 17/08.
Các mốc 11/11 trong nhật ký bên dưới là kế hoạch lịch sử, không phải hạn hiện tại.

### Các phương pháp thực nghiệm

- Greedy demo: chính sách tạm hiện có; lưu với tên `greedy`.
  Không tự động coi là M2.

- M1 — Random:
  Chọn điểm quét ngẫu nhiên, nối bằng đường khả thi.
  Là mốc so sánh ngẫu nhiên, không phải cận dưới toán học.

- M2 — Quét lưới + A*:
  Chọn thứ tự mục tiêu theo chính sách quét được công bố rõ;
  A* nối các mục tiêu và điểm hạ cánh.
  Phiên bản đầu đề xuất dùng quét zíc-zắc theo hàng.

- M3 — GA + A*:
  GA lựa chọn/tối ưu danh sách waypoint theo fitness.
  A* tạo đường nối khả thi giữa các waypoint.
  Là phương pháp heuristic, chưa bảo đảm tối ưu toàn cục.

- M4 — GA + Risk AI + dynamic re-planning:
  Cập nhật quyết định từ trạng thái hiện tại và môi trường động;
  giữ coverage đã thực hiện và sử dụng pin còn lại.

- Đối chứng bổ sung:
  GA + re-planning bằng luật, không dùng ML,
  để tách lợi ích của AI khỏi lợi ích của re-planning. 
### Phạm vi mô phỏng và giới hạn kết luận

- Một UAV hoạt động trên bản đồ lưới 2D, giả định độ cao cố định.
- Đường bay là chuỗi ô lưới hợp lệ; chưa mô phỏng đầy đủ động lực học,
  gia tốc và giới hạn đổi hướng của UAV thật.
- Phân biệt hai bài toán:
  1. Tìm đường khả thi giữa hai điểm.
  2. Chọn điểm quét và thứ tự quét để thực hiện nhiệm vụ tìm kiếm.
- Tổng quãng đường tính trên đường UAV thực sự di chuyển,
  bao gồm đoạn về điểm hạ cánh.
- Không kết luận phương pháp tốt hơn chỉ dựa vào đường ngắn hơn;
  phải báo cáo đồng thời coverage, năng lượng và trạng thái kết thúc.
- Kết quả hiện tại có giá trị trong phạm vi mô phỏng đã công bố.
---

## 2. Kiến thức cốt lõi (phải bám sát khi code)

### 2.1 Fitness chính thức — budget-executed-mean-v3

```text
F = 0.20*D_n + 0.10*T_n + 0.10*E_n + 0.15*R_n + 0.45*(1-C_w) + Penalty
D_n = D/(D + D_ref), D_ref = 5000 m
T_n = T/(T + T_ref), T_ref = 1200 s
E_n = E/[capacity_wh*(1-reserve_ratio)]
R_n = mean risk tại các vị trí thực thi, gồm vị trí đầu và đường về
C_w = coverage có trọng số P1/P2/P3, trong [0,1]
```

- Trọng số, chuẩn hóa, penalty đọc từ configs/fitness_weights.yaml. Tổng trọng số bằng 1.
- D/T chuẩn hóa đơn điệu, không chặn tại 1 làm mất phân biệt tour dài.
  E_n <= 1 cho nhiệm vụ khả thi; vi phạm ngân sách nhận penalty.
- Chấm phần tour thực thi được theo cùng ngân sách bước tới + về + dự trữ,
  cùng A* và quy tắc bỏ waypoint đã quét. Không chấm coverage toàn tour vượt pin.
- P1 chỉ được ưu tiên qua C_w, không có bonus riêng; risk dùng mean, bỏ tail spatial cũ.
- Đây là ưu tiên thiết kế, chưa phải trọng số tối ưu thực nghiệm. Ở S01, R=0 và
  D/T/E tương quan; cần phân tích độ nhạy trước khi mở rộng kết luận.
- Protocol budget-executed-fitness-v3 tách dữ liệu v1/v2; xem docs/research_protocol.md.
- Với S01, predicted_components của M3 phải khớp objective_components thực thi.

### 2.2 Mã hóa Chromosome
- Chromosome = **danh sách waypoint / grid index** theo thứ tự thăm.
- Mọi chromosome hợp lệ phải đi qua **đường nối khả thi** (A* nối giữa 2 waypoint liên tiếp) → đảm bảo **không xuyên vật cản**.
- **Crossover** (order crossover/OX hoặc PMX) và **Mutation** (swap/insert/reverse) chỉ hoán vị waypoint; sau đó luôn **repair** bằng A* nối đoạn. Không được sinh đường thẳng cắt qua vật cản.

### 2.3 Re-planning trong môi trường động
- **KHÔNG** chạy lại từ vị trí xuất phát ban đầu.
- Chạy từ **vị trí hiện tại → các điểm/ô chưa quét còn lại → điểm hạ cánh**.
- Giữ lại tập ô đã quét (visited/covered) giữa các lần re-plan.

### 2.4 Phân tầng rủi ro
| Loại | Ví dụ | Nguồn |
|------|-------|-------|
| **Dynamic Risk** (ngoại cảnh) | gió, bão, vùng nguy hiểm mới xuất hiện | `environment/dynamic_events.py` |
| **Internal Risk** (nội tại) | tụt pin nhanh, lỗi động cơ, mất GPS | `uav/sensors.py` |

Risk Score tổng hợp → phân loại **Low / Medium / High / Critical**.
Trigger re-plan khi: Risk ≥ ngưỡng (mặc định: `High`), hoặc xuất hiện vùng nguy hiểm trên quỹ đạo hiện tại, hoặc Critical → ưu tiên về điểm hạ cánh an toàn.

---

## 3. Cấu trúc thư mục chuẩn

```
uav-sar-project/
├── AGENTS.md                     # File này — định hướng & quy ước
├── README.md                     # Hướng dẫn cài đặt, chạy nhanh
├── requirements.txt              # Thư viện Python
├── pyproject.toml                # (tùy chọn) cấu hình package, ruff, pytest
├── .gitignore
│
├── configs/                      # Mọi tham số nằm ở đây, không hard-code
│   ├── default.yaml              # Cấu hình chung (kích thước lưới, seed, ...)
│   ├── experiments.yaml        # Thu muc luu cac lan chay
│   ├── experiments_smoke.yaml  # Kiem chung nho, khong phai benchmark
│   ├── experiments_research.yaml # Fitness/waypoint/GA va 30 seed da dang ky
│   ├── experiments_ablation.yaml # Cung waypoint, S01 30 seed va S02/S03 validation
│   ├── experiments_dynamic.yaml  # Wind limits, rule repair, research/validation
│   ├── experiments_faults.yaml   # Step8 S03/S04 rules, S05/S06 conservative stops
│   ├── experiments_faults_quality.yaml # opt-in map v2 and paired S03/S04 30seed
│   ├── experiments_search.yaml   # S01 paired victim-search protocol
│   ├── fitness_weights.yaml      # w1..w5 của hàm mục tiêu
│   ├── ga_params.yaml            # pop_size, generations, pc, pm, elitism
│   ├── risk_thresholds.yaml      # Ngưỡng Low/Medium/High/Critical + trigger
│   ├── risk_learning_v2.yaml     # Observed-route target/splits/families/calibration/gates
│   ├── uav_params.yaml           # Pin, tốc độ, tiêu hao, tầm quét
│   └── scenarios/                # Mỗi kịch bản 1 file YAML
│       ├── s01_static_clear.yaml
│       ├── s02_wind_gust.yaml
│       ├── s03_new_danger_zone.yaml
│       ├── s02_bounded_wind.yaml
│       ├── s03_bounded_danger.yaml
│       ├── s04_battery_drop.yaml
│       ├── s05_motor_fault.yaml
│       └── s06_gps_loss.yaml
│
├── data/
│   ├── maps/                     # Bản đồ lưới sinh ra/lưu lại (.npy / .json)
│   ├── risk_dataset/             # Dataset rủi ro mô phỏng (.csv)
│   │   ├── raw/
│   │   └── processed/
│   └── scenarios_output/         # Dữ liệu thô khi chạy kịch bản
│
├── src/
│   └── uav_sar/
│       ├── __init__.py
│       │
│       ├── environment/          # Môi trường Search & Rescue
│       │   ├── grid_map.py           # Bản đồ lưới, vật cản
│       │   ├── priority_zones.py     # Vùng ưu tiên P1/P2/P3
│       │   ├── victims.py            # Vị trí nạn nhân
│       │   ├── weather.py            # Gió, nhiệt độ theo thời gian
│       │   └── dynamic_events.py     # Bão, vùng nguy hiểm xuất hiện thêm
│       │
│       ├── uav/                  # Mô hình UAV mô phỏng
│       │   ├── state.py              # Vị trí, pin, tốc độ, trạng thái động cơ, GPS
│       │   ├── energy_model.py       # Tiêu hao năng lượng
│       │   ├── mission_budget.py     # WindBudget/reserve/deadline dung chung
│       │   ├── sensors.py            # Internal risk sources
│       │   └── uav_model.py          # Di chuyển, quét, cập nhật trạng thái
│       │
│       ├── planning/             # Thuật toán quỹ đạo
│       │   ├── belief_search.py      # Opt-in victim belief, no hidden GT
│       │   ├── random_planner.py     # M1
│       │   ├── astar.py              # M2: tìm đường
│       │   ├── coverage.py           # Quét lưới, tính coverage
│       │   ├── ga/                   # M3
│       │   │   ├── chromosome.py     # Mã hóa waypoint/grid index
│       │   │   ├── operators.py      # selection, crossover, mutation, repair
│       │   │   ├── fitness.py        # Hàm mục tiêu chuẩn hóa
│       │   │   └── ga_planner.py     # Vòng lặp GA
│       │   └── replanner.py          # M4: re-plan từ vị trí hiện tại
│       │
│       ├── risk/                 # AI đánh giá rủi ro
│       │   ├── dataset_generator.py  # Sinh dữ liệu rủi ro mô phỏng
│       │   ├── features.py           # Tiền xử lý, chọn đặc trưng
│       │   ├── train.py              # Decision Tree / Random Forest / XGBoost
│       │   ├── evaluate.py           # Accuracy, Precision, Recall, F1, confusion matrix
│       │   ├── risk_model.py         # Load model, predict Risk Score + level
│       │   ├── observations.py       # Shared packet/map/known-route features and fallback
│       │   ├── learning_v2.py        # Strict v6 reader, calibration and episode evaluation
│       │   └── risk_levels.py        # Ánh xạ Low/Medium/High/Critical
│       │
│       ├── integration/          # Kết hợp AI + quỹ đạo
│       │   ├── mission_controller.py # Vòng lặp: theo dõi → đánh giá → cảnh báo → re-plan
│       │   └── trigger.py            # Điều kiện kích hoạt re-plan
│       │
│       ├── experiments/          # Thực nghiệm & so sánh
│       │   ├── search_metrics.py     # Offline discovery/censor/paired metrics
│       │   ├── run_store.py        # Luu/doc artifact JSON + CSV, schema v1
│       │   ├── run_scenarios.py      # Chạy M1..M4 trên các kịch bản
│       │   ├── metrics.py            # Distance, Time, Coverage, Energy, Risk, Victims found
│       │   └── compare.py            # Tổng hợp bảng so sánh
│       │
│       ├── visualization/        # Hình ảnh & animation
│       │   ├── replay.py          # Dung frame offline tu snapshot/telemetry
│       │   ├── plot_map.py
│       │   ├── plot_results.py
│       │   └── animate.py
│       │
│       └── utils/
│           ├── config.py             # Đọc YAML
│           ├── seed.py               # Cố định random seed
│           └── logger.py
│
├── dashboard/                    # Giao diện demo (Streamlit/Pygame)
│   └── app.py
│
├── models/                       # Model đã huấn luyện
│   ├── risk_rf.joblib
│   └── model_card.md             # Mô tả dữ liệu, metric, phiên bản
│
├── results/                      # Kết quả thực nghiệm (có thể tái tạo)
│   ├── tables/                   # CSV/Markdown bảng so sánh
│   ├── figures/                  # Biểu đồ, ảnh quỹ đạo
│   ├── animations/
│   └── logs/
│
├── tests/                        # Unit test
│   ├── test_belief_search.py     # Causality/keyed sensors/budgets/CLI
│   ├── test_energy_model.py    # Chi phi duong ve va doi chieu Dijkstra
│   ├── test_baselines.py       # Bo chay chung va du tru tung buoc
│   ├── test_compare.py         # Nhom tuong thich, coverage, ghep cap
│   ├── test_dashboard.py       # Streamlit AppTest
│   ├── test_research_fitness.py # Formula, waypoint, cache, du doan/thuc thi
│   ├── test_research_runner.py  # Process pool tren Windows
│   ├── test_ablation_dynamic.py # Cung pool, risk/weather/reset/energy, source ZIP
│   ├── test_replay.py           # Frame dung telemetry va semantics legacy
│   ├── test_dynamic_planning.py # Wind/state/trigger/hover/negative control
│   ├── test_internal_faults.py  # Step8 actual faults/current-state return/partial trace
│   ├── test_map_quality.py      # Legacy bytes, bounded rejection, paired snapshots
│   ├── test_run_store.py       # Khong ghi de, du lieu thieu, loi giua lan chay
│   ├── test_run_demo.py        # CLI hai lan chay va doc lai artifact
│   ├── test_grid_map.py
│   ├── test_dynamic_events.py  # Khoảng hoạt động và end=null
│   ├── test_uav_model.py       # Pin, thời gian, gió, kích hoạt S03
│   ├── test_astar.py
│   ├── test_ga_operators.py      # Kiểm tra không xuyên vật cản
│   ├── test_fitness.py
│   ├── test_risk_v2.py           # Causality, v6, family/calibration splits and stale fallback
│   ├── test_risk_model.py
│   └── test_replanner.py
│
├── notebooks/                    # Khám phá dữ liệu, thử nghiệm nhanh (không chứa logic chính)
│   ├── 01_eda_risk_dataset.ipynb
│   └── 02_result_analysis.ipynb
│
├── scripts/                      # Lệnh chạy nhanh
│   ├── generate_dataset.py
│   ├── run_risk_learning_v2.py  # Registered fresh families, data and calibrated shadow AI
│   ├── train_risk_model.py
│   ├── inspect_run.py          # Doc lai artifact khong chay mo phong
│   ├── run_research.py         # Manifest, pilot/evaluation, checkpoint va paired stats
│   ├── run_demo.py
│   └── run_all_experiments.py
│
└── docs/
    ├── plan.md                   # Tiến độ theo tuần
    ├── design.md                 # Sơ đồ kiến trúc, quyết định thiết kế
    ├── references.md             # Tài liệu tham khảo
    ├── research_protocol.md      # Dang ky fitness va thiet ke 30 seed
    ├── dynamic_validation.md     # Bang chung dong, replay va dieu kien truoc M4
    ├── dynamic_planning.md       # V5: wind budget/limits/rules va ket qua
    ├── rule_replanning.md        # V6 Step8 fault semantics, demo and offline trace
    ├── victim_search.md          # S01 protocol and audited paired results
    ├── fault_benchmark.md        # Quality-v2 protocol and 30seed paired results
    ├── risk_learning_v2.md       # Observed-route AI protocol, metrics and failed promotion gate
    ├── report/                   # Báo cáo
    └── slides/                   # Slide thuyết trình
```

---

## 4. Quy ước code

- **Ngôn ngữ:** Python 3.10+. Thư viện chính: `numpy`, `pandas`, `scikit-learn`, `xgboost`, `matplotlib`, `pyyaml`, `streamlit` (hoặc `pygame`), `pytest`.
- **Style:** PEP8, type hints, docstring ngắn cho mọi hàm công khai. Dùng `ruff`/`black`.
- **Tên:** file/hàm `snake_case`, class `PascalCase`, hằng số `UPPER_CASE`.
- **Cấu hình:** mọi tham số đọc từ `configs/*.yaml`, cấm hard-code số "ma thuật".
- **Tái lập:** mọi thí nghiệm phải cố định `seed` (cấu hình trong `default.yaml`), chạy mỗi kịch bản **≥ 30 lần** với seed khác nhau và báo cáo mean ± std.
- **Tách lớp:** integration điều phối trạng thái environment/UAV/planning/risk. Planning
  được dùng hợp đồng tính toán thuần EnergyModel/WindBudget/budget_reason; không gọi
  UAV hay tăng clock/đọc lịch hazard tương lai. Mutation trạng thái bay thuộc integration/UAV.
- **Không import từ notebooks** vào `src/`.
- **Commit:** `feat:`, `fix:`, `docs:`, `test:`, `exp:` + mô tả ngắn.

---

## 5. Quy trình & luồng dữ liệu

```
configs ─▶ environment ─▶ uav ─▶ mission_controller ◀─▶ risk_model
                                      │
                                      ▼
                          planning (A* / GA / replanner)
                                      │
                                      ▼
                     experiments ─▶ results/ ─▶ docs/report
```

**Vòng lặp mô phỏng (mỗi bước thời gian):**
1. Cập nhật môi trường động (gió, vùng nguy hiểm).
2. Cập nhật trạng thái UAV (vị trí, pin, động cơ, GPS).
3. `risk_model.predict(state)` → Risk Score + level.
4. `trigger` kiểm tra ngưỡng → nếu vượt: cảnh báo + `replanner` chạy từ vị trí hiện tại.
5. UAV bay theo quỹ đạo (cũ hoặc mới), cập nhật coverage, nạn nhân tìm thấy.
6. Ghi log; kết thúc khi hết ô cần quét / hết pin / đã hạ cánh.
### Quy ước sửa lỗi nền mô phỏng

- Event hoạt động trong khoảng [start, end).
  end bị bỏ qua hoặc null nghĩa là không có thời điểm kết thúc.

- move_to() thực hiện một hành động gồm di chuyển và quét.
  Nếu không đủ tổng năng lượng, trả False và giữ nguyên trạng thái.

- scan() gọi riêng khi không đủ năng lượng sẽ phát sinh ValueError;
  không cập nhật pin, thời gian, coverage hoặc phát hiện nạn nhân.

- Thời gian môi trường là đồng hồ mô phỏng chính.
  UAV cập nhật thời gian môi trường sau mỗi pha bay và quét.
  Demo không tự tăng thêm thời gian ngoài các hành động này.

- Gió được lấy tại đầu mỗi bước di chuyển.
  Đây là xấp xỉ rời rạc; sự kiện được cập nhật ở ranh giới hành động.

- A* sử dụng trọng số risk lấy từ cấu hình.
  Đường cuối do GA trả về phải được decode theo cùng cấu hình
  đã dùng khi đánh giá fitness.

- Cache đoạn trong một lần GA dùng snapshot hash grid/risk, geometry và risk_weight;
  không dùng lại đường khi dữ liệu ảnh hưởng thay đổi. Có test invalidation.

- Fitness v3 bỏ bonus P1; test xác nhận P1 chỉ tính một lần qua weighted coverage.
---

### 5.1 Hợp đồng lưu một lần thực nghiệm — bước 3, schema v1

- Bộ lưu `experiments/run_store.py` dùng thư viện chuẩn, nhận dict và không import
  environment/uav/planning/risk; demo chịu trách nhiệm chụp trạng thái.
- Mỗi lần chạy có run_id UTC + UUID, tạo thư mục bằng exist_ok=False để chống ghi đè.
  Gốc lưu đọc từ configs/experiments.yaml, có thể ghi đè bằng --runs-dir.
- Mỗi run bình thường có metadata.json, environment.json, telemetry.csv,
  summary.json và trajectory.png. --out chỉ tạo thêm ảnh tại <out>/<run_id>/.
- metadata ghi schema_version, method=greedy/m1/m2/m3, thời điểm UTC, seed thực dùng,
  cấu hình/scenario đã nạp, source SHA-256, runtime, trạng thái và lý do kết thúc.
  SHA-256 nhận diện source, không thay thế sao lưu source; không giả lập Git commit.
- environment là snapshot trước khi tạo UAV: grid[y][x], priority, weights,
  cell_size_m, base_station, nạn nhân ground truth, thời tiết và lịch sự kiện.
  Ground truth phục vụ phân tích, không đưa vị trí nạn nhân ẩn vào planner.
- CSV ghi khởi tạo, sau từng move_to (bay+quét), hành động bị từ chối và kết thúc;
  gồm đồng hồ, vị trí, pin, năng lượng, quãng đường, coverage, nạn nhân, gió,
  risk môi trường và ID sự kiện bắt đầu/kết thúc/đang hoạt động.
- ID sự kiện là chỉ số từ 0 trong scenario.dynamic_events; hàng CSV ghi lần đầu
  quan sát sau hành động. Mốc bắt đầu thực lấy từ snapshot lịch sự kiện.
- Chưa có AI: risk_prediction_score/level là null trong JSON, ô trống trong CSV;
  không dùng 0 thay dữ liệu thiếu. environment_risk là số mô phỏng riêng biệt.
- Trạng thái: running -> completed / returned_early / failed / not_launched / error / interrupted.
  not_launched: không cất cánh do envelope, flight quantities=0, fitness=null.
  completed chỉ khi quét hết mục tiêu và về trạm; returned_early là về sớm còn thiếu
  coverage. Lỗi Python sau khi mở run giữ dữ liệu từng phần và được raise lại.
- CSV flush sau mỗi hàng; JSON ghi qua file tạm + replace. Kill cứng/mất điện có thể
  để lại running. Không coi run chưa finalize là thành công.
- Summary bình thường có partial=false, chỉ số cuối, covered_cells và found_ids;
  summary lỗi có partial=true và last_telemetry. Run lỗi có thể chưa có ảnh.
- read_run() và scripts/inspect_run.py đọc dữ liệu cũ mà không tạo env/UAV;
  số scalar CSV được trả dạng chuỗi. Reader kiểm tra schema, run_id, step và số hàng.
- Bộ thực thi hiện hỗ trợ greedy/M1/M2/M3; áp dụng hợp đồng protocol v2 ở mục 13. Default scenario
  nay nạp rõ S01 YAML (nhiệt độ 28 C thay vì fallback Weather 30 C); lưu snapshot
  để không nhầm dữ liệu trước/sau thay đổi này.
- Đã kiểm chứng hai lần S01 cùng seed có run_id khác nhưng telemetry giống nhau
  khi bỏ run_id; S03 ghi sự kiện; run lỗi giữ log và được đọc lại.
- Web chỉ đọc có replay/trace luật. Chưa có database, M4 hoặc Risk AI.
  Re-planning bằng luật đã có ở v5; hợp đồng protocol trước giữ làm lịch sử.

## 6. Dataset rủi ro

**Đặc trưng (features):** độ cao, tốc độ gió, nhiệt độ, % pin, tốc độ tụt pin, khoảng cách tới trạm điều khiển, trạng thái động cơ, chất lượng GPS, khoảng cách tới vùng nguy hiểm gần nhất.
**Nhãn:** `Low / Medium / High / Critical` (sinh bằng luật + nhiễu, ghi rõ luật trong `docs/design.md`).
**Mô hình:** Decision Tree (baseline) → Random Forest (dự kiến chọn) → XGBoost (so sánh).
**Metric:** Accuracy, Precision, Recall, F1 (macro), confusion matrix. Chú ý **Recall của lớp Critical** — bỏ sót nguy hiểm tệ hơn báo nhầm.
**Lưu ý:** dataset là mô phỏng; phải nêu rõ hạn chế này trong báo cáo, tránh kết luận như dữ liệu thực.

---

## 7. Kịch bản thực nghiệm

| Mã | Mô tả | Mục đích |
|----|-------|----------|
| S01 | Môi trường tĩnh, không rủi ro | Đối chứng |
| S02 | Gió mạnh tăng dần | Dynamic Risk |
| S03 | Vùng nguy hiểm mới xuất hiện trên đường bay | Dynamic Risk + re-plan |
| S04 | Pin tụt nhanh | Internal Risk |
| S05 | Lỗi động cơ giữa nhiệm vụ | Internal Risk (Critical) |
| S06 | Mất GPS | Internal Risk |
| S07 | Kết hợp nhiều sự cố | Stress test |

**Chỉ số so sánh (cho M1..M4):** Distance, Time, Coverage (có trọng số P1/P2/P3), Energy, Risk, số nạn nhân tìm được, số lần re-plan, thời gian tính toán (latency).

---

## 8. Lộ trình (khớp kế hoạch nghiên cứu)

| Tuần | Việc chính | Module liên quan | Deliverable |
|------|-----------|------------------|-------------|
| 17/08–23/08 | Tổng quan, chốt phạm vi | `docs/` | Đề tài, mục tiêu, sơ đồ tổng quan |
| 24/08–30/08 | Thiết kế bản đồ, cách biểu diễn quỹ đạo | `docs/design.md` | Thiết kế môi trường |
| 31/08–06/09 | Xây môi trường SAR + UAV | `environment/`, `uav/` | UAV di chuyển trên bản đồ |
| 07/09–13/09 | A* + coverage | `planning/astar.py`, `coverage.py` | Baseline M2 |
| 14/09–20/09 | Genetic Algorithm | `planning/ga/` | M3 chạy được |
| 21/09–27/09 | Dataset rủi ro | `risk/dataset_generator.py` | Dataset hoàn chỉnh |
| 28/09–04/10 | Huấn luyện/đánh giá ML | `risk/train.py`, `evaluate.py` | Model chọn được |
| 05/10–11/10 | Tích hợp Risk AI | `integration/` | UAV tự phát cảnh báo |
| 12/10–18/10 | Môi trường động | `environment/dynamic_events.py` | Risk thay đổi theo thời gian |
| 19/10–25/10 | Dynamic Re-planning | `planning/replanner.py` | AI → cảnh báo → đổi quỹ đạo |
| 26/10–01/11 | Thực nghiệm M1–M4 | `experiments/` | Bộ kết quả đầy đủ |
| 02/11–08/11 | Phân tích, dashboard, viết báo cáo | `dashboard/`, `docs/report/` | Demo + báo cáo |
| 09/11–11/11 | Kiểm thử, hoàn thiện, slide | `tests/`, `docs/slides/` | Nộp/bảo vệ 11/11 |

---

## 9. Định nghĩa "Hoàn thành" (Definition of Done)

Một module chỉ được coi là xong khi:
- [ ] Có type hints + docstring, tham số lấy từ `configs/`.
- [ ] Có unit test trong `tests/` và test pass.
- [ ] Có ghi chú trong `docs/design.md` nếu thay đổi thiết kế.
- [ ] Kết quả tái lập được với cùng seed.
- [ ] GA operators: **đã kiểm chứng không sinh đường xuyên vật cản**.
- [ ] Re-plan: **đã kiểm chứng chạy từ vị trí hiện tại, không từ điểm xuất phát**.

---

## 10. Hướng dẫn cho Codex khi làm việc trên project này

1. **Đọc AGENTS.md trước** mỗi phiên làm việc; không tự ý đổi cấu trúc thư mục — nếu cần, đề xuất và cập nhật mục 3.
2. **Làm theo từng giai đoạn** ở mục 8; không viết trước module của tuần sau khi module hiện tại chưa có test.
3. **Mỗi lần viết code:** nêu rõ file nào tạo/sửa, cách chạy, cách test.
4. **Không hard-code tham số**; thêm vào `configs/` và đọc qua `utils/config.py`.
5. **Giữ code đơn giản, dễ giải thích** — đây là đồ án cần bảo vệ, ưu tiên rõ ràng hơn tối ưu hiệu năng cực đoan.
6. **Khi kết quả thực nghiệm không như kỳ vọng** (ví dụ GA+Risk AI không tốt hơn GA), báo cáo trung thực, phân tích nguyên nhân, không chỉnh số liệu cho "đẹp".
7. **Nêu rõ giả định và hạn chế** của mô phỏng (dataset tổng hợp, mô hình năng lượng đơn giản, gió mô hình hóa).
8. **Cuối mỗi buổi:** cập nhật `docs/plan.md` (đã làm / đang làm / vướng mắc).

---

## 11. Lệnh chạy và kiểm chứng hiện tại

```powershell
python -B -m pytest tests -q -p no:cacheprovider
python scripts/run_demo.py --help
python scripts/run_demo.py --method m2 --seed 42
# Smoke: kiểm tra tích hợp, không kết luận hiệu quả nghiên cứu
python scripts/run_all_experiments.py --config configs/experiments_smoke.yaml --methods m1 m2 m3 --seeds 42 43
# Ablation/validation đã đăng ký (cùng pool)
python scripts/run_research.py --config configs/experiments_ablation.yaml --mode validation
python scripts/run_research.py --config configs/experiments_ablation.yaml --mode evaluation
# V5: giới hạn gió và re-plan luật
python scripts/run_demo.py --config configs/experiments_dynamic.yaml --method row_rule --seed 1200 --scenario configs/scenarios/s03_bounded_danger.yaml
python scripts/run_research.py --config configs/experiments_dynamic.yaml --mode evaluation
python scripts/run_research.py --config configs/experiments_dynamic.yaml --mode validation
# Giao diện chỉ đọc kết quả đã lưu
python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501
# Đọc run mới nhất, kể cả thư mục con
$latestRun = Get-ChildItem data/scenarios_output -Filter metadata.json -File -Recurse | Sort-Object LastWriteTime -Descending | Select-Object -First 1
python scripts/inspect_run.py "$($latestRun.DirectoryName)"
```

- CLI --method hỗ trợ greedy/m1/m2/m3/row_order/row_random/row_rule/ga_rule; --planner-seed tách RNG planner khỏi seed môi trường.
- --config nhận YAML ghi đè đệ quy, có thể lặp; cấu hình thực được lưu vào metadata.
- Batch mặc định S01 và số lần từ experiments.repetitions=30; dùng --seeds để chọn
  tập seed nhỏ khi kiểm tra. Cấu hình GA research có thể tốn thời gian; không tự giảm
  population/generations ngoài cấu hình đã công bố.
- --scenarios nhận YAML/snapshot; battery/motor/GPS faults đã hỗ trợ ở v6, xem mục23.
  Vẫn từ chối fault lạ và obstacle/no_fly động; chưa có M4. --runs-dir/--out còn hiệu lực.
- Coverage mục tiêu trên dashboard là coverage thường; weighted coverage báo riêng.
- Kết quả lỗi/returned_early phải giữ nguyên. Exit code 0 chưa có nghĩa hoàn thành nhiệm vụ.

---

## 11b. API đã có (tuần 31/08–06/09) — dùng lại, đừng viết lại

```python
from uav_sar.utils.config import load_config
from uav_sar.environment.sar_env import SAREnvironment
from uav_sar.uav.uav_model import UAV
from uav_sar.planning.coverage import SearchArea

cfg  = load_config("default.yaml", "uav_params.yaml")
env  = SAREnvironment.from_config(cfg, seed=42)   # env.map / env.zones / env.victims
uav  = UAV(env, cfg, seed=42)                     # uav.state, uav.scanned, uav.found_ids
area = SearchArea(env)                            # khu vực cần tìm kiếm

area.remaining_cells(uav.scanned, zone=1)         # ô P1 chưa quét  → đầu vào cho re-plan
area.weighted_coverage(uav.scanned)               # coverage có trọng số P1>P2>P3
env.map.neighbors(x, y)                           # láng giềng hợp lệ (cấm cắt góc vật cản) → dùng cho A*
uav.move_to(x, y) / uav.follow_path(path)         # bay từng ô / theo đường
```

Quy ước: tọa độ `(x, y)`, truy cập mảng `arr[y, x]`; `grid` 0 = trống, 1 = vật cản; `priority` 1/2/3 = P1/P2/P3.
Giả định đã chốt: bản đồ liên thông từ trạm (ô không tới được bị chuyển thành vật cản); nạn nhân ẩn đến khi nằm trong vùng quét; mô hình năng lượng E = P·t có xấp xỉ ảnh hưởng gió; quét tròn theo bán kính cấu hình. Một bước move_to() gồm bay và quét; thời gian môi trường được tăng qua UAV._advance_time().

---

## 12. Trạng thái hiện tại — observed-route AI v2 shadow, 02/11/2026

- [x] 273 test pass, lần cuối132.48s; dashboard regression dùng dữ liệu tạm độc lập.
- [x] Bước7:greedy→M2,30cặp/60evaluation +4pilot, đúng1factor/worldhash;
  Dgiảm380.56m nhưngweightedcoverage giảm24.29pp, không chọn M2 thắng; docs/before_after.md.
- [x] Bước6: app.py cơ bản4chức năng,2run overlay/CSV/runerror; research_app.py giữUIcũ.
  AppTest thựcdata/hash/CSV/health200; docs/dashboard_v1.md.
- [x] Hai lỗi rà soát bước5 đã sửa: variant chứa cấu hình A*, batch lưu selector thực
  và scenario snapshot;6regression fail trước/pass sau. Dữ liệu cũ không viết lại.
- [x] Bước5:8S01demo chung M1/M2/M3/greedy,672rowsaudit; YAML/CLIselector,
  M2zigzag+A* rõ, schema1 giữ; docs/shared_runner.md.
- [x] Bước4 greedy:4demo nhỏ,3completed/1returned_early, repeat42 giốngtelemetry,
  offline trajectory/battery/audit không importUAV; docs/greedy_collection.md.
- [x] Nền v5 WindBudget/fitness stateful/flight envelope/re-plan luật đã có (mục16).
- [x] AI target sampled future exposure15s, packet noise/latency/dropout; feature allowlist.
- [x] Dataset53183 mẫu/120 mission; seed groups train18/validation6/test6; source archive hashes.
- [x] RF chọn trên validation; holdout F1=.5014, Critical19/29. Chưa điều khiển trigger.
- [x] GA dynamic M3/ga_rule,30 seed/scenario,120/120,49006 hàng audit,30 cặp S02 giống nhau.
- [x] S03 risk giảm .015001 -> .003086 nhưng weighted coverage73.52% ->68.97%, fitness tăng.
  Có16repair/8mission, maxCPU43.58ms dưới1s delay; tất cả về cònreserve.
- [x] Transfer RF cố định sangGA:48055 mẫu/30seed, F1=.2931 <persistence .3698,
  Critical0/17. Model/archives không đổi; **không bật M4**.
- [x] Device sensitivity perfect/configured/stress/outage; chỉ mô phỏng packet Python.
- [x] Người dùng chọn chưa cài autopilot; không cài Ubuntu/PX4/Gazebo.
- [x] Web đọc dataset/report/trace và cảnh báo failure transfer.

AI: data/risk_dataset/processed/shadow_20261030T095930_996575Z_bebd3e20/.
GA: data/scenarios_output/research_evaluation_20261030T101549_302773Z_3d67997f/.
Đợt v5 cũ144702, validation144752 và preflight145156 giữ nguyên như lịch sử.
Chi tiết: docs/risk_learning.md và docs/dynamic_planning.md.

### Còn lại / giới hạn phải giữ

- [x] Seed1328 lịch sử chỉ9ô tới được, giữ nguyên toàn bộ cohort cũ. Đã có quality
  gate/generator-v2 và cohort mới1600..1629 đủ30seed/scenario (mục24), không sửa số liệu
  cũ. Chưa kết luận tối ưu distance tại90% cho map đầy đủ: cohort mới không ai đạt90%.
- [ ] Causal route/history features, đa dạng hazard, split theo family và Critical support;
  calibration/stale-observation fallback/shadow online rồi closed-loop M4.
- [x] V6 áp dụng faults pin/motor/GPS; S03/S04 re-plan luật, S05/S06 dừng dẫn đường.
  UAV thật/SITL/INS/hạ cánh khẩn cấp vẫn ngoài phạm vi. Xem mục23.
- [ ] Backup ngoài thiết bị cần đích lưu; source ZIP/dataset hiện lưu cục bộ.

## 13. Đợt tích hợp baseline và thống kê (đăng ký trước khi code)

### Tiên quyết và điều kiện so sánh

- Chi phí một bước gồm bay + quét; chi phí đường về gồm mọi bước và quét.
  Kiểm tra bước tới + đường về + pin dự trữ trước từng bước cho mọi phương pháp.
- Dùng cùng bản đồ/ưu tiên/nạn nhân, seed môi trường/phát hiện, pin, tốc độ,
  footprint, quy tắc quét, giới hạn thời gian (nếu cấu hình) và trạng thái kết thúc.
- Dùng cận trên gió của profile đã công bố để dự trữ, không giả vờ bảo đảm trước
  sự cố động cơ/GPS hoặc thay đổi vật cản chưa mô hình hóa; từ chối scenario faults.
- A* năng lượng dùng h=0; path_cost total dùng cùng chi phí cạnh với tìm kiếm,
  gồm scan. Kiểm chứng bằng Dijkstra trên bản đồ có vật cản/gió/risk.
- Các thay đổi có protocol=budget-safe-baselines-v2, simulator_version v2.
  Giữ nguyên artifact schema v1 và dữ liệu cũ; không gộp tự động protocol v1/v2.

### Thiết kế tối thiểu

- integration/mission_controller.py là bộ thực thi chung, giữ API run_experiment
  hiện có; scripts/run_demo.py chỉ còn CLI. Không sửa dữ liệu các run đã lưu.
- M1: thứ tự waypoint ngẫu nhiên; M2: quét zíc-zắc các ô trống;
  M3: dùng GAPlanner hiện có để chọn và sắp waypoint một lần lúc khởi tạo.
  Tất cả nối bằng A* hình học, bỏ mục tiêu đã quét và dùng cùng kiểm tra đường về.
  M3 chưa phải coverage đầy đủ được bảo đảm; báo cáo plan_exhausted nếu còn thiếu.
- greedy cũ giữ làm mốc phát triển nhưng cũng dùng bộ thực thi/kiểm tra pin mới.
  Dự trữ về trạm là cơ chế chung, không gọi là Risk AI re-planning.
- Ghi planner seed, planning latency, protocol, môi trường/cấu hình vật lý và
  mã phiên bản; trước mắt planner chạy offline, ghi rõ không tiêu tốn thời gian bay.
- experiments/run_scenarios.py và scripts/run_all_experiments.py chạy cùng cấu hình
  trên danh sách method/seed/scenario. Có YAML smoke nhỏ cho kiểm chứng, không dùng
  kết quả smoke để kết luận benchmark hoặc tự động giảm GA mà không lưu cấu hình.
- experiments/compare.py đọc artifact offline, tổng hợp mean/std, tỷ lệ đạt coverage
  và về trạm; chỉ ghép cặp cùng study_group/pair_key, bỏ nhóm trùng có cảnh báo.
  Chỉ số quãng đường tại coverage mục tiêu để null nếu chưa đạt; báo cáo số đạt.
- dashboard/app.py dùng Streamlit, chỉ đọc file, lọc lịch sử, xem ảnh/telemetry,
  tổng hợp và so cặp/tải CSV. Luôn hiển thị nguồn, đơn vị, protocol và cỡ mẫu.
- tests/test_energy_model.py, test_baselines.py, test_compare.py và test_dashboard.py
  bổ sung các bất biến pin/đường về, công bằng môi trường, thống kê và AppTest.
- Cấu trúc mới bổ sung vào mục 3: configs/experiments_smoke.yaml;
  integration/mission_controller.py; experiments/run_scenarios.py, compare.py;
  scripts/run_all_experiments.py; dashboard/app.py và bốn file test trên.
- Trình tự: test năng lượng/A* pass -> tích hợp và test baseline pass -> dashboard.
  Cập nhật docs/design.md, docs/plan.md và README sau kết quả thực tế.

### Bổ sung chính sách dự trữ theo loại gió

- Gió constant với hướng/tốc độ cố định: tính đúng từng cạnh của bước tới và
  đường về theo hướng gió đó, gồm quét. Không ép mọi cạnh thành ngược gió.
- Profile ramp/sine: dùng cận trên gió và ngược gió từng cạnh làm dự trữ bảo thủ;
  chưa dùng dự báo hoàn hảo tương lai. Ghi return_cost_policy trong metadata.


## 14. Chốt fitness và nghiên cứu M3 — đăng ký trước thực nghiệm

- Protocol mới budget-executed-fitness-v3; dữ liệu cũ giữ nguyên, không gộp v2/v3.
- Fitness F = 0.20*D_n + 0.10*T_n + 0.10*E_n + 0.15*R_n + 0.45*(1-C_w) + penalty.
  Trọng số là lựa chọn thiết kế ưu tiên SAR, không tuyên bố tối ưu từ dữ liệu thực.
- D_n=D/(D+D_ref), T_n=T/(T+T_ref), E_n=E/E_usable,
  E_usable=capacity*(1-reserve). D_ref=5000 m, T_ref=1200 s cố định cho đợt này.
  Không chặn D/T tại 1 gây mất thứ tự; mean risk theo các vị trí đường thực thi,
  gồm khởi tạo và các bước bay, có đường về. Không có bonus P1 thứ hai.
- Chấm bằng mô phỏng ngân sách trên waypoint, bỏ goal đã quét, cùng A* nối đoạn,
  cây đường về, bay+quét và kiểm tra bước tới+về+dự trữ như controller. Với S01,
  phải có test dự đoán score/path/energy/coverage khớp thực thi. Không lấy coverage
  của toàn tour vượt pin để chấm. Penalty lớn dành cho đường không khả thi.
- Nghiên cứu chính S01; M3 tĩnh dùng thời tiết ban đầu, chưa dự báo động, chưa có AI.
- Ba ý tưởng waypoint: random phân tầng; greedy marginal-coverage/cost;
  đầu-cuối các đoạn ô trống theo hàng. Chọn row_endpoints cho đợt đầu để rõ ràng.
- Fixed pool row_endpoints: mỗi chromosome là hoán vị toàn tập, OX/PMX đúng giả định;
  có một cá thể khởi tạo từ thứ tự quét hàng, các cá thể còn lại hoán vị ngẫu nhiên.
  Mutation swap/insert/reverse, repair giữ đầy đủ pool. Số điểm theo bản đồ, không ép 12.
- Cache đoạn chỉ tồn tại trong một lần GA; key có hash grid/risk, cờ geometry và risk_weight,
  được truyền qua copy/crossover/repair. Test thay risk/grid phải làm mất hiệu lực cache.
- Cấu hình research đăng ký: map mặc định 40x40, pin mặc định, GA population=80,
  generations<=150, early-stop 30; không giảm ngầm để chạy nhanh. Profile research khác smoke.
- Pilot chỉ seed 9000/9001 để kiểm tra correctness/runtime; không chọn tham số theo
  kết quả evaluation. Freeze config/source trước đánh giá seed 1000..1029.
- Chạy M1/M2/M3 trên cùng 30 seed S01 (90 run), giữ lỗi và không thay seed xấu.
  Báo mean/std, tỷ lệ về, coverage thường/weighted, energy/latency, fitness và paired deltas.
  Chỉ số chính: weighted coverage; distance tại coverage thường 90% báo cùng tỷ lệ đạt.
  Không kết luận GA thắng chỉ vì ít quãng đường hoặc vì tối ưu đúng trọng số tự chọn.
- File bổ sung mục 3: configs/experiments_research.yaml, docs/research_protocol.md,
  scripts/run_research.py, tests/test_research_fitness.py và tests/test_research_runner.py. Waypoint helper nằm trong coverage.py.
- configs/fitness_weights.yaml là công thức đã chốt; summary thêm objective_components
  cho mọi phương pháp, planner_info lưu predicted_components của M3 để đối chứng.
- Giữ API FitnessEvaluator.evaluate(), evaluate_population(), GAPlanner.plan() và artifact
  schema v1; thay đổi định nghĩa fitness phải được gắn version và ghi rõ trong tài liệu.

### Nguồn lực trước evaluation

Pilot M3 seed 9000/9001 hoàn tất, latency khoảng 56.04/44.08 s với cấu hình đầy đủ.
Đăng ký evaluation dùng 4 process trên máy 16 CPU logic, không giảm GA/map.
Mỗi case có thư mục riêng, chạy độc lập, checkpoint sau mọi kết quả; lỗi vẫn giữ.
workers_effective ghi trong config/metadata và study_group để không trộn timing
khác điều kiện. Latency batch là wall time dưới tải đồng thời, không coi là số đo
CPU cô lập hoặc so thẳng với pilot tuần tự. Thêm tests/test_research_runner.py.


## 15. Ablation cùng waypoint và kiểm chứng động — đăng ký trước code

- Giữ dữ liệu và source snapshot v3 tại results/source_snapshots/source_<sha256>.zip.
  Đây là bản sao cục bộ hỗ trợ tái lập, không thay thế backup sang ổ khác.
- Protocol mới shared-waypoints-dynamic-audit-v4; fitness v3 và vật lý bay giữ nguyên.
- Thêm row_order và row_random: cùng row_endpoints lọc đúng các ô chưa quét lúc đầu,
  bỏ base, như M3. Chỉ khác thứ tự; M1/M2 cũ giữ nguyên định nghĩa. Lưu pool/hash/order
  trong planner_info để chứng minh mỗi seed có cùng pool cho ba phương pháp.
- S01 ablation: GA 80x150, map 40x40, seed evaluation 1100..1129, 4 process, 90 run.
  Primary weighted coverage, paired M3-row_order/row_random; giữ lỗi, không đổi seed.
  Đây là so sánh ba policy cùng pool; GA có nhiều đánh giá và warm start, chưa là
  đối chứng cùng ngân sách tính toán hoặc tách riêng đóng góp khởi tạo quần thể.
- Kiểm chứng S02/S03: seed development 9002/9003, ba phương pháp, 12 run đầy đủ.
  Profile validation, không gộp thống kê với research hoặc coi n=2 là bằng chứng hiệu quả.
- Chưa có M4/re-plan/AI. M3 chỉ dùng snapshot ban đầu, không biết lịch sự kiện tương lai;
  dự đoán tĩnh khác thực thi động phải được báo, không tuyên bố forecast chính xác.
- Sửa trước kiểm chứng: risk chỉ trên ô trống; on_path dùng đúng đĩa tròn;
  Weather/đồng hồ kiểm tra hữu hạn/không âm; reset giữ cấu hình scenario và reset event.
- Quy ước gió giữ theo toán hiện có: góc FROM trong tọa độ lưới, 0=+x, 90=+y;
  y tăng xuống, không gọi 90 độ là Bắc. Mũi tên gió thực hướng ngược vector FROM.
- Trực quan hóa offline từ environment.json + telemetry.csv, slider từng bước;
  dựng coverage, risk và vị trí đúng thời điểm đã ghi, không chạy lại UAV/ML.
  Replay risk phải theo phiên bản: v1-v3 tô cả obstacle theo hành vi lịch sử;
  v4 chỉ free cells. Đây là ground truth mô phỏng, không phải quan sát onboard.
- Replay đặt trong visualization/replay.py, consumer có thể dùng DynamicEvents/GridMap
  để dựng snapshot đã lưu, không điều khiển UAV. Dashboard cũ thiếu snapshot được báo rõ.
- File mới mục 3: configs/experiments_ablation.yaml, visualization/replay.py,
  tests/test_ablation_dynamic.py, tests/test_replay.py, docs/dynamic_validation.md.
  Sửa mission_controller, run_research, run_store (source snapshot), environment và dashboard;
  CLI tự nhận method mới từ METHODS. Giữ schema artifact v1, bổ sung field tương thích.
- Runner ghi source_snapshot.zip cùng manifest; không sửa source/config trong cohort.
- Điều kiện trước tuyên bố kiểm chứng động: test thời điểm start/end/null, vùng chồng lấp,
  risk không tích lũy, gió ramp/sine, reset; telemetry đồng hồ/pin/energy/actionnhất quán,
  đối chiếu replay risk/coverage với dữ liệu ghi. Không suy ra an toàn UAV thật.


### Kiểm chứng đã xong ở bước 15

- 160 test pass; validation 12/12 (S02/S03, seed 9002/9003), 2.032 hàng được audit.
- AppTest replay bước 11/24 S03/M3 seed 9002 không exception; ảnh event_1 đã xem.
- S02 predictor tĩnh khác thực thi theo envelope; S03 risk tăng nhưng không re-plan.
- Hướng dẫn/tiên quyết và bằng chứng tại docs/dynamic_validation.md.
- S01 ablation 30 seed 1100..1129 hoàn tất 90/90; kết quả/audit tại mục 12 và docs/dynamic_validation.md.


## 16. Ngân sách động, giới hạn gió và re-plan bằng luật — đăng ký trước code

- Người dùng chưa chọn UAV thực, đồng ý dùng mô phỏng tham chiếu. Giới hạn gió mới
  là giả định mô phỏng: max_wind=4 m/s, thấp hơn speed=5 m/s; không chứng nhận UAV thật.
- Protocol v5: shared-wind-budget-rule-replan-v5. Giữ weights/formula hậu kiểm;
  định nghĩa rollout có gió biến thiên chuyển thành worst-case ngân sách, không gọi
  là dự báo thời tiết chính xác. Constant wind vẫn tính đúng từng hướng.
- uav/mission_budget.py dùng chung WindBudget và kiểm tra bước tới + về + dự trữ +
  deadline cho controller/FitnessEvaluator. Wind envelope là thông tin công bố cho
  mọi phương pháp; không đọc lịch danger zone tương lai để lập kế hoạch.
- Rollout worst-case tiêu hao cận trên gió từng cạnh, cùng chính sách reserve với
  controller. Component thực sau nhiệm vụ vẫn dùng năng lượng/risk đã đo. Báo rõ
  estimate_kind, không dùng predicted F như số đo động. Không hứa coverage lower bound
  khi có trigger, thay risk, sửa đường hoặc dừng ngoài dự báo.
- Fitness có thể nhận mission_state/scanned để tính tiếp từ vị trí/pin/thời gian,
  distance/energy và coverage đã có; không nạp lại pin hay quét lại từ base khi re-plan.
- Giới hạn gió chỉ bật khi có flight_limits trong profile mới; cấu hình cũ là mô hình
  legacy không có kiểm chứng flight envelope. Với profile mới: từ chối cất cánh nếu
  envelope vượt max_wind; status=not_launched, coverage/flight energy/distance bằng 0.
  Runtime nếu gió vượt bound/limit: từ chối bước, ghi thất bại, không giả vờ đã hạ cánh.
- Chọn ga_rule: GA offline ban đầu, A* sửa đường online. row_rule dùng quét hàng ban
  đầu để đối chứng rẻ và tách tác động re-plan. Không gọi phương pháp này là M4/AI.
- Trigger risk hiện tại >= High trên đoạn còn lại, cooldown cấu hình, Critical ưu tiên
  về trạm. Chỉ truy cập snapshot risk hiện tại (giả định quan sát hoàn hảo toàn map),
  không biết hazard tương lai. A* risk-weighted, không biến danger zone thành vật cản thật.
- Sửa đường từ state.pos, chỉ chọn waypoint chưa quét, giữ state pin/scanned/found_ids;
  kiểm tra reserve từng bước và đường về. Nếu đường sửa không đủ ngân sách, về bằng
  đường hình học đã dự trữ và báo risk fallback, không tuyên bố luôn tránh được hazard.
- Thời gian chờ sửa đường: hover 1 s cấu hình, cập nhật môi trường và năng lượng,
  không quét thêm; latency CPU đo riêng, đây là mô hình delay, chưa chứng minh realtime.
- replan_events lưu trigger/time/position/battery/coverage trước-sau/delay/route/CPU;
  summary và dashboard/compare có replan_count, risk thực, trường not_launched riêng.
  Schema CSV v1 giữ nguyên; hover/replan dùng action mới, JSON thêm field tương thích.
- Cấu trúc thêm mục 3: uav/mission_budget.py, integration/trigger.py,
  planning/replanner.py, configs/experiments_dynamic.yaml,
  configs/scenarios/s02_bounded_wind.yaml, s03_bounded_danger.yaml,
  tests/test_dynamic_planning.py, docs/dynamic_planning.md.
- Kiểm chứng: shared budget equivalence, reserve/wind bound, rollout từ state hiện tại,
  hover, start/end trong delay, trigger/cooldown/Critical, cache/routing, giữ coverage,
  preflight rejection S02/S03 cũ. Không chỉnh artifact v4.
- Nghiên cứu cơ chế nhanh: row_order/row_rule, S02_BOUND/S03_BOUND, 30 seed mới
  1200..1229, giữ map40x40. Validation GA/M3/ga_rule dùng seed riêng 9100/9101;
  GA giữ 80x150. Không coi validation nhỏ là bằng chứng hiệu quả GA động.
- Sau khi test và validation có bằng chứng mới tích hợp ML/AI; benchmark GA động
  >=30 seed/scenario còn là mốc riêng nếu chưa chạy. Backup ngoài máy cần đích lưu,
  không tự upload dataset lên dịch vụ ngoài.


### Sửa đối chứng âm phát hiện trong đợt v5 đầu

Đợt research_evaluation_20261028T143847_872353Z_27bfe2c7 giữ nguyên làm dữ liệu
chẩn đoán: S02_BOUND có coverage khác do A* chọn tie đường về, dù risk=0.
Sửa quy tắc: giữ nguyên geometric home tree khi không có risk trên đường về;
chỉ tìm đường về risk-weighted nếu đường cũ có risk. Thêm test replay toàn telemetry
S02_BOUND seed1200 của row_order/row_rule phải giống nhau khi bỏ run_id.
Sau fix chạy lại cùng 1200..1229, cùng scenario/params; không chọn seed hoặc tune
để tăng kết quả. Cohort mới/source hash khác, ghi rõ cohort đầu chưa đủ đối chứng âm.


### Hoàn tất bước 16

174 test pass; research cuối 120/120, GA validation 8/8 và bốn not_launched.
Đợt tie đường về giữ riêng; cohort cuối cùng seed/params sau fix có đối chứng âm đúng.
Luật giảm risk nhưng giảm coverage/tăng scalar fitness; báo trung thực, không tune.
Repair CPU max 31.33 ms dưới delay mô phỏng 1 s, chưa chứng nhận realtime.
Chi tiết ở mục12 và docs/dynamic_planning.md. ML/M4 và benchmark GA động30 seed còn thiếu.


## 17. AI shadow, mission-group split and GA dynamic benchmark — 30/10/2026

- Target v1: maximum environment risk sampled on the executed trajectory in (t,t+15s],
  classified Low <.30, Medium <.55, High <.80, Critical otherwise. This is a
  policy-conditional retrospective label, not collision probability or counterfactual
  safety of a candidate route. Right-censored tail rows are excluded, never labeled Low.
- Inputs: delayed/noisy current local risk, wind, temperature, battery ratio, battery
  drain rate and distance to base. No event schedule, future coordinates/risk, victim
  truth, method, seed, mission ID, target, or entire-map maximum as model features.
- Software observation-device simulator only: configurable latency/noise/dropout,
  last-value hold and explicit age/missing flags. Not PX4/ArduPilot SITL or hardware.
- Generate immutable dataset from finalized launched v5 archives; retain source artifact
  hashes and group ALL methods/scenarios with the same environment seed into one split.
  Fixed split seed, 60/20/20 grouped train/validation/test; no row-wise random split.
- Fit train only; compare persistence, decision tree and random forest. Select by
  validation macro F1, report test once with class support, Critical recall/false alarm,
  Brier score, latency, group bootstrap uncertainty and per-scenario metrics. Missing
  classes remain explicit. Labels are simulation ground truth, not human safety labels.
- Shadow replay writes separate predictions, never modifies mission telemetry or trigger.
  No M4 promotion based on these exploratory archives. Dedicated held-out scenario,
  operational gates and a prospective AI-versus-rule trial required before M4 claims.
- GA dynamic benchmark: existing v5 physics/budget, M3 vs ga_rule, 30 new paired seeds
  1300..1329 per S02_BOUND/S03_BOUND, 120 runs, workers=4, GA80x150/early-stop30.
  Freeze source/config first, keep failures, no seed replacement or tuning on test.
- Added files: configs/risk_learning.yaml, configs/experiments_ga_dynamic.yaml,
  risk/features.py,dataset_generator.py,train.py,evaluate.py,risk_model.py;
  scripts/run_risk_learning.py; tests/test_risk_learning.py; docs/risk_learning.md.
  Observation-device adapter is added to existing uav/sensors.py.
- Physical UAV validation requires a selected airframe, manufacturer specifications,
  calibration and autopilot/simulator integration. Reference simulation is authorized;
  no claim that a real UAV or M4 has been validated.


### Trạng thái bước17 ban đầu

182 test pass (30/10/2026). AI shadow dataset53183 mẫu/120 mission, grouped18/6/6.
RF test F1=.5014, Critical recall19/29; M4 không bật vì bỏ sót10 Critical.
Cohort AI: data/risk_dataset/processed/shadow_20261030T095930_996575Z_bebd3e20/.
Benchmark GA động120 mission đang chạy, cohort research_evaluation_20261030T101549_302773Z_3d67997f;
chưa đánh dấu hoàn tất trước report/audit. Dashboard có AI shadow chỉ đọc.
SITL thực chưa triển khai; ObservationDevice chỉ là mô phỏng packet phần mềm.


### Người dùng chốt mô phỏng thiết bị Python

Ngày30/10 người dùng chọn tiếp tục Python, chưa cài autopilot. Không cài Ubuntu/PX4.
Đánh giá observation-device với model cố định trên cùng holdout: perfect (delay0,
noise0,loss0), configured (delay1s,loss2%,noise như YAML), stress (delay3s,loss10%,
risk_std.08,battery_std.005), outage(loss100%). Đây là phân tích độ nhạy thiết bị,
không tune hoặc train lại trên test, không phải thêm benchmark độc lập.


Đăng ký trước kết quả GA: đánh giá RF cố định trên cohort GA seed1300..1329 sau
khi120 run hoàn tất; không fit/tune, lưu transfer shadow riêng, báo missing support.
Đây là policy/seed transfer trong cùng hai scenario, chưa holdout họ hazard mới.


### Hoàn tất bước17

Benchmark120/120 và AI transfer đã xong, không còn cohort đang chạy.
182test pass; RF không chuyển tốt sang GA (Critical0/17), nên M4 vẫn tắt.
Phát hiện seed1328 chỉ9ô nhưng giữ nguyên dữ liệu, không thay seed. Đối chứng S02
đủ30cặp giốngtelemetry; S03 risk/coverage tradeoff phải báo đồng thời.
Kết quả/giới hạn và bước kế tiếp tại docs/risk_learning.md; người dùng chọn Python,
không cài autopilot. Không tuyên bố đã kiểm chứng UAV thật.


## 18. Bước 4 — Thu dữ liệu greedy và dựng đồ thị offline, 31/10/2026

- Phạm vi người dùng chốt: greedy development baseline, không gắn nhãn M2; chỉ vài
  seed kiểm tra dữ liệu, chưa benchmark hàng trăm mission hoặc đổi bộ sinh map/AI.
- Tái sử dụng RunStore/controller/replay; giữ schema v1, artifact cũ bất biến.
- Bổ sung experiments/metrics.py: đối chiếu dữ liệu đã lưu, tổng distance/energy
  từng phase gồm return, kiểm tra summary/row cuối, đồng hồ/pin và return thật.
- Bổ sung plot_battery trong visualization/replay.py và --export-dir của
  scripts/inspect_run.py: xuất lại trajectory.png, battery.png, audit.json từ
  artifact, không tạo UAV hoặc chạy lại mô phỏng; export directory phải mới.
- Khi hành động bị từ chối do năng lượng, ghi lý do search/return_insufficient_energy
  thay vì gán pin0 hoặc báo chung hoàn thành. Không thay physical budget hay greedy.
- Unit tests tái hiện hoàn thành/về sớm/không có đường/không đủ pin về/lỗi Python;
  fault injection chỉ là test chẩn đoán, không tuyên bố mô phỏng S04-S06 đã có.
- Seed demo42/43 S01 với configs/experiments_smoke.yaml, cùng seed42 chạy lại;
  thêm một ca returned_early bằng time budget cấu hình ngắn. Profile development,
  không dùng n nhỏ để kết luận chất lượng thuật toán. Không lọc seed sau nhìn kết quả.
- File mới: src/uav_sar/experiments/metrics.py, tests/test_greedy_recording.py,
  configs/experiments_greedy_early.yaml, docs/greedy_collection.md. Mọi thay đổi
  thiết kế và tiến độ sẽ ghi docs/design.md, docs/plan.md sau kiểm chứng.


### Hoàn tất bước4 người dùng chốt

4/4 greedy development demo đọc lại và export offline thành công. Source/artifact
hashes không đổi, đủchặngvề và summary khớp.187testpass,5testgreedy mới. Lỗi energy
return tái hiện trước/sau sửa reason; path/energy/Python fault là test injection,
không giả dữ liệu mission thất bại cho đẹp bộ kết quả. Xem docs/greedy_collection.md.


## 19. Bước5 — Cùng bộ chạy cho M1/M2/M3/greedy,31/10/2026

- Tái sử dụng experiments/run_scenarios.py và integration/mission_controller.py,
  không tạo vòng mô phỏng riêng. Mọi method dùng UAV.move_to (bay+quét), cùng
  EnergyModel/WindBudget, next+return+reserve/deadline và cùng metrics/schema v1.
- M1: shuffle một lần danh sách ô chưa quét ban đầu bằng planner seed, A* nối mục
  tiêu, bỏ mục tiêu đã covered khi thực thi; không gọi random_plan legacy tự điều khiển UAV.
- M2: lawnmower_order trên tất cả ô trống, hàngy chẵn x tăng, hàngy lẻ x giảm;
  bỏ mục tiêu đã scanned, A* nối từng điểm và đường về. Không chỉ gọi A* rồi gọi làM2.
- M3: giữ GA hiện có. Profile bước5 chọn row_endpoints, GA sắp waypoint + A*;
  không hứa phủ toàn bản đồ hoặc tối ưu toàn cục. Greedy giữ ratio BFS hops/priority
  để chọn goal, A* thực thi; là mốc phụ, không gắn nhãnM2.
- CLI --method/--methods ưu tiên hơn experiments.method/methods YAML. Khi không
  khai báo vẫn giữ mặc định demo=greedy, batch=m1/m2/m3. Batch có thể lấy seeds và
  scenarios từ YAML; API cũ run_batch với danh sách method tường minh vẫn hoạt động.
- Lưu method thực trong config/metadata; M1/M2 planner_info thêm thứ tự waypoint và
  chính sách để audit. JSON thêm field tương thích, CSV header/schema v1 giữ nguyên.
- File mới: configs/experiments_baselines.yaml, tests/test_shared_runner.py,
  docs/shared_runner.md. Sửa run_scenarios.py, mission_controller.py,
  scripts/run_demo.py và run_all_experiments.py; không đổi cấu trúc mô phỏng.
- Chạy S01 seed42/43 x4method =8run smoke10x10, GA8x4 công bố rõ, không benchmark.
  Test cùng snapshot/initial state/schema, chi phí mỗi bước/return, metrics và từ chối
  faults chưa hỗ trợ. Không mở rộng S04-S06 hoặc bật M4 trong bước này.


### Hoàn tất bước5

201testpass/21focused;8S01demo từYAML,7completed/1returned_early. Cùng environment,
initialstate/budget/metrics/schema. M3seed42 coverage97.78%/plan_exhausted giữ nguyên;
không tuyên bố ngắn hơn là tốt hơn. Greedy42/43 khớp bước4. S04-S06 vẫn từ chối,
chưa mở rộng sự cố hoặc bật M4. Chi tiết docs/shared_runner.md.


## 20. Sửa hai lỗi rà soát bước5 — đăng ký trước code,31/10/2026

- planner_config của mọi method phải chứa path_planning thực tế trước khi hash
  planner_signature. Khác trọng số A* là khác variant; giữ cùng study/pair khi
  môi trường giống nhau để so cặp, không đổi đường bay, physics hoặc fitness.
- run_batch lưu experiments.methods/seeds/scenarios thực thi sau override; scenarios
  là snapshot dict đầy đủ, không để đường dẫn YAML mặc định bị hiểu là đã chạy.
  experiments.configured_batch giữ riêng các selector khai báo trong cấu hình trước
  override. Không mutate cấu hình caller, không sửa metadata/ID của run cũ.
- run_all_experiments chấp nhận experiments.scenarios là danh sách đường dẫn YAML
  hoặc snapshot mapping, để config thực thi đã lưu có thể chạy lại mà không cần
  file scenario gốc. Các cấu hình đường dẫn cũ vẫn được hỗ trợ.
- Chỉ sửa mission_controller.py, run_scenarios.py, run_all_experiments.py và thêm
  regression vào tests/test_shared_runner.py. CSV/schema v1 giữ nguyên, JSON thêm
  configured_batch tương thích. Không đổi phạm vi phương pháp, map hoặc RiskAI.
- Test tái hiện phải fail trước/pass sau: risk_weight0/20 không chung variant cho
  M1/M2/greedy; CLI seed/scenario override lưu đúng; config snapshot chạy lại được
  khi YAML scenario gốc không còn. Sau đó chạy hồi quy và cập nhật tài liệu/tiến độ.


### Hoàn tất sửa hai lỗi rà soát bước5

6regression fail trước/pass sau,31focused và207fulltests pass (58.13s). Đợt validation
shared_runner_fix_validation_20261031T025804_753449Z_6d8513a0 có2variant A* riêng,
seed99/scenario thực lưu đúng và1replay snapshot giống telemetry. Source ZIP/hash khớp.
Các run cũ giữ metadata/signature gốc; bản sửa áp dụng khi tạo run mới, không sửa hồi tố
artifact. Hướng dẫn cấu hình thực thi và legacy ở docs/shared_runner.md.


## 21. Bước6 — Web Streamlit cơ bản chỉ đọc,31/10/2026

- dashboard/app.py là bản cơ bản: lịch sử/lọc, chi tiết đường bay-pin-coverage,
  so sánh hai run cụ thể và tải CSV theo dữ liệu đang xem. Không có nút chạy mô
  phỏng/batch, tài khoản, cloud hoặc database. Chỉ đọc RunStore artifacts.
- Giữ nguyên giao diện nghiên cứu/AI hiện có bằng entrypoint dashboard/research_app.py
  trước khi thay màn hình chính; không xóa mô hình, dữ liệu hoặc công cụ nghiên cứu.
- Lịch sử mặc định gồm mọi nhóm/method/status, có lọc scenario/method/status/seed;
  run error/interrupted/running vẫn thấy. Archive hỏng có thông báo riêng, không
  biến thành mission thành công. Cache catalog trong RAM; nút Đọc lại làm mới.
- Chi tiết có status/reason rõ, telemetry từng phần của run lỗi, biểu đồ pin/coverage,
  ảnh đường bay lưu sẵn hoặc dựng offline nếu thiếu ảnh; không import controller/UAV.
- So hai run A/B bất kỳ trong kết quả lọc, delta=B-A; partial/missing không gán0.
  Chỉ chồng đường khi cùng grid/base/cell size; khác pair/study ghi cảnh báo so sánh
  mô tả, không coi là đối chứng thống kê. Đường bay lấy các move_scan thành công,
  phân biệt A/B và chặng về; không dùng planned path thay đường thực thi.
- CSV export: đúng lịch sử đã lọc, telemetry run đang chọn, bảng chênh lệch và
  telemetry của hai run A/B. Không ghi lại các artifact nguồn.
- Sửa experiments/compare.py (delta hai run), visualization/replay.py (overlay),
  dashboard/app.py và tests/test_dashboard.py; thêm tests/test_run_comparison.py,
  docs/dashboard_v1.md. Cấu trúc mục3 bổ sung dashboard/research_app.py.
- Kiểm chứng AppTest với run thành công/lỗi/partial/hỏng, khác geometry, CSV đúng
  selection; chặn import UAV/controller để chứng minh web không cần mô phỏng sống.
  Chạy web local/health và kiểm tra trên dữ liệu thật đã lưu, không sinh thêm benchmark.


### Hoàn tất bước6

220testpass,19focused và6overlay sau chỉnhlegend. Web cơ bản đọc archive khi không
có mô phỏng; import blocker và hash input đã kiểm chứng.4CSV đúng filter/selection,
2run overlay chỉ cùnggeometry, lỗi/partial hiển thịreason. ResearchUI cũ giữ nguyên
byte tại research_app.py; source data không sửa. Fixtureerror chỉkiểmthử, nằmresults
ngoài dataset. Hướng dẫn/bằng chứng tại docs/dashboard_v1.md.


## 22. Bước7 — Thí nghiệm trước/sau có kiểm soát,31/10/2026

- Đợt đầu chỉ đổi search_policy: before=greedy, after=m2 (zigzag allfree +A*).
  Cùng source snapshot, physics/UAV/map/victims/S01/weather/events/budget/fitness.
  before_version.json/after_version.json ghi hai định nghĩa policy/config, không
  giả lập hai Git commit. Không đổi map generator, GA, mutation hoặc fitness weights.
- Evaluation S01 map40x40,30 cặp seed1500..1529,60run;4workers. Pilot9500/9501
  tách biệt,2policy,4run, chỉ kiểm tra correctness/runtime; không tune sau pilot.
- Planner seed namespace dùng offset100000:101500..101529 cho evaluation. Metadata
  giữ seeds.planner theo RNG thực dùng, thêm seeds.planner_requested và planner_rng_used.
  Greedy/M2 xác định nên planner=null, planner_rng_used=false; không nói seed có tác động.
- Khóa manifest/source/config trước chạy. Kiểm tra môi trường/priority/victims/weather/
  event schedule và state đầu bằng hash; mỗi cặp giống hệt, không nhìn vị trí nạn nhân
  ẩn để chọn goal. Giữ mọi failure/returned_early, không thay seed hoặc ghi đè cohort cũ.
- Mapfreefraction<.5 chỉ là cờ diagnostic đã đăng ký, không lọc khỏi primary30cặp;
  báo diện tích tới được/degenerate vì generator hiện có thể cô lập base. Không thay
  generator giữa hai nhánh hoặc tuyên bố là map mới có quality gate.
- Primary weightedcoverage; báo ordinarycoverage, totaldistance/time/energy gồm return,
  status/launch/completion và tỷ lệ đạt vềbase cònreserve trên toàn bộ case đã đăng ký.
  Distance tại coverage90% chỉ có khi đạt, báo số cặp; không coi tour dừng sớm là thắng.
- Paired deltas candidate-before với mean/sampleSD và bootstrap95% theo environment
  pair,2000resamples/seed20261031. DescriptiveCI chỉ trong phân bố mô phỏng này,
  không xác suất tai nạn hay chứng nhận bay thật. Phân tích tradeoff, kể cả after kém hơn.
- Tái dùng scripts/run_research.py, run_case và paired_differences; thêm tùy chọn
  pilot_methods và planner_seed_offset với defaultlegacy không đổi, paired rawD/T.
- File mới configs/experiments_before_after.yaml, experiments/controlled.py,
  tests/test_controlled_experiment.py, docs/before_after.md. Update controller metadata,
  run_scenarios.run_case optionalplanner_seed và runner, không thêm framework/batch web.
- Sau test/pilot pass chạy đủ60evaluation, audit dữ liệu + paired before/after và
  cập nhật AGENTS/plan/design/README, không kết luận chỉ từ đường ngắn hơn.


### Hoàn tất bước7

Pilot4/4 vàevaluation60/60 với30world độc lập,30cặp cùngsnapshot/config/state,
seednamespace tách, hai versionJSON/sourceZIP/hash.230testpass,28.805rows audit,
all60returned_early nhưng vềbase đủreserve; không ai đạt90%. M2weightedcoverage
59.27%→34.98% so vớigreedy, D5791.26→5410.71m, E63.89785→63.90794Wh.
Không gọi đườngngắn là cải thiện nhiệm vụ. Posthocquéttrùng chỉ gợi ýđợt mới,
không tune/bỏseed. Có biểu đồ,CSV/CI/report vàwebproof; docs/before_after.md.


## 23. Step 8 — internal faults and current-state rule decisions (registered 31/10/2026)

- Implement S03 danger and S04 battery first, then conservative S05 motor/S06 GPS stops.
- InternalFaults in uav/sensors.py validates the declared schedule; only this sensor
  layer reads fault times. Apply once at initialization and after each atomic
  move+scan, standalone scan or hover. Report scheduled vs observed times separately.
- Battery drain_factor >= 1 multiplies flight/scan/hover Wh, not speed/time/capacity.
  The same EnergyModel factor prices current-state return and next-step reserve.
  No fictitious instantaneous capacity reset or negative battery.
- Rule methods request return on newly observed battery degradation; re-plan from
  current position with remaining Wh and existing scanned mask, never restart GA.
- Motor failure or GPS below configured navigation threshold stops further flight;
  failed at current cell is not a crash simulation, landing or guaranteed recovery.
  GPS is a linear quality proxy, not an inertial navigation/dynamics model.
- Base is the only declared landing site. Price the concrete current-state route,
  distinguish reserve-feasible, energy-only emergency return and unreachable return.
  Recheck faults during return and after planning hover; no oracle schedule lookup.
- Preserve schema-v1 CSV and historical runs. Add decision_trace.json, atomically
  flushed on each observed fault/decision/outcome; summary retains fault_events and
  replan events/attempts. Trace records current pose, battery, coverage hash, cause,
  candidate route/cost, CPU latency and modeled waiting time. Non-ML, not M4.
- New configs/experiments_faults.yaml, docs/rule_replanning.md and
  tests/test_internal_faults.py; existing S04/S05/S06 semantics documented accurately.
- Verify regression tests, causal boundary activation, actual multiplied costs,
  position/coverage preservation, failed return, faults during hover/return and
  offline trace reconstruction. Small demos are validation, not a 30-seed benchmark.


### Step 8 verification and limits

Final cohort: data/scenarios_output/rule_faults_validation_20261031_v6_final/.
8/8 validation, 1306 telemetry rows independently checked; source/ZIP hashes match.
S03/S04 four returned_early with reserve; S05/S06 four failed navigation stops.
13 accepted replans, max observed Python repair wall latency 39.28 ms; modeled
wait remains configured1s where affordable. No real-time hardware guarantee.
Before/after state hashes and route origins prove no reset to base or coverage loss.
A Python plot/export exception preserves a partial error trace/summary; no premature
successful mission_outcome. Base return and return-with-reserve are separate fields.
Reader/CSV schema1 unchanged, new decision_trace.json plus optional summary fields.
Return unaffordability is conditional on the two declared candidate routes, not a
proof of globally energy-optimal reachability. No autonomous motor/GPS recovery.
AppTest reads all4scenarios/8runs, no exceptions/simulator import/artifact mutation.
Tests final result is recorded in docs/plan.md and cohort verification.json.
Docs and runnable commands: docs/rule_replanning.md. New30-seed evaluation registered
but not executed in Step8; prior benchmarks and AI shadow results remain unchanged.

Final full regression:252passed in121.98s; cohort verification.json records the actual checks.


## 24. Map quality and S03/S04 paired fault benchmark — preregistered 01/11/2026

- Complete the next pending item only: opt-in connected-quality-v2 map generation,
  then S03_BOUND/S04 row_order vs row_rule with 30 paired seeds1600..1629 per scenario.
  No AI/M4, new fitness, return-routing optimization or hardware integration.
- Legacy generator remains default and byte-reproducible. New configuration
  configs/experiments_faults_quality.yaml copies the frozen v6 fault settings and
  changes only generator/profile definition; do not overwrite old configs/cohorts.
- Quality gate fixed before pilot/evaluation: free cells reachable from base at
  least50% of all map cells after connectivity pruning. Up to32 map candidates
  per mission seed from the same seeded RNG stream; no replacement environment seeds.
  At most10000 obstacle placements per candidate. Exhaustion is an explicit error
  retained in progress/denominators, never silently replaced or excluded.
- Record generator version, gate, attempted candidates, pre-pruning free count,
  final reachable count/fraction and rejection reason. No waypoint/controller may
  see hidden victim coordinates or future external/internal fault schedules.
- Freeze seed namespaces/policy/physics/weights/GA80x150 unchanged (GA not invoked).
  Pilot9700/9701, evaluation1600..1629, validation9600/9601; requested planner seed
  env+100000, deterministic row policies retain active planner seed=null.
- Experimental factor is rule activation: both arms share waypoint pool/order,
  world, movement/scan, reserve, actual faults and low-level navigation refusal.
  Primary weighted coverage. Report risk, ordinary coverage, D/T/E including return,
  statuses and safe modeled return (at base with reserve) on all registered attempts.
- Minimum120 evaluation runs=2scenarios*30seeds*2policies. Paired deltas with sampleSD
  and bootstrap95% using2000resamples/seed20261101; exploratory simulated-cohort CIs.
  Report 90%-coverage distance only for reaching pairs; missing is null, not0m.
- Validate map gate legacy compatibility, deterministic retries, bounded exhaustion,
  input validation and same-world method pairing before evaluation. Freeze source ZIP,
  audit stored telemetry and all120outcomes without rerunning simulator; web reads history.
- Files: environment/grid_map.py, controller snapshot metadata, new config,
  tests/test_map_quality.py, docs/fault_benchmark.md; reuse research runner and CSV schema1.
  Report new distribution separately; generator-v2 results cannot be called a direct
  before/after improvement over old v1 cohorts. Old seed1328 stays unchanged.


### Hoàn tất quality-v2 và benchmark faults — 01/11/2026

265testpass/124.29s; pilot8/8, evaluation120/120,60worldpairs,30unique40x40maps,
1395..1411reachable. No seed replacement, no map retries needed in this cohort;
forced legacy1328 regression demonstrates v2 deterministic rejection/retry without
rewriting legacy9-cell map. 36,069 telemetry rows independently audited, sourceZIP
verified, web120runs/seed1600filter4runs with0exception and no source artifact writes.
All120returned_early with modeled reserve; no90%coverage. S03risk.055141→.002463,
weightedcoverage33.92→28.76%; S04weightedcoverage9.42→2.68%,energy63.53→7.95Wh.
No observed safe-return-rate improvement:30/30 per arm/scenario. S03seed1602 stops
at10replans and is retained. Initial profile/v6 and all old source archives remain.
Artifacts: data/scenarios_output/faults_quality_evaluation_20261101_v2/.
Preregistration/results/commands: docs/fault_benchmark.md. M4 remains off.


## 25. Step9 — observed-route environmental AI v2, preregistered 02/11/2026

- Target stays max sampled environmental risk on actually executed (t,t+15s], policy
  conditional. It is not motor/GPS/battery failure risk or counterfactual route risk.
  Internal navigation/reserve faults remain hard rules and cannot be overridden by ML.
- Legacy v5 dataset/model APIs and all archives remain reproducible. New protocol
  risk-observed-route-exposure-v2 validates v6/schema1/quality-v2/source provenance.
  Old seen120run cohort1600..1629 is development-only, local-only replay with explicit
  missing planned-route flag; never silently reconstruct a planned route from future flight.
- Optional controller observation config logs observations.jsonl at current decision
  time. RouteObservation shares delayed/noisy virtual broadcast risk snapshot and UAV
  packet with both rule predictor and ML. Snapshot contains only current/past risk,
  not future event schedule; this is a declared software sensor, not UAV hardware.
  New profile rule planning/repair/return use observed map. Legacy oracle rule stays
  unchanged without opt-in. Warmup consumes configured hover; stale/missing observations
  request return, and a shadow model cannot change flight decisions.
- Feature schema extends legacy8 with route-risk max/mean, known-route distance,
  route_missing and past-risk trend; plans are recorded at t and truncated to configured
  lookahead. Labels may read future telemetry; features must not. Keep timestamp/hash/plan.
- Fresh seed groups: train2000..2029, validation2100..2129, calibration2200..2229,
  test2300..2329. Same seed across policies/families stays in same split. Old groups are
  development. No seed replacement/drop based on outcomes or class support.
- Training/validation/calibration families disk_onset and disk_pulse; heldout test family
  double_onset, unknown to model fitting/calibration. Fixed seeded positions/onsets/risk
  levels from scenario generator; no model/weight tuning using test. Two policies row_order
  and row_rule, fixed parameters/quality-v2/physics; minimum30seed per family/split.
- DT/RF/XGBoost fit train only; each fixed model calibrates on disjoint calibration groups,
  select by validation macroF1, read test once after selection. Record package versions,
  hashes/sourceZIP, model card and all model test results without reselecting by test.
- Compare persistence and observed-route rule on the exact same feature packets/labels.
  Evaluate class support, Critical misses, episode miss/leadtime, false-alarm episodes/hour,
  Brier/ECE, grouped uncertainty, packet latency, stale/outage fallback. Thresholds and
  promotion gates are configuration, no automatic M4 promotion. No-class support is null.
- Offline quality does not establish mission benefit. If gates fail, report no demonstrated
  control benefit and retain M4=false; no unsafe forced closed-loop experiment. Even if
  gates pass, an independently registered prospective AI-versus-rule trial is required.
- New risk/observations.py, risk/learning_v2.py, scripts/run_risk_learning_v2.py,
  configs/risk_learning_v2.yaml, tests/test_risk_v2.py, docs/risk_learning_v2.md;
  update dataset_generator dispatch, RiskModel schema compatibility, controller opt-in
  recorder/shared observed maps and run_store artifact hash provenance; reuse store/runner.


### Step9 observed-route v2 results —02/11/2026

273tests/132.48s;16focusedAItests passed. Installed XGBoost3.4.1,sklearn1.8.0.
420fresh missions/210pairedworlds,236198rows from540sourcearchives,532contributing.
Eight trainmissions (seed2003/2020 across2family/2policy) have no uncensored15swindow
because missing-observation return; retained in sources/progress, no seed replacement.
Old120seen missions only development, local-only route_missing flag; never fitted.
Train/validation/calibration/test seed groups disjoint, double_onset testfamily heldout.
All source/ZIP/data hashes verified;240956telemetry/202967observations and every
236198futurelabel audited, exact round-trip CSV timestamps; reload predictions match.

Selected XGB by validationmacroF1 .832614 before test. TestF1 .842164 versus same
packet observed-route rule .677944 (pairedseedCI delta[.145630,.187563]). But Critical
recall .869616<.95gate,112/859misses versus rule67/859. Falsealarmrowrate .013684
versus .053833; prediction benefit/tradeoff is not proven mission-control benefit.
On row_rule subset, only31Criticalrows/6mission and recall.483871; GA transfer of
this new model unverified. No promotion or test-driven reselection/threshold tuning.
Sigmoid calibration uses separate groups, p95singlepacket5.164ms; hardware unverified.
M4=false, mission_benefit_demonstrated=false. Prospective closed-loop trial remains
required after independent gates; do not force unsafe AI control to claim completion.

Study:data/risk_dataset/processed/observed_v2_20261102T023803_dabc7001/.
Protocol/results/limitations:docs/risk_learning_v2.md. Test2300..2329 has now been
opened and must not be recycled as an untouched holdout for a modified model.


## 26. Run guide and delivery assessment —02/11/2026

- User requested progress/schedule assessment and clear program/metric instructions.
  Add docs/run_and_read_results.md; no source/model/config changes or new experiments.
- Working estimate around80% for the agreed Python research prototype, not a measured
  scientific completion metric. Deadline11/11/2026 leaves9calendar days; feasible delivery
  is conditional on freezing scope and finishing report/slides/demo. M4 remains unverified.
- Word report file exists but final content has not been reviewed in this assessment;
  docs/slides currently only.gitkeep. Off-device backup still not confirmed.
- Basic dashboard reads mission archives. Existing research_app AI reader expects v1
  report schema; do not present it as compatible with observed-v2. Guide uses saved v2
  report and PowerShell read-only summaries; UI-v2 adaptation remains optional pending work.
- Explain simulation clock vs compute latency, fitness vs F1, weighted vs ordinary
  coverage, return vs return-with-reserve vs completed, missing risk predictions,
  sample/mission/seed counts and predictive vs actual control benefit.


## 27. End-user dashboard redesign — 02/11/2026

- Replace the basic dashboard/app.py presentation with four Vietnamese sections:
  overview, flight exploration, paired strategy comparison and offline AI evaluation.
- Add dashboard/presentation.py for friendly labels, unit conversion, offline charts
  and bounded report reading; no simulator/training/model loading or archive mutation.
- Hide raw tables, JSON/code, filesystem paths, internal run/seed/protocol identifiers.
  CSV downloads use descriptive Vietnamese columns; missing measurements remain missing.
- Filters scope one archived cohort; comparisons prefer identical study/pair/scenario,
  warn for unmatched or incompatible geometry. A short early-ended route is no winner.
- Distinguish completed, returned early, failed, partial and returned-to-base outcomes.
  AI view reads observed-v2 reports and retains Critical misses, gates and M4=false.
- Rewrite tests/test_dashboard.py for this UX contract, exports, failure visibility,
  pairing, missing values, AI results and read-only/no-live-simulator regression.
- Update docs/design.md, docs/plan.md and docs/run_and_read_results.md after verification.
  Existing research_app.py and all scientific artifacts remain unchanged.

- Dashboard declares its directly imported Altair dependency; Streamlit minimum is
  raised to the tested1.66 API (width arguments and current chart toolbar).

- Add .streamlit/config.toml: light theme, minimal viewer toolbar, automatic source
  rerun and no traceback/code details in the end-user browser; logs keep diagnostics.

### Dashboard presentation verification —02/11/2026

276tests passed/137.56s;14focused dashboard tests passed/48.67s after final chart
scale/color and narrow-screen filter adjustments. Temporary archives only; fresh
subprocess blocks live simulator imports and verifies artifact hash immutability.
Live preview reads120archived fault benchmark flights, distinguishes0completed
from120returned, pairs baseline with same-world rule flight, shows offline route,
and retains AI gate failures. HTTP page/health200 after restarting the old cached
presentation module. Source changes are UI/config/tests/docs only, no new research
runs, dataset/model edits, control promotion or hardware conclusions.


## 28. A* / search-policy review — 03/11/2026

- Review requested before algorithm changes and with user verification. Do not retune
  weights, remove reserves, enable M4 or modify frozen archives/models in this review.
- Add scripts/audit_path_planning.py: read-only diagnostic, independent shortest-cost
  oracle, declared-wind toy example and connected row-endpoint coverage counterexample;
  optional saved-cohort statistics. Print JSON only; no new simulation archives.
- Add docs/path_planning_review.md with reproducible commands, current source locations,
  findings, observed victim/coverage tradeoffs and a proposal pending user mission criteria.
- A* validity on a frozen graph is distinct from coverage/search/detection effectiveness.
  An energy-optimal route is not necessarily distance-optimal or physically calibrated.
- Existing 28/10 checklist is historical. Record current verification separately in plan.
  User-provided mission acceptance thresholds/regulatory references remain required before
  claiming compliance or changing the formal objective/termination conditions.

### Review evidence and user mission preference —03/11/2026

56focused tests passed/5.69s; audit80cost instances (74reachable), max7.11e-15error.
Connected78-cell endpoint counterexample leaves(7,4)uncovered after return. Windtoy
shows distance20m/1.23889Wh vs28.284m/.76842Wh under the simplified wind model.
120stored runs reread;751cohort files hash-identical before/after diagnostic execution.
User clarified victim-find ratio first, minimal necessary search/energy, environment-
dependent mission time. Coverage-focused fitnessv3 remains the existing official
protocol; victim-belief/detection-gain objective is a proposal requiring separate
registration/acceptance criteria, not an implemented or validated improvement.
Details and reproducible commands:docs/path_planning_review.md. No operational
algorithm, source archive, dataset, model or frozen physical config changed.


## 29. Readiness / data-quality assessment —05/11/2026

Rechecked the supplied five limitations against current code/config and reran the
read-only audit:80costcases,77/78coverage counterexample and wind objective conflict
remain. AIv2 gates/M4 remain off; report file exists, slides contain only.gitkeep.
Management estimate65–70%for the full research deliverable under victim-search goals;
previous80%referred to the technical prototype, not validated SAR effectiveness.
Six calendar days remain to11/11/2026; prioritize one controlled improvement/pilot,
then fresh paired evaluation if validated and report/slides/backup. Details in plan.
No operational code/config/model/dataset changes in this assessment. Data accuracy
requires declared physical/sensor contracts, separated RNGstreams and observation
opportunity coupling, causal features, locked mission/family tests, provenance and
paired victim-outcome metrics; more rows alone do not calibrate real UAV performance.


## 30. Deadline-scoped victim-search implementation —05/11/2026

- Authorized scope: implement one opt-in S01/no-wind policy change and verifiable
  collection; freeze legacy wind/turn/scan physics and fitnessv3. Do not enable
  energy-aware wind routing, turn optimality, dynamic search or M4 in this cohort.
- New planning/belief_search.py: independent Bernoulli residual-victim belief from
  published zone priors/count and successful sensor observations only, no victim GT.
  Select among all free sensing centers by expected endpoint detection gain per
  priced geometric-connector Wh, with current battery+home+reserve/deadline feasibility.
  Gains along transit are intentionally not forecast; actual observations update belief.
  Standstill rescans are priced. Belief termination is separate from legacy coverage status.
- New opt-in search_study config uses keyed sensor draws (seed,victim ID,position,
  per-position visit), independent of call order elsewhere; same opportunity has same
  draw, not a claim of identical observations on different paths or real sensor calibration.
  Legacy sensor RNG and archives remain unchanged. Log scan_events.jsonl with actual
  footprint, newly observed detections, action prediction/actual and remaining reserve.
- Integrate method belief_search and m2 through existing controller/runner. No hidden
  target coordinates in policy API. Persist protocol victim-belief-search-s01-v1,
  independent sensor seed and contract; original CSV schema1 stays readable.
- Add configs/experiments_search.yaml: two-arm m2 vs belief_search, same geometry,
 80Wh/20%reserve/P_D=.85/scan physics, assumed900s deadline, S01 only. Primary metric
  victim_found_ratio; not coverage or shorter distance. Pilot95010/95011,
  evaluation5100..5129, separate unopened validation5200..5229; no seed replacement.
- Add experiments/search_metrics.py with offline per-run discovery timing, censored
  misses, unique victim fraction, reserve/latency/energy/risk and paired summaries.
  Existing research runner saves additional search report and metrics, including
  all failed attempts in denominators; keep old metric/report contracts unchanged.
- Add tests/test_belief_search.py, docs/victim_search.md and dashboard friendly method
  labels; revise runner/controller/sensor only behind search_study opt-in. Verify
  causality, keyed draws, negative observations, current-state budgets, S01 guard,
  partial logs, controlled pairing and source immutability. Run focused/full tests,
  then4-run pilot if gates pass;30pair evaluation registered, not presumed completed.


### Victim-search implementation results —05/11/2026

285tests passed/123.42s;9search tests passed/10.28s, including real CLI pilot wiring.
Valid4-run pilot:research_pilot_20261105T022513_611920Z_d4217a29,1170scans audited.
Evaluation executed early after pilot gates:research_evaluation_20261105T022836_021760Z_f5a1b512,
60/60runs,30worldpairs,17573scan/17663telemetryrows audited;source/ZIPverified,
no replacement seeds/errors. All returned_early with reserve within900modeledseconds.
M2victim ratio18.75±13.83%vsbelief80.83±13.02%;paired delta+.620833,
bootstrap95%[.545833,.691667]. E35.774→35.852Wh,D3023.50→3041.97m;no absolute
energy/distance reduction claim. Belief CPUplanning cumulative6.995s/mission under
2workers is separate from actionclock;no realtime/UAV guarantee. Validation5200..5229
unopened; evaluation5100..5129nowseen. Pilot engineering failure935062ad is retained
(incorrect inherited M3 before flight);fixed explicit pilot_methods and CLIguard.
Full protocol/results/commands/limits:docs/victim_search.md. Legacy fitnessv3 remains
reporting-only for this opt-in search goal. M4 and wind/turn energy routing remain off.


## 31. Victim-display diagnosis and data direction —07/11/2026

- User asks why some flights find nobody and whether real SAR datasets are needed.
  Diagnose from saved data; do not alter outcomes or reveal hidden GT to planners.
- Read-only footprint reconstruction confirms51zero-found runs in the120faultcohort;
  all51never observed a victim cell. This is coverage/target-choice exposure, not
  demonstrated detector misses. Also4M2zero-found runs in newS01 never exposed a target.
- Fix dashboard/presentation.py route_figure omission: display only victims whose
  IDs are in the selected recorded row's found_victim_ids. Coordinates from saved
  environment support offline rendering; never show future or undetected targets.
  Apply to each overlay flight separately. Keep scalar metrics/status untouched.
- Add regression tests to tests/test_dashboard.py for selected-time causality and
  hiding unobserved victims; update route caption in dashboard/app.py.
- Assess distinct search-unknown / route-known / ground-rescue roles and layers for
  human accessibility, airspace feasibility and sensor visibility. Current model
  lacks real-image victim detection; P_D=.85is simulated. RiskAI is not a person detector.
- Candidate data sources: official WiSARD RGB/thermal, NII-CU person imagery,
  Copernicus DEM and NOAA GFS. Download/train/integrate only within a subsequently
  defined data contract; image datasets alone do not supply safe optimal flight labels.


### Victim-marker verification —07/11/2026

16dashboardtests passed/49.12s, including detection-time causality and per-flight
marker scoping. Only already observed IDs get plotted; no undetected/future GT
is revealed, no mission status or outcome changed. Existing Streamlit may need
restart to reload presentation module. Sources checked in docs/references.md
(newly created at the already declared standard path); no dataset download,
training or terrain integration performed. All51zero-found fault cohort runs
independently reconstructed from telemetry had zero target-cell exposure.
Current project uses simulated P_D and has no real-image person detector.


## 32. Alignment with assignment items21–26 —07/11/2026

The user's supplied assignment is the acceptance reference: flat Earth/2D map;
interleaved P1contains targets,P2may contain targets,P3contains none; plan search
trajectories and demonstrate detection/time efficiency; create operational UAV
risk data (altitude,distance,pressure,temperature,wind,battery,motor,etc.); AI
ranks risk, alerts and recommends actions to a human operator. Autonomous M4,
real imagery, real UAV, 3D terrain and mine detection in addition to victim search
are not mandatory under this text. Forest/mountain SAR remains an agreed example
setting but may be represented on the allowed flat map.

Current gaps: P3prior=.2violates the requested empty P3; P1sampling does not guarantee
one target per declared P1region. Existing target_mask includes all free P3cells.
Priority is not obstacle: P3must remain traversable if safe. P1means at least one
target somewhere in that region, not one victim in every cell or disclosed coordinates.
Define region IDs/guarantee and P2occupancy before implementing; retain legacy cohorts.
AIv2label is future environmental executed-path exposure, not a validated complete
operational-risk label; pressure/altitude absent and motor state not in its allowlist.
Operator-facing current prediction/alert/recommendation remains incomplete. Do not
penalize lack of autonomous M4as if it were part of item26, or claim classifierF1
proves a mission benefit.

Self-assessment approx60–65%aligned, not an instructor grade; preserve evidence and
re-register corrected-zone experiments instead of rewriting historical results.
Add docs/requirements_alignment.md for the six-item review and prioritized work;
update docs/plan.md. This review changes documentation/deadline only, not simulator,
weights, datasets, trained models or flight outcomes. New work should first align
zone/search semantics, then operational-risk dataset and human decision support.


## 33. Assignment implementation contract — 07/11/2026

Authorized scope is items 21–26 only, deadline 03/12/2026. Add opt-in
assignment-p1p2-v1 semantics: each connected free P1 region contains at least one
hidden victim, P2 may contain victims, P3 contains none and remains traversable.
Connected component IDs are saved in environment snapshots; bounded placement
raises on impossible configurations, never silently reduces victim count. Legacy
profiles/data stay unchanged. Search targets, M1/M2/GA candidates and GA coverage
use P1/P2 only under this contract; detected victims remain separate from coverage.
New configs/assignment.yaml provides the corrected profile for greedy/M1/M2/M3.
configs/experiments_assignment.yaml registers fresh S01 M2/belief-search
30-pair evaluation 6100..6129, pilot 96010/96011, locked validation 6200..6229.
Same physics/sensors/budget for both arms; no global optimum or mission-success
claim based on short routes alone. Retain failed/early-return runs in denominators.

Add risk/operational.py, configs/risk_operational.yaml, scripts/run_operational_risk.py,
tests/test_assignment.py and tests/test_operational_risk.py. Operational-v1 is a
separate current-state synthetic risk target, not future environmental exposure.
Inputs include altitude, controller distance, pressure, temperature, wind, battery,
battery drain, motor and GPS. Labels are transparent assumed engineering rules,
not accident outcomes or calibrated physical risk. Generate complete synthetic
mission trajectories with disjoint train/validation/test mission IDs and seeds;
compare DT/RF/XGBoost and the defining rule, select on validation only, preserve
locked test outputs and model provenance. No ML benefit assumed over its label rule.
Add dashboard/operator_panel.py for human-facing state, AI class, warning and
recommendations, including invalid-input rejection. This panel never commands
flight. Keep existing observed-route models and archives intact. Update design,
plan, requirements_alignment and README after verification.


### Assignment pilot recording correction

Pilot assignment_pilot_20261107_v1 retained: 3 completed and 1 Windows WinError5
atomic JSON replacement failure, not discarded or reported as successful. Before
opening evaluation, add bounded retries only for transient Windows sharing/access
errors in experiments/run_store.py, tested in tests/test_run_store.py. Keep other
errors visible; preserve atomic replace and partial data. Retry the same engineering
pilot in a fresh v2 folder; no policy tuning or evaluation seed changes.


### Operational test isolation correction before official training

Unit fixtures initially reused the planned operational test seeds 7400..7408
and produced exploratory test metrics. Mark 7400..7459 as development/seen;
register fresh locked official test 7600..7659 before training. No model parameters
are tuned from those fixture results. All operational unit tests now use separate
engineering seeds 17100/17300/17400 ranges. Train/validation stay 7100..7219 and
7300..7329. Move synthetic trajectory amplitudes/noise/ranges into YAML.
The completed search cohort keeps its original source ZIP; these follow-up changes
affect operational dataset generation and UI only, not the collected search policy.


### Assignment dashboard integration correction

Real-archive AppTest exceeded60s while cataloging all historical telemetry before
cohort selection. In dashboard/app.py choose an existing cohort directory first,
then load only that cohort; retain direct single runs and access to every old cohort.
Do not change experiment data or compare.py research statistics. Update friendly
cohort labels to permit an unknown count before indexing; add a regression proving
unselected cohort telemetry is not read. Isolate legacy dashboard fixtures from
real operational models; the dedicated operator test and real-model smoke cover it.


### Assignment implementation evidence —07/11/2026

298tests passed/161.91s for simulator/dataset; final UI indexing change verified
separately. Search evaluation assignment_evaluation_20261107_v1 completed60/60,
30paired worlds, no Python errors; source unchanged during collection,ZIPhash verified.
Audit17375scan/17463telemetry+operational packets: P3empty, P1guarantee, sameworlds,
clocks/budget/coverage/prediction-execution agree. M2victim fraction.775±.18685 vs
belief.995833±.022822;paired delta.220833,95%CI[.154167,.2834375]. All returned with
reserve; completed search-region coverage+return2/30 vs15/30,allvictims8/30 vs29/30.
At50%victims all30pairs reached: −243.70s,−9.72Wh; totalmissionWh slightly rises,
no globaloptimum/dynamic/realUAV generalization. Holdout6200..6229 unopened.

Operational study operational_v1/20261107T074324_080082Z_50d0dc11:12600rows/210
whole missions120train/30val/60test, test7600..7659 now opened. Validation selected
XGB beforetest:valF1.928254,testF1.917355,Criticalrecall.750620,201/806missedrows,
6/74contiguous episodes,3/54Critical missions entirely missed. Episodes correlated
within mission; test_mission_audit.json counts independent mission groups.
DT/RFtestF1.935107/.950680; definingrule1.0 because labels are rule-defined.
Keep selection fixed; no benefit over rule or mission-control benefit demonstrated.
Human panel shows ML and thresholds separately, recommendations only; M4 remains off.
Full commands/scope/evidence in docs/assignment_implementation.md; updated
docs/requirements_alignment.md, docs/design.md, docs/plan.md and README.md.


### Final UI verification and source delivery —07/11/2026

Final focused regression23passed/58.42s with no warnings after stable widget
labels, scoped cohort indexing and UTF8 subprocess fixes. Full simulator/dataset
regression298passed/161.91s before final dashboard-only changes. Real archive+
trained-model AppTest passed cold load12.03s for60runs,17completed,60returned;
manual motor-fault warning and saved-flight prediction both passed. No raw
code/JSON/dataframes shown. Historical AI remains a distinct collapsed study.
Save final source_snapshot.zip and delivery_manifest.json in
results/assignment_delivery_20261107_v1; this source ZIP does not embed datasets
or constitute an off-device backup. Final formal-scope implementation is complete
within disclosed simulation assumptions; no realUAV, M4 or globaloptimum claim.


## 34. Research cohort display naming

User requests professional research names without dates for every experimental
cohort. Add configs/experiment_labels.yaml: a stable study code and descriptive
research objective/phase for all existing cohorts, including pilots, development
and unsuccessful runs. dashboard/presentation.py resolves display labels through
this mapping; unknown cohorts receive neutral research group labels without date
extraction. Labels must remain distinct and stable regardless of menu order.
Preserve directory names, run IDs, manifests and recorded outcomes for provenance.
Add regression coverage in tests/test_dashboard.py; update docs/design.md and
docs/plan.md. Display naming changes only; no simulation or retraining required.


### Research naming verification

All29existing cohort directories have distinct registered display labels, plus
the independent-run group. No date is rendered in cohort names. Stable codes
identify objectives and study phases; no archive, manifest or run outcome changed.
19dashboardtests passed/63.23s, including mapping order invariance, neutral
unknown-cohort fallback and switching between named cohorts. Updated design,
plan and assignment guide. Source ZIPs remain historical snapshots of their
recorded versions; this UI-only rename does not re-run scientific experiments.


## 35. Research reporting and defense preparation

User prioritizes limitations analysis, evidence-based results report and oral
presentation/demo script; preserve every unsuccessful AI result. Add
docs/report/research_report.md, docs/report/limitations.md, docs/report/README.md,
docs/slides/presentation_script.md and docs/slides/demo_runbook.md. These are
current editable Markdown deliverables; keep the older Word report as history.
Add scripts/build_research_report.py to derive numerical report sections and
export figures under docs/report/figures plus evidence_manifest.json,
search_results.csv, operational_ai_results.csv and demo_manifest.json under
docs/report. Read frozen SAR-P12-EVAL and operational-current-state-v1 artifacts;
verify input hashes and outcomes; never rerun/relabel/retrain or open held-out
search seeds6200..6229. Figures must label units, SD versus bootstrap intervals,
mission denominators and simulation scope. Demo uses the first registered pair
(seed6100), explicitly illustrative, with saved route/battery charts as fallback.
Use a proposed12-minute presentation with source-linked claims and Q&A. Separate
search-policy gains from GA and from ML, total costs from matched-target costs,
and raw ML predictions from threshold-assisted warnings. Keep validation-selected
XGB, report missedCritical rows/episodes/missions and rule-label circularity.
Do not infer causes beyond observed evidence or claim UAV safety/globaloptimality.
Validate generated figures visually and cross-check report numbers against frozen
artifacts; update docs/plan.md and design.md. No runtime policy/schema changes.


### Reporting delivery verification

Created current research_report.md, limitations.md, report index, proposed
12-minute/10-section presentation_script.md with12Q&A and demo_runbook.md.
Report builder validated60paired-run summaries, mission splits, frozen ZIP/data/
prediction hashes and Critical misses; original inputs unchanged, no simulation,
training or locked search validation opened. Exported6figures,2CSV, demo manifest
and evidence_manifest with generator/output hashes. Visual QA corrected figure
footers, route legend/title, matched-target mean/cost scope and overlapping battery
curves. Keep Word document and old source ZIPs as historical versions. Actual
spoken duration, school-specific formatting and off-device restore remain user
checks; no claim that rehearsal, presentation slides or backup were completed.


## 36. English Word report based on supplied university template

User supplies D:/Dự Án CNTT/523H0035-523H0013_DACNTT_GK.docx as the report
template and explicitly selects English. Create a new report at
docs/report/523H0035-523H0013_DACNTT_Research_Report.docx; never modify the
reference. Preserve cover institution/authors/adviser, source page geometry and
typography; update report title and replace outdated body claims with verified
current content. Include nine source-derived chapters, editable equations and
pseudocode, experimental tables, English plots, numbered captions, TOC, lists
of figures/tables and IEEE numbered citations verified from primary sources.
No fictitious contributions, M4 success, real-UAV calibration or ML superiority.

Add scripts/build_word_report.py and scripts/render_word_report.py; task-local
reference audit/artifact.md, rendering adapters, PDFs and PNG QA go under
results/report_word_qa. Add docs/report/references_ieee.json for verified
bibliographic metadata and English figure exports word_*.png under existing
report/figures. Native Word automation may update fields on the new report and
export PDFs hidden for QA; read-only reference export must leave its SHA unchanged.
Use bundled artifact Python/Node runtimes; Word is installed, LibreOffice is not,
so packaged render_docx.py is adapted to native Word PDF export plus its own
Poppler rasterization. Visually review reference and final pages; preserve
opaque template parts, logos and relationships when patching the DOCX package.
Keep old DOCX/Markdown/evidence datasets immutable. Update report index and plan
with actual outputs and validation, not presumed completion.

Word report plotting uses scripts/word_report_figures.py in the existing project
scientific Python environment; DOCX creation/rendering uses the bundled artifact
Python only. This keeps numerical plot dependencies separate without installing
packages into the managed document runtime. The Word builder consumes the exported
PNG files and uses standard-library statistics for numeric table derivation.

### Word report delivery verification

Completed English report: 30 rendered pages, 9 chapters, 18 tables, 8 English
figures, 17 editable OMML equations and 13 IEEE references. Native Word refreshed
TOC, figure/table lists and 172 fields. All 30 final page PNGs visually reviewed;
all 8 embedded plot hashes match the exported evidence figures. Original template
SHA and all 311 registered frozen inputs remain unchanged. Protected template
parts were checked byte-for-byte. Final record: docs/report/word_report_validation.json.
Report index now points to the new DOCX. Institutional review, spoken rehearsal
and off-device backup are not marked complete.

## SAR corpus mission runtime

`corpus-sar-autonomy-v1` is a separate single-UAV simulator profile for the generated corpus. YAML mission, battery and failure inputs drive deterministic preflight, planning, execution, recovery and reporting. Operational ML gives advice from simulated observations. It has no flight authority. The existing research simulator, profiles, artifact schemas and cohorts retain their original scope.

Corpus missions use unknown victim counts. Search stops according to observed P1/P2
coverage, route exhaustion, return budgets or incidents. Only postflight scoring uses
the true count. `completed` means full P1/P2 coverage and return without an incident.
The paired benchmark v2 records detection milestones separately from this status.
