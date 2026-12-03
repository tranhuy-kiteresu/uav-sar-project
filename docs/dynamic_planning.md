# Ngân sách gió và re-plan bằng luật — 28/10/2026

Thiết kế đăng ký tại AGENTS.md mục 16 trước code. Người dùng xác nhận chưa có UAV
cụ thể và chấp nhận mô phỏng tham chiếu. Giới hạn 4 m/s là giả định nghiên cứu.

## Thiết kế đã triển khai

- WindBudget/budget_reason dùng chung giữa controller và FitnessEvaluator: bước tới
  + đường về + pin dự trữ + deadline. Constant wind tính đúng hướng từng cạnh;
  ramp/sine rollout theo cận headwind của envelope công bố.
- Đây là planning estimate, không phải dự báo chính xác thời tiết/energy/coverage.
  Telemetry và objective_components sau nhiệm vụ là số đo thực thi mô phỏng.
  Không hứa coverage lower bound khi có trigger, risk mới hoặc sửa đường.
- FitnessEvaluator/GAPlanner nhận mission_state/scanned để tiếp tục từ pos, pin còn,
  time/distance/energy/risk history và mask cũ. Không nạp lại pin hoặc bắt đầu từ base.
- Profile mới có flight_limits.max_wind_m_s=4, thấp hơn cruise 5 m/s. Vượt envelope:
  not_launched trước GA, không scan/bay/tiêu hao, fitness=null. Runtime vượt bound:
  từ chối bước và báo thất bại, không giả vờ đã hạ cánh.
- row_rule: quét hàng + luật; ga_rule: GA offline trước cất cánh + A* sửa đoạn online.
  Không phải M4/AI. Quan sát current risk map toàn bản đồ hoàn hảo là giả định;
  planner không đọc lịch danger-zone tương lai hoặc vị trí nạn nhân ẩn.
- High trên đoạn còn lại kích hoạt repair; cooldown 10 s, tối đa 10 lần; Critical
  tại UAV ưu tiên về trạm. Bỏ waypoint đã quét hoặc đang có risk High.
- Normal connector của policy luật dùng current risk; replan_count chỉ đếm sửa đoạn
  do trigger, không đếm mọi lần A* nối waypoint.
- Mỗi repair hover 1 s có tiêu hao, clock và môi trường tiếp tục, không quét thêm.
  Delay cấu hình là mô hình mô phỏng; CPU latency đo riêng, chưa chứng nhận realtime.
- Kiểm tra đủ hover + về + reserve trước chờ. Đường về ưu tiên ít risk nếu cần và
  đủ pin; thiếu ngân sách dùng đường hình học đã dự trữ và ghi fallback.
- JSON replan_events lưu trigger, pos/pin/time/coverage/hash mask trước-sau, route,
  CPU và delay. CSV schema v1 giữ nguyên, thêm action planning_hover.
  AI prediction vẫn null/CSV trống.

## Kiểm thử và lỗi đối chứng âm

`python -B -m pytest tests -q -p no:cacheprovider`: **174 passed**.
Có test shared budget, continuation, hover/event clock, trigger/cooldown/Critical,
preflight/runtime rejection, giữ coverage, risk connector và đối chứng âm toàn telemetry.

Đợt `research_evaluation_20261028T143847_872353Z_27bfe2c7` giữ nguyên làm chẩn đoán:
S02 không có vùng risk nhưng A* chọn tie đường về khác, làm coverage hơi khác.
Test seed 1200 fail trước fix và pass sau fix. Sửa giữ home tree khi đường về không
có risk. Chạy lại đúng seed 1200..1229 và tham số, không chọn seed/tune để nâng kết quả.
Chỉ cohort cuối dưới đây dùng cho báo cáo chính; không sửa raw/report cũ.

## Research cuối: 30 seed mỗi scenario và policy

Cohort: `data/scenarios_output/research_evaluation_20261028T144702_801498Z_fb57ebc2/`.
S02_BOUND/S03_BOUND x 30 seed x row_order/row_rule = **120/120 run**, map 40x40,
4 process; source không đổi, không lỗi Python/đọc archive.
Các số mean ± std mẫu (ddof=1), không có kiểm định giả thuyết.

- S02_BOUND: weighted coverage cả hai **26.3365 ± 5.5856%**. Telemetry cả 30 cặp
  giống hoàn toàn khi bỏ run_id; risk=0, replan=0. Đối chứng âm đạt yêu cầu.
- S03_BOUND weighted coverage: row_order **34.9804 ± 6.9452%**, row_rule
  **29.7179 ± 6.3858%**; delta ghép cặp **-5.2625 ± 2.2663 điểm phần trăm**.
- S03 mean spatial risk: **0.054344 ± 0.010982** xuống **0.003315 ± 0.004141**;
  delta **-0.051029 ± 0.011036**. Score lấy mẫu theo vị trí, không phải xác suất sự cố
  hoặc tích phân phơi nhiễm theo thời gian.
- Mean peak risk tại UAV: 0.8450 xuống 0.2654. Có 26 repair trong 23/30 run luật/S03:
  22 run sửa một lần, một run sửa bốn lần, bảy run không có trigger.
- Tất cả 120 returned_early nhưng về với reserve. Không run đạt coverage thường 90%;
  distance_at_target thiếu, không gán 0 và không kết luận giảm đường tại cùng mốc đó.
- Scalar fitness S03 tăng **+0.016253 ± 0.010040**, nghĩa là kém hơn theo weights
  hiện hành. Luật giảm risk nhưng mất coverage; báo đánh đổi, không đổi trọng số theo kết quả.

Audit **54.147 hàng**: pin/clock/chi phí từng move/hover/coverage/risk khớp; coverage
sai lệch 0, energy tối đa 7e-15 Wh, time 1.69e-13 s, risk 2.62e-8 do float32.
Cùng environment/pair_key/pool/thứ tự waypoint ban đầu. Pin cuối thấp nhất 16.003672 Wh.
Có một return-risk fallback vì ngân sách. Repair CPU lớn nhất **0.031325 s**, không
vượt delay mô phỏng 1 s trong các ca đã đo; không cam kết cho máy bay thật.

Bằng chứng: manifest.json, source_snapshot.zip, report.json, statistics.csv,
paired CSV, archive_audit.json; hình rule_tradeoff.png. ZIP đã xác minh source hash.

## Validation GA đầy đủ, chưa là benchmark GA động

Cohort: `data/scenarios_output/research_validation_20261028T144752_704546Z_066a9a04/`.
M3/ga_rule x seed 9100/9101 x hai scenario = **8/8 run**, GA 80 cá thể/tối đa 150 thế hệ.
Waypoint và fitness_history khởi tạo giống nhau trong từng cặp. S02 hai cặp telemetry
bằng nhau. S03 hai ga_rule đều sửa một lần, giữ pos/mask/coverage qua hover.

Cả tám về với reserve, audit 3.379 hàng, pin thấp nhất 16.052656 Wh. Repair CPU lớn
nhất 0.002750 s; CPU lập kế hoạch ban đầu lớn nhất 62.90455 s, chạy offline trước bay.
Không so trực tiếp latency với source/cohort cũ 81.59 s.
S03 weighted coverage M3 **73.9665 ± 0.8401%**, ga_rule **67.8781 ± 1.8839%**;
mean risk 0.022846 xuống 0. Chỉ n=2, chưa kết luận hiệu quả GA động.
Benchmark >=30 seed/scenario cho M3/ga_rule vẫn là việc riêng trước công bố nghiên cứu.

## Không cất cánh khi vượt giới hạn

Cohort: `data/scenarios_output/preflight_limits_v5_20261028T145156_510906Z/`.
Bốn ca M3/ga_rule trên S02 cũ (envelope 18 m/s) và S03 cũ (wind 5 m/s) đều
not_launched với limit 4 m/s. Distance/time/energy/coverage=0, fitness=null.
Thống kê n_not_launched/launch_rate riêng; return_rate chỉ tính trên n_launched.
Cấu hình legacy không có flight_limits không phải kiểm chứng giới hạn bay.

## Chạy và xem web

```powershell
python -B -m pytest tests -q -p no:cacheprovider
python scripts/run_demo.py --config configs/experiments_dynamic.yaml --method row_rule --seed 1200 --scenario configs/scenarios/s03_bounded_danger.yaml
python scripts/run_research.py --config configs/experiments_dynamic.yaml --mode evaluation
python scripts/run_research.py --config configs/experiments_dynamic.yaml --mode validation
python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501
```

Không cần chạy lại research để xem. Mở http://127.0.0.1:8501, dán đường dẫn tuyệt
đối của cohort research cuối vào ô Thư mục dữ liệu, chọn S03_BOUND và nhóm tương thích.
Ở tab Chi tiết, chọn row_rule/seed1200:
`20261028T144716_168029Z_e5d82106b69640dcaebbd6064c28ea55`.

Tab Phát lại: bước 11 trước chờ sửa, 12 sau hover, 37 thấy UAV theo đường mới.
Sửa từ (9,0) lúc 30.47799 s; sau chờ vẫn (9,0), coverage 22 ô giữ nguyên,
pin 78.78564 xuống 78.74953 Wh. Nét đứt cam là đường đã lập sau repair, xanh là đường
đã bay; đỏ là risk hiện tại. Ảnh trong previews/, đã xem after_replan.png.
Đây là ground truth mô phỏng, không phải quan sát camera hoặc dự đoán AI.

AppTest đã kiểm tra 60 run S03/30 cặp risk, trace giữ coverage, replay và cảnh báo
preflight; không exception. Server cũ đã dừng, đã khởi động lại, HTTP health=200.

## Bước tiếp theo trước M4

1. Chốt target/features/nhãn AI: risk hiện tại hay dự báo tương lai, nguồn quan sát;
   tránh học lại threshold sinh nhãn rồi tuyên bố AI tốt hơn.
2. Sinh dataset nhiều mission/scenario/seed; split theo nhóm, không chia hàng cùng
   mission sang train/test. Mô phỏng faults pin/motor/GPS còn thiếu.
3. Huấn luyện baseline, đánh giá Critical recall/false alarm/calibration/latency;
   chạy shadow mode trước khi điều khiển trigger. Dùng cùng router/budget để tách lợi ích AI.
4. Benchmark GA động >=30 seed/scenario; nghiên cứu nhiễu/độ trễ, weights/delay/envelope
   trên development cohort riêng, không tune bằng các seed nghiên cứu hiện tại.
5. Sau đó thêm M4/fault scenarios/SITL và hiệu chỉnh vật lý. Source ZIP/dataset chỉ
   lưu cục bộ, cần đích backup khác thiết bị; ZIP cùng ổ không bảo vệ khỏi hỏng ổ đĩa.
