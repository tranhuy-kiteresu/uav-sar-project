# Đăng ký ablation và kiểm chứng môi trường động

Đăng ký trước triển khai. Xem AGENTS.md mục 15 cho hợp đồng đầy đủ.

Có thể xem trực quan ngay archive; trước khi so sánh động phải thống nhất đồng hồ,
nguồn quan sát, hướng gió, hình học risk, ngân sách về trạm và version của replay.
Đợt này kiểm chứng cơ chế mô phỏng S02/S03; chưa triển khai AI hoặc điều khiển thích nghi.

Ablation S01: row_order, row_random, M3 cùng pool, seed 1100..1129, GA 80x150,
40x40, workers=4; giữ fitness đã chốt. Primary weighted coverage; báo mean/std,
paired deltas và tỷ lệ đạt coverage thường 90%, không gán distance thiếu bằng 0.
Validation S02/S03: hai seed development 9002/9003, ba method, 12 run;
chưa đủ cỡ mẫu kết luận hơn kém trong môi trường động.

Lập kế hoạch offline một lần; snapshot risk/thời tiết đầu nhiệm vụ là dữ liệu planner
được phép dùng. Lịch sự kiện trong archive là ground truth cho người phân tích,
không phải thông tin tương lai cung cấp cho planner. Latency ghi riêng và chưa tiêu
hao pin/thời gian bay; gió mạnh vượt tốc độ cruise chưa mô hình hóa stall/crash.

Source v3 đã sao chụp trước thay đổi. Các cohort mới có ZIP source/config/test/docs;
backup cục bộ không bảo vệ khỏi hỏng ổ đĩa. Không chỉnh artifact v3 đã lưu.


## Đã triển khai và test

- 160 test pass: `python -B -m pytest tests -q -p no:cacheprovider`.
- `row_order`, `row_random`, M3 cùng pool; M1/M2 cũ giữ nguyên, không đổi tên để làm đẹp kết quả.
- Sửa risk trên obstacle, on_path vuông/tròn, reset thời tiết/sự kiện;
  chặn profile lạ, period bằng 0, giá trị NaN và đồng hồ lùi.
- Quy ước gió FROM theo grid: 0=+x, 90=+y, y tăng xuống. Giữ toán năng lượng,
  sửa mô tả hướng cũ. Mũi tên trên replay chỉ hướng gió thổi tới (ngược vector FROM).
- Test độc lập: công thức ramp/sine, event start/end/null/chồng lấp, không tích lũy risk;
  đối chiếu thời gian và năng lượng từng bước theo gió đầu hành động.
- Replay không tạo UAV, không chạy lại mô phỏng/ML: lấy dữ liệu đã lưu để dựng
  coverage và risk tại timestamp. Giữ semantics cũ khi đọc archive v1-v3.
- AppTest trên S03 thật: chọn M3/seed 9002, tua bước 11 và 24, không exception;
  timeline hai sự kiện hiển thị đúng. Ảnh bước 24 đã kiểm tra trực quan.

## Kết quả kiểm chứng động (development, chưa là benchmark)

Cohort: `data/scenarios_output/research_validation_20261028T134019_790513Z_2a81c43c/`.
Bằng chứng: manifest.json, source_snapshot.zip, report.json và archive_audit.json.
12/12 run, 2 seed/scenario, 3 method; không lỗi Python/đọc archive, source không đổi.
Cả 12 về trạm với dự trữ; cùng environment/pair_key/pool cho từng scenario/seed.

Kiểm toán 2.032 hàng telemetry bằng công thức gió/risk và footprint độc lập:
coverage sai lệch 0; thời gian tối đa 1.14e-13 s, năng lượng 7.10e-15 Wh,
risk 2.39e-8 do float32. Các frame replay đầu/cuối và mốc event khớp dữ liệu ghi.
Đây là kiểm chứng tính nhất quán nội bộ mô phỏng; chưa hiệu chỉnh với đo đạc thực.

### S02: gió tăng từ 2 lên 18 m/s trong 240 s

Tất cả sáu run đã tới giai đoạn wind=18 m/s. Coverage thường chỉ 3.01–4.66%,
về còn 59.90–62.92 Wh trên pin 80 Wh. Nguyên nhân: kiểm tra bước tới + về dùng
cận mọi cạnh ngược gió 18 m/s nên dừng rất sớm; đây không phải hết pin.

Ví dụ M3 seed 9002: coverage dự đoán từ snapshot ban đầu 66.28%, thực thi 3.73%;
seed 9003: 63.23% so với 3.98%. Fitness dự đoán giả sử gió ban đầu không đổi,
trong khi controller dự trữ theo envelope và gió thực thi tăng theo thời gian.
Vì vậy dự đoán tĩnh chưa đủ để tối ưu động; không dùng best_fitness ban đầu
làm kết quả nhiệm vụ. Kết quả cuối nằm ở objective_components và telemetry.

Gió 18 m/s vượt tốc độ cruise mặc định 5 m/s. Mô hình hiện vẫn chặn tốc độ mặt đất
ở min_ground_speed, chưa có giới hạn ổn định điều khiển/lực đẩy/stall/crash.
Không suy ra UAV thật bay an toàn ở mức gió này. Cần flight envelope và thông số
UAV đã hiệu chỉnh trước khi nâng từ mô phỏng thuật toán sang kiểm chứng vật lý.

### S03: danger zone xuất hiện ở 120 s và 200 s

Tất cả sáu run chạy qua cả hai mốc. Thời điểm event là lịch ground truth;
first_observed là telemetry sau hành động. Độ trễ quan sát từ 0.2254 đến 10.0 s.
Event `end: null` tiếp tục hoạt động tới cuối nhiệm vụ.

Ví dụ M3 seed 9002: quan sát event 0 ở 120.2254 s, event 1 ở 209.8234 s.
Distance/time/energy/coverage dự đoán khớp vì gió không đổi và đường không re-plan,
nhưng mean risk thực cao hơn dự đoán 0.0401743. Điều này đúng với baseline chỉ biết
snapshot t=0; không phải mô hình AI đã dự báo vùng nguy hiểm.

Danger zone hiện là risk mềm, không phải vùng cấm bay/vật cản mới.
Baseline có thể tiếp tục đi qua vùng đỏ; replan_count=0 và risk_ai=false là chủ ý.
Không dùng hình ảnh để khẳng định thuật toán tự tránh nguy hiểm.

## Cách người xem tự kiểm tra trên web

1. Chạy `python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501`.
2. Mở http://127.0.0.1:8501. Ô **Thư mục dữ liệu**: dán đường dẫn tuyệt đối tới cohort validation ở trên.
3. Lọc **S03** và nhóm `validation | S03 | shared-waypoints-dynamic-audit-v4`.
4. Tab **Chi tiết lần chạy**: chọn run M3/seed 9002:
   `20261028T134024_055645Z_b9b82df87c604390ae71087589016b89`.
5. Tab **Phát lại môi trường**: bước 11 trước event; 12 sau event đầu;
   24 sau event thứ hai; 253 là cuối nhiệm vụ. Xem time_s và active_event_ids.
6. Xanh nhạt là vùng đã quét; đường xanh dương là tìm kiếm, xanh lá là về trạm;
   đỏ là risk hiện tại; đen là vật cản; vòng nét đứt là footprint; sao là nạn nhân đã tìm.
   Nền vàng đậm/nhạt và xám là vùng P1/P2/P3; tọa độ x/y tính bằng ô lưới.
7. Đối chiếu bảng start_s với first_observed_s. Đây là replay tại ranh giới hành động,
   không nội suy vị trí liên tục; lịch event và ảnh là ground truth cho người xem.
8. Chuyển S02: xem wind_speed_m_s, coverage, pin và termination_reason trong tab chi tiết.
   Dữ liệu dự đoán ban đầu của M3 nằm trong planner_info.predicted_components,
   sai lệch cuối nằm ở initial_snapshot_prediction_error.

Ảnh đã lưu: `data/scenarios_output/research_validation_20261028T134019_790513Z_2a81c43c/previews/` gồm before_event, event_0, event_1 và final.

## Điều kiện trước khi triển khai đánh giá AI/re-planning

1. Đồng nhất bài toán dự đoán và thực thi khi gió thay đổi: xác định planner biết gì,
   dùng forecast hay envelope, cùng ngân sách/đường về; báo bất định và sai số dự đoán.
2. Chốt flight envelope và tiêu hao từ thông số UAV/đo đạc. Ngưỡng gió nguy hiểm
   không suy từ một hệ số năng lượng tuyến tính hoặc score risk tùy đặt.
3. Chốt chu kỳ quan sát và trigger: quan sát nguy hiểm hiện tại, độ trễ, hysteresis,
   cooldown; không đọc trước lịch event tương lai để đưa ra quyết định onboard.
4. Đối chứng re-plan bằng luật trước AI; chạy từ vị trí/pin hiện tại, giữ coverage,
   nối đường khả thi, tính lại đường về khi thông tin ảnh hưởng thay đổi.
5. Tính thời gian/tiêu hao khi chờ planner hoặc công bố rõ lập kế hoạch trước cất cánh.
   Hiện CPU latency không cộng vào đồng hồ bay; chưa thể tuyên bố online thời gian thực.
6. Dataset ML tách theo mission/seed/scenario, tránh chia ngẫu nhiên các hàng cùng run
   sang cả train/test. Risk AI phải để null khi chưa có, không lấy risk ground truth
   làm dự đoán. Đánh giá Critical recall và calibration trước khi gắn quyết định an toàn.
7. Sau các test trên mới mở nghiên cứu động >=30 seed/scenario và các đối chứng
   cùng điều kiện, rồi kiểm chứng SITL và phần cứng. Đợt 2 seed hiện tại chưa đủ kết luận hiệu quả.

## Ablation S01 đã hoàn tất

Cohort `data/scenarios_output/research_evaluation_20261028T134206_906703Z_11285e9d/`.
Seed 1100..1129, cùng waypoint pool, GA 80x150, map 40x40, workers=4: **90/90 run**.
Không lỗi Python/đọc archive, source không đổi. 30 seed/policy và 30 cặp hợp lệ mỗi đối chứng.
Các số dưới là mean ± std mẫu (ddof=1):

- row_order: weighted coverage 34.5791 ± 6.5161%; coverage thường 34.7848 ± 2.8421%; D=5401.579 ± 16.746 m; E=63.889641 ± 0.074320 Wh; F=0.555271 ± 0.029323; latency=0.0466 ± 0.0065 s.
- row_random: weighted coverage 58.1169 ± 4.5183%; coverage thường 56.9190 ± 4.1176%; D=5565.747 ± 26.597 m; E=63.903541 ± 0.065466 Wh; F=0.450795 ± 0.020321; latency=0.0614 ± 0.0130 s.
- m3: weighted coverage 73.3640 ± 2.4223%; coverage thường 70.7405 ± 2.9436%; D=5527.246 ± 23.566 m; E=63.917329 ± 0.063963 Wh; F=0.381883 ± 0.010956; latency=81.5863 ± 14.4659 s.

- Weighted coverage M3-row_random: +15.2471 ± 5.1285 điểm phần trăm (30 cặp).
- M3-row_order: +38.7848 ± 7.2855 điểm phần trăm (30 cặp).
- Mọi run returned_early, về với dự trữ; 0/30 mỗi policy đạt coverage thường 90%.
  Chưa thể kết luận giảm đường để đạt cùng mốc coverage 90%.
- Fitness tốt nhất quần thể đầu trung bình 0.4101778, cuối 0.3818829;
  cải thiện ghép theo run 0.0282949 ± 0.0143484, cả 30/30 đều cải thiện.
  Đối chứng này cho thấy phần tiến hóa sau khởi tạo có cải thiện F; chưa tách riêng
  tác dụng selection/crossover/mutation hay cân bằng ngân sách tính toán với random.
- Quét hàng hiện đơn giản, không phải coverage baseline tối ưu. Cùng pool giúp loại
  khác biệt số/vị trí waypoint khỏi so sánh; không biến kết quả thành chứng minh tối ưu toàn cục.
- Latency M3 81.59 ± 14.47 s dưới tải batch; không so trực tiếp với số 57.94 s của
  source/cohort trước. CPU latency vẫn chưa tính vào thời gian/pin bay; chưa online realtime.

Kiểm toán 45.344 hàng: pin không âm, đồng hồ bằng nhau, cùng môi trường/pair_key/pool,
đường từng bước hợp lệ; M3 prediction error=0 ở S01. Pin cuối thấp nhất 16.001996 Wh.
Source SHA và nội dung code trong source_snapshot.zip khớp manifest.
Streamlit AppTest: 90 history rows, mỗi method 30 seed, 30 cặp M3-row_random, không exception.
HTTP health localhost:8501 trả 200.

Bằng chứng: report.json, statistics.csv, các paired CSV, archive_audit.json,
source_snapshot.zip. Hình so sánh: comparison.png; không sửa raw data cũ.
