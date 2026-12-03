# Benchmark S03/S04 với quality gate — đăng ký 01/11/2026

## Câu hỏi và thiết kế cố định trước kết quả

So sánh row_order với row_rule: cùng pool và thứ tự waypoint, A* nối đoạn,
physics, faults, reserve, fitness; chỉ khác luật phản ứng risk/pin và repair.
Không dùng GA hoặc Risk AI trong cohort này. Kết quả không thay thế benchmark M3 cũ.

- Kịch bản S03_BOUND và S04; 30 environment seed1600..1629 mỗi kịch bản,2method,
  tổng120run/60cặp. Không loại hoặc thay seed sau khi xem kết quả.
- Requested planner seed=environment+100000, deterministic nên active planner=null.
- Pilot9700/9701,2scenario,2method=8run; chỉ kiểm tra chức năng, không chọn tham số
  dựa trên holdout1600..1629. Validation9600/9601 giữ riêng.
- Profile configs/experiments_faults_quality.yaml. Giá trị rule/delay/fitness/UAV
  giữ nguyên v6; GA80x150 vẫn được khai báo nhưng không chạy trong hai method này.

## Phân bố bản đồ v2

Bản đồ40x40, chấp nhận khi sau connectivity pruning có ít nhất50% tổng ô tới được
(tức>=800). Sinh tối đa32candidate từ cùng RNG của mission seed, không thayseed;
trong một candidate, tối đa10000lượt đặt obstacle. Hết giới hạn báo lỗi, giữ trong
progress và mẫu số120attempts, không âm thầm sinh seed khác.

Map snapshot lưu version, gate, sốcandidate, raw free, số/fraction reachable,
accepted/reason. Thử lại là rejection sampling đã đăng ký, do đó đây là phân bố
bản đồ mới có điều kiện. Không so trực tiếp cohort cũ để khẳng định thuật toán đã tốt
hơn: generator cũ vẫn mặc định và seed1328 có9ô được giữ nguyên làm lịch sử.
Cả hai method trong từng cặp phải có world snapshot giống nhau, bao gồm victim/event.

## Chỉ số và phân tích đã định trước

Primary weighted coverage; báo thêm ordinarycoverage, meanrisk, totaldistance/time/
energy gồm đường về, fitness, sốreplan, status và vềbase đủreserve trên toàn bộ30attempts.
Mọi returned_early/failed/error phải hiển thị. Tỷ lệ100% trong mô phỏng không phải
bảo đảm bay thật. D@90% chỉ tính các cặp thực sự cùng đạt90%, không thay thiếu bằng0m.

Báo mean±sampleSD cho từng method và delta=row_rule-row_order theo cùngseed;
bootstrappercentile95%,2000resamples,RNGseed20261101. Đây là CI mô tả phân bố mô
phỏng, không hiệu quả lâm sàng/cứu nạn thực tế hoặc xác suất tai nạn vật lý.
Đọc latency là Python perf_counter walltime; mô hình chờ1s là giả định riêng.

## Lệnh tái lập

```powershell
python -B -m pytest tests/test_map_quality.py tests/test_grid_map.py -q -p no:cacheprovider
python -B -m pytest tests -q -p no:cacheprovider
python -B scripts/run_research.py --config configs/experiments_faults_quality.yaml --mode pilot
python -B scripts/run_research.py --config configs/experiments_faults_quality.yaml --mode evaluation
```

Mỗi invocation tạo cohort mới/sourceZIP/manifest riêng. Web chỉ đọc output/runs,
không chạy lại simulator. Tập seed và tham số đã cố định trước pilot/evaluation.

## Trạng thái

Đã hoàn thành pilot8/8 và evaluation120/120,265test pass; kết quả dưới đây ghi sau đánh giá.
AI transfer/calibration/M4 và backup ngoài thiết bị không thuộc đợt triển khai này.


## Kết quả thực tế — 01/11/2026

Cohort: `data/scenarios_output/faults_quality_evaluation_20261101_v2/`.
Pilot: `data/scenarios_output/research_pilot_20261101T091957_590417Z_f036376a/`.

265test pass trong124.29s;19test tập trung quality/grid đã pass trước pilot.
120/120 evaluation, không lỗi Python,60cặp thế giới giống hệt, giữ đủ1600..1629.
30bản đồ độc lập,1395..1411ô tới được; tất cả chấp nhận candidate đầu.
Không có seed/candidate nào bị loại trong evaluation; cơ chế retry được kiểm tra
riêng bằng seed1328: legacy9ô giữ nguyên, v2 chấp nhận candidate2 với1403ô.
Không dựa vào kết quả benchmark để thay gate, seed, rule hoặc fitness.

Audit độc lập36.069hàng telemetry đối chiếu geometry/P*t có hệ sốfault/clock/pin/
coverage/summary/route origin/hash/sourceZIP. Max sai số Wh<3.2e-15 và clock<1.2e-13s.
World snapshot, cấu hình ngoài method, waypoint order và initial state giống nhau
trong từng cặp. Requested planner namespace riêng, deterministic active seed=null.
Web thấy120run, lọc seed1600 còn4run, đọc trace S03/S04;0exception, không import
simulator, hash artifact không đổi. 120run đều returned_early, vềbase đủreserve;
0run đạt ordinary coverage90%, nên D@90%=null và n_pairs=0.

Sau đây là mean±sampleSD; delta=row_rule-row_order; CI bootstrap95% đã đăng ký.

### S03_BOUND

- Coverage trọng số: row_order 33.92 ± 6.50 → row_rule 28.76 ± 5.09 %; delta -5.16 điểm phần trăm, CI [-6.62, -3.68].
- Coverage thường: row_order 33.85 ± 1.53 → row_rule 28.76 ± 2.39 %; delta -5.08 điểm phần trăm, CI [-6.13, -4.05].
- Mean risk mô phỏng: row_order 0.055141 ± 0.011575 → row_rule 0.002463 ± 0.003136 ; delta -0.052678 , CI [-0.056700, -0.048697].
- Tổng quãng đường: row_order 5352.05 ± 10.77 → row_rule 5314.25 ± 394.80 m; delta -37.80 m, CI [-183.05, 36.70].
- Thời gian nhiệm vụ: row_order 1594.05 ± 3.35 → row_rule 1564.30 ± 117.28 s; delta -29.76 s, CI [-72.76, -7.36].
- Năng lượng: row_order 63.87 ± 0.08 → row_rule 63.07 ± 4.65 Wh; delta -0.80 Wh, CI [-2.51, 0.07].
- Pin cuối: row_order 16.13 ± 0.08 → row_rule 16.93 ± 4.65 Wh; delta 0.80 Wh, CI [-0.07, 2.51].
- Fitness (thấp hơn tốt hơn): row_order 0.565866 ± 0.029267 → row_rule 0.578872 ± 0.023557 ; delta 0.013006 , CI [0.005876, 0.019726].
- Vềbase đủreserve:30/30 mỗi method, quan sát trong mô phỏng, không bảo đảm xác suất ngoài cohort.

### S04

- Coverage trọng số: row_order 9.42 ± 2.81 → row_rule 2.68 ± 0.56 %; delta -6.74 điểm phần trăm, CI [-7.62, -5.90].
- Coverage thường: row_order 10.37 ± 1.48 → row_rule 3.20 ± 0.29 %; delta -7.17 điểm phần trăm, CI [-7.69, -6.72].
- Mean risk mô phỏng: row_order 0.000000 ± 0.000000 → row_rule 0.000000 ± 0.000000 ; delta 0.000000 , CI [0.000000, 0.000000].
- Tổng quãng đường: row_order 1460.11 ± 28.35 → row_rule 308.84 ± 2.10 m; delta -1151.27 m, CI [-1161.64, -1142.26].
- Thời gian nhiệm vụ: row_order 592.12 ± 4.05 → row_rule 126.02 ± 0.77 s; delta -466.10 s, CI [-467.60, -464.74].
- Năng lượng: row_order 63.53 ± 0.25 → row_rule 7.95 ± 0.11 Wh; delta -55.58 Wh, CI [-55.68, -55.48].
- Pin cuối: row_order 16.47 ± 0.25 → row_rule 72.05 ± 0.11 Wh; delta 55.58 Wh, CI [55.48, 55.68].
- Fitness (thấp hơn tốt hơn): row_order 0.585103 ± 0.012276 → row_rule 0.471479 ± 0.002494 ; delta -0.113624 , CI [-0.117306, -0.109780].
- Vềbase đủreserve:30/30 mỗi method, quan sát trong mô phỏng, không bảo đảm xác suất ngoài cohort.

### Diễn giải và giới hạn

S03 giảm meanrisk0.055141→0.002463 nhưng weightedcoverage33.92%→28.76%
(delta-5.16pp, CI[-6.62,-3.68]pp); fitness tăng0.565866→0.578872, xấu hơn theo
trọng số đang công bố. Ddelta-37.80m có CI[-183.05,+36.70]m, không có bằng chứng
rõ đường ngắn hơn; một seed1602 về do giới hạn10replan được giữ nguyên, không loại.
Đây là diễn giải mô tả sau đánh giá, không đổi primary hoặc loại outlier.

S04 luật về ngay tiêu thụ7.95Wh thay vì63.53Wh nhưng weightedcoverage9.42%→2.68%.
Pin cuối72.05Wh thay vì16.47Wh phản ánh sự bảo thủ. Fitness thấp hơn theo công thức
hiện tại, nhưng không đồng nghĩa tìm kiếm tốt hơn hoặc tăng tỷ lệ về trạm: cả hai
đều30/30. Baseline vẫn kiểm tra ngân sách bước+về bằng hệ sốpin đã quan sát; đây
không phải baseline cố tình bỏ qua sự cố vật lý. Không kết luận chung rule thắng SAR.

Độ trễ repair lớn nhất 29.87ms trong đợt4workers; delay1s là giả định,
không phải kiểm chứng điều khiển thời gian thực. Không có AI/M4 hoặc UAV thật.
Tập1600..1629 nay đã là evaluation đã xem; không dùng để chọn tham số rồi báo lại
như holdout độc lập. Phải đăng ký cohort mới nếu thay luật/feature/threshold/fitness.

### Artifact và xem trên web

Trong cohort có manifest/sourceZIP/progress/statistics/report, archive_audit.json,
quality_audit.json, paired_report.json, paired_metrics.csv, verification.json và
web_verification.json. Helper audit_and_analyze.py và check_offline_web.py kiểm chứng
lại từ archive, không tạo UAV hoặc chạy mô phỏng. Các CSV ghép cặp từ runner vẫn giữ.

Mở dashboard chỉ đọc, nhập đường dẫn tuyệt đối đến cohort/runs ở ô Thư mục dữ liệu,
nhấn Đọc lại dữ liệu. Chọn scenario/method/seed và xem các run cùng điều kiện;
trace của row_rule nằm trong trang chi tiết. Không cần simulator đang chạy.

Đã xong quality gate/generator version và benchmark30seed S03/S04. AI calibration/
transfer/shadow, recovery motor/GPS/INS/UAV thật, tối ưu return toàn cục, hạ cánh
thay thế, backup ngoài thiết bị và báo cáo/slide vẫn là công việc tiếp theo.
