# Step9 — hợp đồng AI môi trường quan sát chung, v2

Đăng ký02/11/2026 trước collection/train/test. M4 không tự bật.

## Target, giới hạn và quan sát

Target: max risk môi trường được lấy mẫu trên đường thực thi trong(t,t+15s].
Nhãn phụ thuộc policy; không là nguy hiểm nội tại, xác suất tai nạn hoặc giá của
đường ứng viên chưa bay. S04 vẫn Low về môi trường dù pin hỏng; luật pin/motor/GPS
và kiểm tra dự trữ tiếp tục hoạt động độc lập, AI không được phép phủ quyết.
Đuôi thiếu15s bị censor; ghi nguồn mission kể cả khi không có cửa sổ hợp lệ.

RiskObservation là cảm biến ảo gồm local packet và bản đồ risk broadcast có nhiễu,
latency1s/dropout2%. Không giả định UAV thật đã có khả năng quan sát bản đồ này.
Tại ranh giới hành động, ghi timestamp/packet timestamp, hash bản đồ đã nhận,
phần kế hoạch đang biết (tối đa8cạnh),13features trong observations.jsonl. Không lấy
đường bay thực thi tương lai hoặc lịch sự kiện chưa quan sát làm feature.
Warmup1s bị tính Wh. Khi packet thiếu hoặc cũ>10s, luật và ML cùng fallback; ML không
được gọi trên hàng stale/missing. Return/navigation/reserve hard rules vẫn giữ.
Feature lookahead8cạnh là thông tin kế hoạch, không đồng nhất với horizon nhãn15s.

Opt-in risk_observation làm row_rule dùng cùng bản đồ đã nhận cho goal/A*/repair/
return và cùng local/path feature để trigger. Luật oracle cũ vẫn tái lập khi không
bật opt-in; không gọi kết quả cohort cũ là so sánh ML công bằng.

## Provenance và chia tập đã khóa

Reader mới chỉ nhận v6/schema1/quality-v2 và sourcehash đã đăng ký. Hash thêm
observations.jsonl; lưu protocol, simulator hash, map version, family, status mỗi nguồn.
Cohort1600..1629 đã xem chỉ là development; không có route log thì replaylocal-only,
route_missing=1 và không đưa vào train/validation/calibration/test. Không bỏ filter
protocol hoặc giả tạo route bằng dữ liệu bay tương lai. APIv5 và model cũ giữ nguyên.

- Train:seed2000..2029, disk_onset/disk_pulse,2policy=120mission.
- Validation:2100..2129,cùng2family nhưng khácmap,120mission.
- Calibration:2200..2229,cùng2family nhưng khácmap,120mission.
- Test:2300..2329,familydouble_onset chưa dùng để fit/calibrate,60mission.

Mọi method/family chung seed nằm cùng split.30seed/family/split, tổng420missionmới.
Không tune theo test, không thay seed nếu thiếu class/khó bay. Onset/center/radius/
risk được sinh từ RNG ngoại cảnh đã đăng ký trong config, không phụ thuộc đường bay
hoặc vị trí nạn nhân. Test dùng hai vùng xuất hiện nối tiếp; development families
một vùng tồn tại hoặc một vùng biến mất. Đây là holdout family trong cùng simulator,
không phải generalization ra thế giới thực. Dataset cũ53.183mẫu vẫn giữ nguyên.

## Model, calibration và báo cáo

DT/RF/XGBoost dùng cấu hình cố định. Fit chỉtrain; sigmoid calibration chỉcalibration
mission; chọn model bằng validationmacroF1; lưu selection.json trước đánh giá test.
Các model còn lại cũng được báo test để so sánh, không chọn lại theo test. Nhãn4lớp;
training thiếu class thì báo lỗi dữ liệu, không bịa mẫu để đủ class.
XGBoost cài vào Python hiện tại3.4.1; sklearn1.8.0. Report lưu versions và sourceZIP.
Calibration dùng [FrozenEstimator/CalibratedClassifierCV](https://scikit-learn.org/stable/modules/generated/sklearn.calibration.CalibratedClassifierCV),
phải tách dữ liệu fit/calibration. XGBoost dùng [multi:softprob](https://xgboost.readthedocs.io/en/stable/python/python_api.html).

Đối chứng trên chính các packet: persistence và observed-route rule. Giữ feature
schema/latency/noise/fallback/target giống nhau; không gọi đây là một trial điều khiển.
Metrics: fixed4class macroF1, Criticalmiss/support, Brier/ECE, episode Criticalmiss,
medianleadtime và falsealarmeps/hour. Episode tính theo lần vào vùng sampledCritical,
không đếm mỗi hàng tương quan là một sự cố độc lập. CI resample theo nhómseed.
Chỉcác episode có cửa sổ đầy đủ góp metrics; lưu censor/missionstatus trongmanifest.

Gate cố định: Criticalrecall>=.95, High/Criticalfalsealarmrowrate<=.05,
>=10Criticalepisode có đánh giá, p95singlepacket<=100ms. Đây là ngưỡng nghiên cứu
tham chiếu, không chứng nhận. Báo stressstale/outage trên model đã khóa, khôngfitlại.
M4=false dù offlinegate đạt vì còn thiếu prospective closed-loop trial đăng ký riêng.
Nếu gatefail, báo chưa chứng minh lợi ích điều khiển; không ép mô hình yếu điều khiển
để tạo một kết quả so sánh. Coverage/energy/return của collection chỉ là baseline
row policies; không dùng nó để tuyên bố lợi ích AI chưa ra lệnh.

## File và lệnh

Các module mới: risk/observations.py (nguồn quan sát/rule/fallback), learning_v2.py
(reader/labels/calibration/metrics), scripts/run_risk_learning_v2.py (study/checkpoint),
configs/risk_learning_v2.yaml và tests/test_risk_v2.py. Controller chỉ opt-in theo config.

```powershell
python -B -m pytest tests/test_risk_v2.py tests/test_risk_learning.py -q -p no:cacheprovider
python -B -m pytest tests -q -p no:cacheprovider
python -B scripts/run_risk_learning_v2.py --config configs/risk_learning_v2.yaml
```

Mỗi study tạo thư mục mới với registration/sourceZIP/progress/raw missions/dataset/
models/report. Không ghi đè dữ liệu cũ; snapshot và sourcehash khóa trước collection.
Kết quả thực nghiệm đã ghi ở phần sau; không thay model hoặc threshold sau test.


## Kết quả đóng băng —02/11/2026

Study: `data/risk_dataset/processed/observed_v2_20261102T023803_dabc7001/`.
273testpass/132.48s,16focusedAItest pass trước collection; XGBoost3.4.1 đã cài.
420/420mission mới, không lỗi Python;210cặp cùng world/waypoint/state đầu.
Dataset236.198mẫu từ540nguồn (420mới+120seen-development),532nguồn có cửa sổ hợp lệ.
8missiontrain của seed2003/2020 kết thúc sớm do missing-observation fallback,
không đủ15s để gán nhãn; giữ trongmanifest/progress, không đổi seed hoặc tạo mẫu giả.
Vì vậy30seed train đã đăng ký nhưng chỉ28group có mẫu train. Val/calib/test giữ30group.

Classsupport theo thứ tự Low/Medium/High/Critical:
- Train:52051/1877/662/145,112mission có mẫu trong120đã đăng ký.
- Validation:56738/1817/684/197.
- Calibration:56643/1681/725/296.
- Test:22924/2581/1321/859 (27685hàng), familydouble_onset,60mission/30seed.
- Development:32696/1031/1066/204; không dùng để fit,calibrate,select hay test.

Bộ kiểm toán audit_completed_study.py xác minh240.956hàng telemetry,
202.967record quan sát, toàn236.198nhãn tươnglai bằng tính lại cửa sổ;
packet_time<=prediction_time, route bắt đầu ở vị trí hiện tại, featureCSV khớp log,
nguồn/sourceZIP/dataset hashes/split và model nạp lại khớp predictions.
CSV đọc float_precision=round_trip để bảo toàn ranh giới(t,t+15s] khi kiểm toán;
không thay dữ liệu hoặc model để xử lý sai số đọc timestamp.

### Chọn mô hình và test cùng packet

ValidationmacroF1 sau calibration:DT .733070,RF .819123,XGB .832614.
XGBoost được chọn và selection.json ghi trước khi tính test; không chọn lại theo test.
Sau đây là metric trên cùng test/packet/target, không phải trial điều khiển:
- decision_tree: macroF1=0.779597; Criticalrecall=90.92%, miss=78/859; falsealarmrowrate=1.435%; falsealarmepisodes/hour=11.415; Criticalepisodesmiss=4/128.
- random_forest: macroF1=0.825408; Criticalrecall=88.47%, miss=99/859; falsealarmrowrate=1.674%; falsealarmepisodes/hour=11.743; Criticalepisodesmiss=5/128.
- xgboost: macroF1=0.842164; Criticalrecall=86.96%, miss=112/859; falsealarmrowrate=1.368%; falsealarmepisodes/hour=9.649; Criticalepisodesmiss=4/128.
- persistence: macroF1=0.441413; Criticalrecall=21.42%, miss=675/859; falsealarmrowrate=2.031%; falsealarmepisodes/hour=11.210; Criticalepisodesmiss=60/128.
- observed_route_rule: macroF1=0.677944; Criticalrecall=92.20%, miss=67/859; falsealarmrowrate=5.383%; falsealarmepisodes/hour=24.760; Criticalepisodesmiss=4/128.

XGB vs observed-route rule: macroF1delta+.164220; pairedseedbootstrap95%
[+.145630,+.187563],200resamples/30groups. Đây là lợi ích dự đoán trên phân bố mô
phỏng đã chốt; không phải bằng chứng giảm risk hoặc tăngcoverage khi AI điều khiển.
XGBfalsealarmrowrate1.368% so rule5.383%; đổi lại missCritical112 so67.
MissCritical nghĩa là không gán đúng lớp3, có thể đã gánHigh; không đồng nhất112mẫu
với112tai nạn hoặc112sự cố độc lập.

Calibration sigmoid trên nhóm riêng: XGB Brier .086946, ECE .012393.
P95singlepacket5.164ms, đo inferencePython, không gồm toàn bộ sensor/router/dynamics.
Criticalepisode128 là các lần vào sampledCritical trong mission; CI vẫn resample30map
seed để giữ phụ thuộc, không coi128episode là128sự cố độc lập ngoài thực tế.
XGBmiss4/128episode, medianleadtime14.461s trên cửa sổ15s hợp lệ. Leadtime bị giới hạn
bởi horizon lấy mẫu và phản ánh cảnh báo mô phỏng, không bảo đảm cảnh báo UAV thật.
Outage/stale cùngfallback và khônggọiML trên hàngkhôngfresh; không gọi việc luônbáo
Critical trong outage là mô hình dự đoán tốt. Stressreport giữ falsealarm thực tế.

### Giới hạn chuyển policy và kết luận gate

Testrow_order có828Criticalrows trong25mission/25seed, XGBrecall88.41%.
Testrow_rule chỉ31Criticalrows trong6mission/6seed, XGBrecall48.39%.
Phân bố Critical rất lệch giữa policy; không dùng F1pooled để tuyên bố transfer đã xong.
Mô hình mới chưa được kiểm chứng trên GA; không so trực tiếp F1mới với .2931cũ như
một cải thiện GA vì feature/quan sát/family/phân bố đều thay đổi.

GateCriticalrecall>=95% KHÔNG ĐẠT: thực tế86.96%, CIgroupbootstrap
[79.63%,92.27%]. Không đổi gate sang episoderecall sau khi thấy test, không chọn lại
DT chỉ vì DTrecall cao hơn trên test. M4 vẫnfalse, mission_benefit_demonstrated=false.
Không chạy một trial điều khiển chưa đạt gate; chưa có bằng chứng lợi ích nhiệm vụ.
Tập2300..2329 đã được mở; phát triển mới phải dùng development và testcohort mới.

### Cách đọc artifact và tái lập

- registration.json/source_snapshot.zip: thiết kế,case registry,source khóa trước chạy.
- progress.json và missions/: giữ420attempts, metadata/environment/telemetry/trace/
  observations cho từng run. Đây là baseline collection, không run doAIra lệnh.
- dataset/manifest.json,dataset.csv: nguồn/hashes/split/target/feature schema/classsupport.
- models/selection.json,3joblib,shadow_predictions.csv,model_card.md: calibration và
  lựa chọn trước test, dự đoán khóa.
- report.json: cả3model+2rule, metrics/probability/calibration/gates/stress.
- audit.json,predictive_delta_ci.json,baseline_mission_outcomes.csv,verification.json:
  kiểm toán,CI và kết quả missionbaseline; không gọiCSVbaseline là lợi íchAI.
- requirements-runtime.txt: snapshot phiên bản đã chạy để cài trước khi tái lập;
  pipelinev2 cần sklearn cóFrozenEstimator (đợt này1.8.0),XGB3.4.1.

Đã giải quyết hợp đồngv6/target/quan sát chung/splitfamily/calibration/model comparison.
Kết quả khoa học chưa đạt gate an toàn đã đăng ký và chưa có lợi ích điều khiển được
chứng minh. Bước tiếp theo là cải thiện trên development/thu Critical đủ theo policy,
rồi đăng ký prospective shadow/AI-versus-rule mới; không tune trên testđãxem.
