# Bước5 — Bộ chạy chung M1/M2/M3/greedy,31/10/2026

## Phạm vi hoàn thành

Đổi method bằng YAML hoặc CLI, cùng controller, vật lý, budget, metrics và schema1.
Chỉ chạy8demo S01 (2seed x4method) cho bước này. Profile development, map10x10,
GA population8/tối đa4generation/early-stop3, cấu hình công khai trong YAML; không
đổi cấu hình research80x150 hoặc gọi smoke là benchmark. Không thêm sự cố động.

## Chính sách tìm kiếm đã chốt

- M1/random: lấy tất cả ô trống chưa scanned lúc đầu, shuffle một lần bằng planner_seed.
  Đi lần lượt, bỏ goal đã covered khi tới lượt, A* nối goal tiếp theo. Planner RNG
  tách environment/detection RNG. Không gọi random_plan legacy tự chạy UAV.
- M2: `lawnmower_order` liệt kê tất cả ô trống theo hàng y tăng. Hàng ychẵn x tăng,
  hàng ylẻ x giảm; bỏ vật cản trong danh sách, bỏ goal đã scanned lúc thực thi.
  A* nối từ vị trí thật tới goal và dùng đường về chung. Không vẽ đoạn thẳng xuyên
  vật cản khi đổi hàng. Đây là quét hàng đơn giản, không là phân rã Boustrophedon đầy đủ.
- M3: GA hiện có tối ưu thứ tự/danh sách waypoint, A* nối điểm. Profile bước5 chọn
  row_endpoints (đầu/cuối mỗi khoảng trống theo hàng), không ép waypointcount6;
  effective_waypoint_count thực lưu ở planner_info. Cấu hình legacy random vẫn giữ
  nếu người dùng chọn cấu hình khác. Không hứa phủ100% hoặc tối ưu toàn cục.
- Greedy: giữ lựa chọn goal theo BFS hops/(priority weight+epsilon), nối bằng A*;
  không đổi thành M2 và không nâng cấp ngầm thành greedy marginal coverage.

Cùng một controller thực thi qua UAV.move_to (bay+quét), EnergyModel,
WindBudget và next+return+reserve/deadline từng bước; cùng initial scan policy,
footprint/detection, đường về, lý do kết thúc và score_components/audit_saved_run.
Dừng khi coverage hoàn tất, hết danh sách goal, budget không đủ, thiếu đường,
hành động bị từ chối hoặc lỗi. Chỉ completed khi đủcoverage VÀ vềbase; hết goal
mà còn lỗ coverage là returned_early nếu vẫn về được. Failed/error giữ nguyên.

M1/M2 chọn tất cả ô trống, M3 profile này dùng pool row_endpoints. Vì pool khác,
so sánh này là so policy đầy đủ, chưa tách lợi ích GA khỏi chọn waypoint. Đối chứng
cùng pool row_order/row_random đã tồn tại nhưng không chạy lại trong bước5.
Không kết luận thắng chỉ từ distance ngắn hơn khi coverage khác nhau.

## File tạo/sửa

- experiments/run_scenarios.py: resolve_method/resolve_methods và run_batch dùng
  config khi methods=None; kiểm tra methods/seed/scenario rỗng/sai trước mission;
  không mutate config caller, giữ exception từng method và tiếp tục method khác.
- scripts/run_demo.py: --method ưu tiên experiments.method; không khai báo vẫngreedy.
- scripts/run_all_experiments.py: --methods/--seeds/--scenarios ưu tiên YAML tương ứng;
  không có YAMLmethod vẫn mặc địnhm1/m2/m3, seeds theo seed+repetitions như cũ.
- integration/mission_controller.py: lưu methodthực trong metadata.config.experiments.method,
  search_policy rõ và planner_info waypointorder M1/M2; không thay hành động bay.
- configs/experiments_baselines.yaml: profile tích hợp S01,2seed42/43,4method.
- tests/test_shared_runner.py:14test mới về selector/CLI/policy M2, cùng snapshot,
  hình học/energy/time/reserve/metrics/schema, lỗi một method và từ chối faults chưa có.

Output CSV header vẫn TELEMETRY_FIELDS v1; metadata/environment/summary vẫnschema1.
JSON thêm field tương thích, reader cũ vẫn đọc. Năm file chính vẫn có; audit thêm
step5_audit.json không thay file gốc. AIprediction trống như trước. M3 lưu thêm
predicted_components/histories như các đợt trước, không ép JSON mọi method có cùng
mọi optionalfield. Sourcehash/studygroup tách đợt mới với dữ liệu cũ.

## Cấu hình và lệnh chạy

Tại project root:

```powershell
# YAML chọn cảmethod,seed,scenario: chạy8case
python -B scripts/run_all_experiments.py --config configs/experiments_baselines.yaml
# CLI ghi đè method/seed trong YAML: chỉ2case
python -B scripts/run_all_experiments.py --config configs/experiments_baselines.yaml --methods m1 m2 --seeds 42
# YAML experiments.method=m2 cho demo đơn
python -B scripts/run_demo.py --config configs/experiments_baselines.yaml
# CLI chọnmethod khác: cấu hình vật lý giữ nguyên
python -B scripts/run_demo.py --config configs/experiments_baselines.yaml --method greedy --seed 42
```

API cũ `run_batch(cfg,scenarios,seeds,["m1","m2","m3"],runs_dir)` còn hoạt động;
truyền methods=None để lấy experiments.methods từ YAML. experiments.method dành
single demo, experiments.methods dành batch. Metadata.method và config.experiments.method
luôn ghi method thực đã thực thi, kể cả CLI override defaultm2 trong profile.
CLI run_all exit0 nghĩa không có Pythonexception, không bảo đảm mọi mission completed;
đọc status/reason/returned_to_base/coverage trong summary để biết kết quả thực.

## Bằng chứng S01

Cohort: `data/scenarios_output/shared_runner_s01_20261031T022506_281082Z_4a4da6a8/`.
Manifest/sourceZIP tạo trước chạy, cấu hình được đóng băng. Runner chỉ nhận --config
và --runs-dir, không truyền --methods/seeds/scenarios nên kiểm chứng YAML thực sự.
8/8run,0errors,672hàng telemetry, mọi audit pass, mọi run về cònreserve.
Cùng seed có cùng environment, hiddenvictims, state đầu, pair_key và physics.
Có runner_stdout.json, report.json, verification.json; mỗi run có step5_audit.json.

Seed42:
- M1 completed: coverage100%, distance1291.54m, energy14.8434Wh.
- M2 completed: coverage100%, distance1096.98m, energy12.7888Wh.
- M3 returned_early/plan_exhausted: coverage97.78%, weighted98.46%, distance633.14m,
  energy7.4428Wh, battery72.5572Wh. Không phải cạnpin; finite tour chưa phủ hết ô.
- Greedy completed: coverage100%, distance925.69m, energy10.4585Wh.

Seed43: cả4completed/coverage100%; distance lần lượt M1=1086.69m,
M2=809.71m, M3=768.70m, greedy=842.25m. Chỉ2seed nên không kết luận hiệu quả.
Greedy cả42/43 giống chính xác telemetry bước4 khi bỏ run_id, dù methodselector và
metadata đã thêm field. Không ghi đè cohort cũ hoặc đổi tên greedy thành M2.

## Test và giới hạn

```powershell
python -B -m pytest tests/test_shared_runner.py tests/test_baselines.py -q -p no:cacheprovider
python -B -m pytest tests -q -p no:cacheprovider
```

21focusedtests pass; toàn bộ201test pass (51.54s). Test còn kiểm tra CLI overrides,
M2 thứ tựzigzag có vậtcản,8mission2Wh để reserve thực sự ràng buộc, summary/rowcuối
và từng move_scan dùng cùng công thức EnergyModel. LỗiPython tiêm riêngM2 vẫn lưu
partial run và không dừng3method còn lại. S04 bị từ chối rõ ở cả4method, chưa sinh
artifact mission giả cho sự cố không triển khai. Tests không chứng nhận UAV thật.
M4/RiskAI vẫn không được cho điều khiển; các vấn đề map quality/AItransfer giữ như cũ.


## Sửa hai lỗi sau rà soát bước5 —31/10/2026

Hai lỗi có regression thất bại trước sửa, pass sau sửa:

1. planner_config của M1/M2/greedy trước đây không chứa cấu hình A*, nên thay
   path_planning.risk_weight vẫn trùng planner_signature. Nay mọi method lưu đầy đủ
   path_planning trước khi hash. Trọng số0 và20 là2variant riêng; cùng môi trường
   vẫn có chung study_group/pair_key để so cặp có chủ đích. catalog/aggregate không
   gộp chúng thành một dòng. Cách bay/fitness không thay đổi.
2. run_batch trước đây chỉ cập nhật methods, để seeds/scenarios theo mặc địnhYAML.
   Nay config.experiments.methods/seeds/scenarios ghi danh sách thực thi; scenarios
   là snapshot mapping đầy đủ. experiments.configured_batch giữ selector đã khai báo
   trong cấu hình trước override (methods/seeds/scenarios), không phải bản sao toàn
   bộ CLI hoặc toàn bộ cấu hình gốc. Cấu hình caller không bị sửa tại chỗ.

Ví dụ YAML mặc định seeds=[42,43], CLI chọn --seeds99 và một scenario khác:
metadata.seeds.environment=99; config.experiments.seeds=[99];
config.experiments.scenarios=[snapshot scenario thực]; configured_batch.seeds=[42,43].
metadata.scenario tiếp tục ghi snapshot thực của riêng run, không đổi hợp đồng cũ.

run_all_experiments đọc được danh sách đường dẫn YAML hoặc các snapshot mapping
trong experiments.scenarios. Vì vậy có thể xuất metadata.config ra một YAML mới
rồi chạy lại qua --config bằng batch CLI mà không cần file scenario ban đầu.
Snapshot không cần ghi ra thành file scenario riêng. Các YAML đường dẫn cũ vẫn dùng được.
Một demo đơn vẫn dùng --scenario như trước; experiments.scenarios là selector cho batch.

File sửa: integration/mission_controller.py (signature), experiments/run_scenarios.py
(effective batch), scripts/run_all_experiments.py (snapshot loader),
tests/test_shared_runner.py (6regression mới). Không thay CSVheader/schema1 hoặc source
của các run cũ. Chữ ký/metadata cũ được giữ nguyên; nếu phân tích dữ liệu cũ có thay
risk_weight, phải đối chiếu metadata.config.path_planning, không mặc định chữ ký cũ
đã chứa tham số này. Tám run S01 trước đây dùng cùng trọng số nên không bị gộp sai do lỗi này.

Bằng chứng: data/scenarios_output/shared_runner_fix_validation_20261031T025804_753449Z_6d8513a0/.
Có manifest, source ZIP/hash,2run M2 với trọng số0/20,1run từ effective_config.yaml,
report và verification. Seed thực99 khác mặc định42/43; scenario thựcFIX_S01_OVERRIDE.
Hai variant có2dòng aggregate, replay có telemetry giống khi bỏrun_id. Không ghi đè cohort cũ.

```powershell
python -B -m pytest tests/test_shared_runner.py tests/test_baselines.py tests/test_compare.py -q -p no:cacheprovider
python -B -m pytest tests -q -p no:cacheprovider
```

31focusedtests pass; toàn bộ207test pass (58.13s). Regression còn xóa duy nhất
file YAMLscenario tạm do test tạo trước khi chạy lại để chứng minh không phụ thuộc
đường dẫn cũ; không xóa bất kỳ file dự án hoặc dataset nào.
