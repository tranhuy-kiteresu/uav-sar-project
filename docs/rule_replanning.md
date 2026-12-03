# Bước 8 — Re-plan bằng luật, trước AI

Ngày triển khai: 31/10/2026. Phạm vi: mô phỏng Python 2D, một UAV, không M4.
Protocol mới: `current-state-internal-fault-rule-replan-v6`.
Các cohort v5 và trước đó giữ nguyên; không gộp kết quả khác source/protocol.

## Hành vi đã triển khai

1. S03: quan sát vùng nguy hiểm hiện tại, kiểm tra phần đường còn lại, repair A* từ
   vị trí đang bay. Không reset vị trí, pin, đồng hồ hoặc coverage. Risk là chi phí mềm,
   không đồng nghĩa vùng cấm bay hay bảo đảm tránh mọi nguy hiểm.
2. S04: quan sát `battery_drain_factor`, tăng Wh của bay + quét + chờ. Rule yêu cầu
   dừng tìm kiếm và lập đường về ngay, dùng Wh còn lại và hệ số mới. Chính sách này
   bảo thủ, chưa tối ưu coverage sau sự cố; không phải mô hình AI.
3. S05: `motor_ok=False` ngăn bay/quét/chờ tiếp; controller ghi `failed` tại ô hiện tại.
4. S06: GPS quality giảm tuyến tính theo thời gian nhiệm vụ. Dưới ngưỡng
   `uav.gps_navigation_min_quality=0.2` thì dừng dẫn đường và ghi `failed`.
   Chưa có INS, giữ vị trí không GPS hoặc mô hình phục hồi GPS.

Sự cố nội tại được quan sát lúc khởi tạo và sau mỗi hành động nguyên tử
`move_to` (bay + quét), scan riêng hoặc hover. Toàn hành động dùng hệ số biết tại
đầu hành động; không chia hành động theo lịch sự cố tương lai. Lịch đặt sự cố do
sensors đọc; planner không dùng lịch tương lai. Thời tiết/risk giữ quy tắc cập nhật
môi trường hiện có. Cần phân biệt scheduled_at_s và observed_at_s.

## Các file đã tạo/sửa

- `uav/sensors.py`: thay InternalFaults giữ chỗ bằng lịch sự cố được kiểm tra đầu vào,
  áp trạng thái theo thời gian và chỉ ghi một lần sự xuất hiện của mỗi lỗi.
- `uav/uav_model.py`: đồng bộ sự cố sau hành động, chặn điều hướng mất điều kiện,
  hover chịu cùng hệ số tiêu hao. Không thay dung lượng pin hoặc tự reset scanned.
- `uav/energy_model.py`: một drain_factor dùng cho move_cost, scan_cost, path_cost;
  budget hiện có tự dùng cùng mô hình này, không dùng lại chi phí pin lành.
- `integration/mission_controller.py`: kiểm tra nội tại cả search, planning hover và
  return; lập lại đường về nếu sự cố pin xuất hiện trên chặng về; lưu state/route/cost.
- `experiments/run_store.py`: decision_trace.json ghi nguyên tử, giữ lỗi/interruption;
  kết quả thành công không được ghi trước khi hoàn tất xuất ảnh và kiểm tra summary.
- `configs/uav_params.yaml`: ngưỡng GPS tham chiếu; kiểm tra hợp lệ trong UAV.
- `configs/experiments_faults.yaml`: cấu hình độc lập, validation S03–S06, khai báo
  tập evaluation S03/S04 30 seed riêng nhưng CHƯA chạy benchmark này trong bước 8.
- `configs/scenarios/s04_battery_drop.yaml`, `s05_motor_fault.yaml`, `s06_gps_loss.yaml`:
  chỉnh mô tả cho đúng mô hình; không giả lập nhiệt độ làm tăng Wh hoặc motor hỏng
  vẫn chắc chắn bay về. S04 hệ số 2.5 và mốc 90s là giả định từ cấu hình.
- `dashboard/app.py`: đọc và tải trace trong trang chi tiết, cảnh báo trace hỏng;
  không import simulator, không thêm chức năng chạy mô phỏng trên web.
- `tests/test_internal_faults.py`, các test nền/dynamic/shared/dashboard liên quan:
  kiểm tra hành vi thật thay cho yêu cầu cũ từ chối mọi faults.

Các đường dẫn module trên nằm dưới `src/uav_sar/`.

## Kiểm tra đường về và dự trữ

Điểm hạ cánh được khai báo duy nhất hiện là base_station. Với vị trí/pin hiện tại,
controller xét đường A* theo risk hiện tại và đường hình học dự phòng. Cùng WindBudget
và EnergyModel có drain_factor mới tính giá cả đường, gồm quét trên chặng về.

- Đủ chi phí về + dự trữ + deadline: chấp nhận; thời gian chờ planner cũng phải nằm
  trong ngân sách trước khi hover.
- Không đủ dự trữ nhưng còn đủ Wh cho một đường ứng viên: có thể về khẩn cấp;
  `reserve_feasible=false`, `returned_with_reserve=false` nếu pin cuối dưới dự trữ.
  Không được đồng nhất returned_to_base với về đủ dự trữ.
- Không đủ Wh cho các đường đã xét: ghi đường rỗng, candidate_costs và failed;
  không teleport, không ép pin âm. `return_energy_unreachable_after_fault` có nghĩa
  không đủ cho CÁC ĐƯỜNG ỨNG VIÊN đã xét, chưa chứng minh mọi đường đều bất khả thi.
- Motor/GPS mất điều kiện: không thực thi đường về dù hình học vẫn có đường.

Chưa có định tuyến tối ưu năng lượng toàn cục, điểm hạ cánh thay thế, mô hình rơi,
động lực học hạ cánh khẩn cấp hoặc chứng nhận UAV thật. Dự trữ có thể bị mất sau
sự cố bất ngờ; trạng thái này phải giữ trong dữ liệu thay vì loại run.

## Đọc chuỗi bằng chứng từ dữ liệu đã lưu

Năm artifact schema v1 giữ nguyên. Thêm `decision_trace.json` với trace_version=1,
run_id và danh sách events có thứ tự. Mỗi event có trạng thái quan sát, bước CSV,
reason/trigger, route và chi phí khi có quyết định lập đường.

- S03: environment_event_observed → replan_requested (current_risk và path risk)
  → replan_planned → telemetry thực thi → mission_outcome.
- S04: fault_observed → return_requested → return_planned → telemetry return
  → mission_outcome.
- S05/S06: fault_observed → navigation_stopped → return_unavailable → mission_outcome.
- Lỗi Python/interruption: recording_outcome ghi status/reason/partial; metadata và
  summary lỗi là kết quả thực, không xem partial trace là một nhiệm vụ hoàn thành.

`before.position == after.position == route[0]` và scanned_sha256 trước/sau lập kế
hoạch phải giống nhau. Sau khi UAV thực sự bay, coverage tiếp tục tăng bình thường,
kể cả chặng về. `before.battery_wh` là pin còn lại, không phải capacity ban đầu.
`replan_events` đếm repair/search hoặc đổi đường về do pin đã chấp nhận;
`replan_attempts` giữ cả trường hợp bị từ chối. Trace còn giữ quyết định về thông thường.

`cpu_latency_s` là tên trường lịch sử, đo wall time qua perf_counter trong Python,
không phải thời gian CPU độc quyền hoặc latency thiết bị thật. `simulated_delay_s`
là thời gian nhiệm vụ thực sự đã chờ và bị tính Wh. Planning ban đầu vẫn offline.
Nếu không đủ ngân sách chờ, delay bị bỏ qua và lý do được ghi rõ; CPU latency vẫn
được báo riêng, chưa phải mô hình deadline điều khiển vật lý.

## Chạy demo và kiểm thử

Chạy từ thư mục project trong PowerShell:

```powershell
python -B scripts/run_demo.py --config configs/experiments_faults.yaml --method row_rule --seed 9600 --scenario configs/scenarios/s03_bounded_danger.yaml
python -B scripts/run_demo.py --config configs/experiments_faults.yaml --method row_rule --seed 9600 --scenario configs/scenarios/s04_battery_drop.yaml
python -B scripts/run_research.py --config configs/experiments_faults.yaml --mode validation
python -B -m pytest tests/test_internal_faults.py tests/test_dynamic_planning.py -q -p no:cacheprovider
python -B -m pytest tests -q -p no:cacheprovider
```

Mỗi lần chạy tạo run_id mới; không ghi đè cohort cũ. Không chỉnh test/seed để che lỗi.
Các test đã bao gồm: trước/tại/sau mốc; tăng tiêu hao bay/quét/chờ; dùng Wh còn lại;
không reset coverage; không về giả khi hết pin; trường hợp chi dự trữ; lỗi trong khi
hover và return; GPS suy giảm; không rò trạng thái giữa mission; lỗi xuất ảnh giữ trace.

## Kết quả validation cuối

Cohort: `data/scenarios_output/rule_faults_validation_20261031_v6_final/`.
Seed 9600/9601; row_rule; 8/8 chạy xong, không lỗi Python. S05/S06 failed là kết quả
vật lý trừu tượng của chính sách dừng, không phải test thất bại.

- S03: 2/2 returned_early, về đủ dự trữ; lần lượt 10 và 1 repair.
- S04: 2/2 returned_early, về đủ dự trữ; mỗi mission một re-plan đường về.
  Seed9600: scheduled90s → observed92.8113s, tại [14,4], còn75.39046Wh.
  Chờ1s với hệ số2.5: pin75.30018Wh, vị trí và hash coverage không đổi.
  Đường về bắt đầu [14,4], kết thúc [1,1], dự toán3.096284Wh;
  cuối cùng còn72.203899Wh. Seed9601 còn72.023239Wh.
- S05: 2/2 failed với motor_fault_navigation_unavailable, không tuyên bố đã hạ cánh.
- S06: 2/2 failed với gps_navigation_unavailable; quality dưới0.2.
- 13 re-plan được ghi; latency lớn nhất 39.28 ms trong đợt này.
- Bộ kiểm thử cuối:252test pass trong121.98s.
- Audit độc lập1306hàng: geometry, P*t có hệ số sự cố, clock, pin, coverage,
  summary, hash source/ZIP và trạng thái trace đều khớp trong sai số số học.
- AppTest thấy8run, đọc đủ S03/S04/S05/S06 và trace,0exception; chặn import simulator
  và xác minh byte của artifact không thay đổi sau khi mở web.

Đây là validation chức năng, không kết luận xác suất an toàn hay cải thiện nghiên cứu
chỉ từ2seed. Chưa chạy evaluation30seed mới của cấu hình faults; AI/M4 vẫn tắt.
Các cohort validation trước của buổi này được giữ làm lịch sử chẩn đoán.

## Xem ngay trên web

```powershell
python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501
```

Trong ô Thư mục dữ liệu, nhập đường dẫn tuyệt đối đến:
`data/scenarios_output/rule_faults_validation_20261031_v6_final/runs`.
Nhấn Đọc lại dữ liệu, chọn run rồi mở mục
**Sự cố → quyết định → đường mới → kết quả**. Dùng status/reason, pin cuối và
returned_with_reserve để đánh giá; route trong trace là kế hoạch, telemetry là đường
đã thực thi. Có thể đóng mô phỏng trước khi xem; không cần đối tượng UAV sống.

Trong cohort có manifest.json, source_snapshot.zip, report/statistics/progress,
archive_audit.json, web_verification.json và verification.json. Hai helper
run_archive_audit.py và check_offline_web.py cho phép kiểm chứng lại độc lập.
SourceZIP hiện nằm cùng máy; backup ngoài thiết bị vẫn cần đích lưu.
