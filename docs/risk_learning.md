# AI shadow và benchmark GA động — 30/10/2026

## Hợp đồng đã triển khai

Target `risk-shadow-executed-horizon-v1`: risk môi trường lớn nhất **được lấy mẫu**
trên quỹ đạo UAV thực thi trong `(t,t+15s]`, không gồm risk tại t. Ngưỡng lớp
Low <0.30; Medium <0.55; High <0.80; Critical >=0.80. Đuôi thiếu đủ 15s bị loại.
Không nội suy hazard giữa hai hành động. Nhãn phụ thuộc policy đã bay; model chưa
trả lời được risk của một đường ứng viên khác hoặc xác suất tai nạn.

Đầu vào allowlist tại `risk/features.py`: local_risk, wind_m_s, temperature_c,
battery_ratio, drain_wh_s, distance_base_m, observation_age_s, observation_missing.
Không dùng seed, method, scenario, ID, thời gian tuyệt đối, vị trí tương lai,
lịch event, nạn nhân ẩn, risk cực đại toàn bản đồ hoặc nhãn tương lai làm feature.
Tốc độ tụt pin hiện tính từ energy thực của các packet đã nhận, chưa có nhiễu đo
energy riêng; tọa độ/trạm đo lý tưởng. Đây là giới hạn của mô phỏng quan sát.
Các đặc trưng motor/GPS/altitude chưa có biến thiên được kiểm chứng nên chưa đưa vào.

`ObservationDevice` trong `uav/sensors.py` phát packet theo thời gian mô phỏng:
latency 1s, dropout 2%, nhiễu Gaussian cấu hình; giữ giá trị cuối và báo độ cũ.
Cold start có missing=1 và giá trị đệm 0, không coi risk 0 khi missing là an toàn.
local_risk là cảm biến ảo từ ground truth tại UAV, không phải cảm biến vật lý đã có.
Không đọc lịch hazard tương lai. Đây là mô phỏng quan sát phần mềm, không là
mô hình động lực học 6-DOF, mô phỏng autopilot, PX4 SITL hoặc UAV thật.

## Dataset và chống leakage

Nguồn là cohort v5 cuối 120 mission, không dùng cohort chẩn đoán tie hoặc dữ liệu cũ.
Mỗi archive có hash metadata/environment/telemetry/summary; dữ liệu gốc bất biến.
Mọi policy và scenario dùng cùng environment seed nằm trong cùng split.
Split seed 20261030; 30 nhóm thành train18/validation6/test6. Không shuffle từng hàng.
Đây là holdout bản đồ/seed trong hai scenario quen thuộc, chưa holdout họ sự kiện mới.
Không thêm/đổi seed để làm đẹp class support. Nhãn/ID vẫn ở CSV để audit, chỉ allowlist
đi vào model. Dữ liệu dẫn xuất CSV/manifest mới, không ghi đè các lần trước.

53.183 mẫu từ 120 mission. Train: 30.583 Low, 653 Medium, 627 High, 88 Critical.
Validation: 10.071/255/228/30. Test: 10.173/220/226/29. Mất cân bằng rất lớn,
không kết luận hiệu quả từ accuracy đơn lẻ. Critical 29 hàng có tương quan trong mission,
không phải 29 sự cố độc lập; CI bootstrap phải resample theo nhóm seed.

## Kết quả quan sát đầu tiên

Artifact: `data/risk_dataset/processed/shadow_20261030T095930_996575Z_bebd3e20/`.
Train Decision Tree và Random Forest chỉ trên train; chọn bằng validation macro-F1
bốn lớp cố định (DT 0.3670, RF 0.4870). Không tune dựa trên test.

RF test macro-F1 0.5014; accuracy 89.64%; Critical recall 19/29 = 65.52%, bỏ sót10.
Persistence dùng lớp của risk quan sát hiện tại: macro-F1 0.3515, Critical recall0.
False alarm High/Critical trên nhãn Low/Medium 3.762%; multiclass Brier 0.14450.
Group bootstrap200, 6 seed test: F1 CI95% [0.4827,0.5216], Critical recall [0.4815,0.8000].
Đây là khoảng percentile khám phá với ít nhóm, không chứng nhận an toàn.
Xác suất chưa calibration; báo reliability bins và ECE, không gọi predict_proba là
xác suất nguy hiểm đã hiệu chỉnh. Có số đo từng gói và batch riêng; RF p95 từng gói
khoảng59ms trên lần chạy này (đo trong lúc máy chạy test), không coi là realtime certification.

Model không đạt gate Critical recall0.95; không kích hoạt M4. Ngay cả đạt gate vẫn
cần scenario độc lập, calibration và thử nghiệm closed-loop tiền đăng ký. Không chỉnh
trọng số/threshold sau test rồi báo lại trên cùng test. Model hiện chỉ dự báo exposure
của policy cũ, chưa so sánh được các quỹ đạo thay thế khi điều khiển đổi đường.
Shadow là replay offline, không phải model đã chạy online trên UAV. Dự đoán riêng
trong models/shadow_predictions.csv; archive telemetry giữ nguyên prediction trống.

## Chạy lại và xem trực quan

```powershell
python -B -m pytest tests -q -p no:cacheprovider
python -B scripts/run_risk_learning.py
python -B scripts/run_research.py --config configs/experiments_ga_dynamic.yaml --mode evaluation
python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501
```

Web có mục mở rộng `AI shadow: dataset, mô hình và dự đoán quan sát`, đọc báo cáo,
confusion matrix và trace từng mission test. Biểu đồ class0..3 là dự đoán cửa sổ
15s tương lai, không ghép nhầm với risk tức thời. Không cần chạy lại mô phỏng để xem.
Manifest dataset ghi split, support và nguồn. registration/source_snapshot.zip hỗ trợ
tái lập; model_card nằm cạnh model, chỉ nạp joblib do chính project tạo.

## Benchmark GA động đã đăng ký

`configs/experiments_ga_dynamic.yaml`: M3 và ga_rule, S02_BOUND/S03_BOUND, seed1300..1329,
30 cặp/scenario, tổng120 mission. GA80x150, early-stop30, workers4, không giảm ngầm.
Cùng waypoint, cùng khởi tạo, gió/budget/reserve và pipeline v5; ga_rule chỉ sửa A*
online, chưa gọi AI/M4. Lưu snapshot trước chạy, checkpoint mỗi case, giữ mọi lỗi.
Phân tích coverage cùng risk/fitness/return/energy/latency, không chỉ quãng đường.
Kết quả mới sẽ ghi ở cuối file khi cohort hoàn tất; chưa gọi cohort đang chạy là xong.

## Điều kiện chuyển sang mô phỏng autopilot / UAV thật

Đã kiểm tra: có wsl.exe và docker.exe; `wsl --list --quiet` chỉ hiện docker-desktop.
Chưa có bản Linux Ubuntu/PX4/Gazebo được xác nhận; không coi Docker Desktop là môi
trường PX4 sẵn sàng. Cần cài môi trường Linux phát triển được hỗ trợ, pin phiên bản
PX4+Gazebo và cấu hình airframe tham chiếu trước khi chạy SITL.

Adapter cần chốt chuyển tọa độ lưới (y xuống) sang ENU/NED, mốc/trục/độ cao,
đơn vị m/s/Wh, timestep, telemetry timestamp, arm/takeoff/land/return, timeout,
failsafe, geofence, kiểm tra reserve và lưu log thực thi. SITL phải đo bám waypoint,
sai lệch vị trí, thời gian/distance/energy, gió/latency/link loss trước khi so thuật toán.
Mô hình pin của autopilot và pin nghiên cứu phải được đối chiếu, không đồng nhất ngầm.
HITL cần flight-controller; UAV thật cần airframe và thông số nhà sản xuất,
hiệu chỉnh động lực/năng lượng/gió/cảm biến và quy trình thử nghiệm phù hợp.
Giới hạn4m/s hiện chỉ là giả định tham chiếu người dùng đồng ý.

Nguồn phương pháp: [scikit-learn grouped validation](https://scikit-learn.org/stable/modules/cross_validation.html),
[PX4 simulation](https://docs.px4.io/main/en/simulation/),
[PX4 HITL](https://docs.px4.io/main/en/simulation/hitl).


## Quyết định mô phỏng thiết bị

Người dùng chọn tiếp tục Python, chưa cài autopilot. Đợt này không cài PX4/Ubuntu.
Sensitivity device trên cùng test, model đã cố định: perfect (delay/noise/loss0),
configured1s/2%, stress3s/10%/risk_std.08/battery_std.005 và outage100%.
Đây là chẩn đoán độ bền ngoài cấu hình huấn luyện, không tune theo test hoặc coi là
bằng chứng độc lập mới. Script thực nghiệm/JSON sẽ được lưu cạnh artifact AI.


## Phân tích sai và đăng ký transfer sang GA

29 mẫu Critical test đến từ6 mission row_order/6 seed; row_rule test không có Critical.
Trong10 mẫu Critical bỏ sót: dự đoán High7, Medium2, Low1; local_risk quan sát chỉ0..0.4144.
Không suy ra nhận diện tốt Critical trên policy tránh nguy hiểm khi policy đó không
có positive support. RF hiện train từ quét hàng/luật, chưa từ phân bố quỹ đạo GA.

Trước khi có kết quả cohort GA mới, đăng ký đánh giá transfer **model cố định**:
áp dụng RF hiện tại lên120 mission M3/ga_rule seed1300..1329 sau khi cohort xong,
không fit/tune hoặc thay split/threshold. Các seed này tách hoàn toàn1200..1229.
Báo theo scenario/policy và pooled, bootstrap seed30, persistence và Critical support.
Đây là transfer sang seed/policy mới trong cùng hai họ scenario, chưa holdout họ hazard.
Không dùng kết quả để chỉnh model rồi báo lại như test độc lập.


## Kết quả device sensitivity và kiểm chứng giao diện

24 mission test/6 nhóm seed, không fit lại: perfect F1=.5293, configured=.5014,
stress=.4533, outage=.2443. Critical recall lần lượt65.52%,65.52%,51.72%,0%.
Configured p95 tuổi packet4.31s; stress7.30s. Delay phát packet1s không đồng nghĩa
quan sát luôn mới1s vì dữ liệu chỉ được lấy và đọc tại ranh giới hành động3–4s.
missing flag chỉ báo chưa từng có packet; packet cũ đã giữ lại được nhận biết bằng age.
Cần chính sách stale/missing/failsafe trước M4, không tin model khi observation outage.
Ảnh device_validation/device_shadow_trace.png đã kiểm tra trực quan; có script tái lập.

182 test pass. AppTest thực với cohort120 cũ và report AI: confusion matrix,
mission selector/trace, 0 exception. Dashboard HTTP health200 sau khởi động lại.
verification.json lưu bằng chứng này cạnh artifact AI. Web cảnh báo AI shadow,
không tự bật M4 khi xem mô hình. Source/ZIP và các archive đầu vào đều khớp hash.


## Kết quả GA động30 seed và transfer AI cuối

Cohort: data/scenarios_output/research_evaluation_20261030T101549_302773Z_3d67997f/.
120/120 run, Python errors0, read errors0, source_unchanged=true, source ZIP/hash khớp.
Giữ đúng seed1300..1329, GA80x150/early-stop30 và4 worker. Có report/statistics,
paired CSV, archive_audit.json, script audit tái lập và ga_dynamic_tradeoff.png.

S02:30 cặp M3/ga_rule giống toàn bộ telemetry khi bỏ run_id; weighted coverage
55.79±8.92%, risk0. S03: M3 weighted coverage73.52±5.43%, ga_rule68.97±7.45%;
paired delta -4.56±4.16 điểm phần trăm. Mean sampled risk0.015001±0.007955 xuống
0.003086±0.004285; paired delta -0.011915±0.008532. Fitness tăng0.01866, tức kém hơn
với trọng số đã chốt. Quãng đường trung bình5182.43m so với5181.60m và năng lượng
61.8261 so với61.8068Wh; không diễn giải chênh đường nhỏ khi coverage đã giảm.
Đây là gói chính sách chọn mục tiêu/routing theo risk hiện tại + trigger sửa đoạn +
đường về, không tách riêng công của mỗi trigger và tuyệt đối chưa phải lợi ích AI.

Audit49.006 hàng: vị trí hợp lệ, coverage/weighted coverage, wind công thức, risk,
đồng hồ, energy từng move/scan/hover, dự trữ đường về, summary và cùng khởi tạo GA.
Tất cả về trạm, pin cuối thấp nhất16.003722Wh >=16Wh reserve. S03 có16 repair ở8/30
mission (7 mission1repair, 1mission9repair), 6 fallback đường về. Max repairCPU43.58ms,
không vượt delay1s. M3 total planning wall mean±SD S02=55.90±12.70s,
S03=63.96±15.64s; chưa phù hợp chạy lại toàn GA online. Không coi khác latency cohort
cũ là cải thiện thuật toán: seed/tải máy và quần thể hiệu dụng khác nhau.

### Phát hiện chất lượng bản đồ

Seed1328 chỉ có9 ô trống tới được từ base, trong khi29 seed khác có1385..1407 ô.
Nguyên nhân mô hình hiện chuyển mọi ô không nối với base thành vật cản, nên base
bị cô lập có thể tạo nhiệm vụ rất nhỏ. Vẫn giữ seed1328 và4 run tương ứng trong
primary statistics; không thay hoặc loại seed sau khi nhìn kết quả. Cả4 run completed
đều là seed này;116 run còn lại returned_early. Chỉ1/30 cặp/scenario đạt coverage90%,
chính là bản đồ9ô, nên quãng đường tại90% chưa có giá trị kết luận nhiệm vụ quy mô đầy đủ.
Chỉ29/30 mission/scenario đi qua mốc30s và120s; seed1328 kết thúc trước hazard/gió đạt cận.
Đợt sau cần đăng ký chất lượng bản đồ/diện tích liên thông và version generator mới
trước khi sinh seed, không sửa âm thầm cohort hiện tại để làm đẹp kết quả.

### Transfer model cố định: không đạt

AI artifacts ga_transfer_validation/:48.055 mẫu từ120 mission/30 seed mới, không fit
lại, không thay threshold; model và archive hashes đều giữ nguyên. RF macro-F1=.2931,
trong khi persistence=.3698. RF accuracy91.71% vẫn bỏ sót17/17 Critical: recall0.
17 mẫu Critical đều ở M3/S03; ga_rule không có Critical support nên recall=null,
không phải100%. Seed-bootstrap30, F1 CI95% [.2813,.3066]; Critical CI[0,0] trên196
bootstrap sample có positive; bốn sample không có Critical không được coi là hoàn hảo.
Đây là dấu hiệu thiếu khả năng chuyển policy/đầu vào, không chỉ vấn đề nhiễu cảm biến.
Không huấn luyện lại trên bộ transfer rồi gọi cùng dữ liệu đó là test độc lập.

### Công việc ưu tiên kế tiếp

1. Sửa hợp đồng chất lượng bản đồ trước cohort mới, giữ nguyên cohort hiện tại.
2. Định nghĩa lại thông tin dự báo: history risk chỉ quá khứ, chất lượng/tuổi quan sát,
   và đoạn route đã biết tại thời điểm quyết định. Không đưa quỹ đạo thực thi tương lai
   hoặc lịch event chưa quan sát vào input. Hazard xuất hiện không có tín hiệu báo trước
   không thể được suy ra chắc chắn từ local risk0.
3. Tách bài toán phát hiện nguy hiểm hiện tại và dự báo exposure tương lai; mở rộng
   development scenarios/vị trí/thời điểm nguy hiểm, gió và observation noise.
4. Chốt split theo mission/map/family, scenario-family holdout và đủ sự cố Critical
   độc lập; calibration, test mất quan sát và chính sách fallback khi dữ liệu cũ/thiếu.
5. Chỉ sau đó thử shadow online và đăng ký AI-versus-rule closed-loop M4, giữ cùng
   router/budget/nguồn quan sát và pin/coverage hiện tại để tách lợi ích ML.

Chưa UAV thật/SITL, faults pin/motor/GPS hay M4; người dùng chọn Python cho đợt này.
Backup ngoài thiết bị vẫn cần đích lưu. Không tự thay trọng số fitness để biến tradeoff
thành kết luận thắng. Web hiển thị cả failure transfer, không chỉ holdout ban đầu.
