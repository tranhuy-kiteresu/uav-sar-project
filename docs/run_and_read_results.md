# Chạy chương trình và đọc kết quả —02/11/2026

## Tiến độ và phạm vi báo cáo

Ước lượng quản lý khoảng80% cho prototype nghiên cứu mô phỏng Python. Đây không phải
phần trăm được tính bằng sốtest hoặc sốfile. Nền mô phỏng/lưu trữ/web/research đã có;
AIoffline có kết quả nhưngCriticalrecall chưa đạtgate và M4chưa được kiểm chứng.
Còn9ngày đến11/11/2026. Kịp báo cáo mô phỏng nếu đóng băng scope, hoàn thiện báo cáo,
slide, demo và backup. Không cam kết hoàn tấtM4an toàn hoặcUAVthật trong thời gian này.

Lịch đề xuất:
- 02–03/11: chốt kết luận/phạm vi và chọn artifact minh họa, không tune trên testđãxem.
- 04–06/11: hợp nhất báo cáo, assumptions, phương pháp, protocol, kết quả/tradeoff/limits.
- 07–08/11: slide và video demo dự phòng từ đúng artifact đã khóa.
- 09–10/11: tập bảo vệ, kiểm tra lệnh trên máy, backup và kiểm tra đọc lại dữ liệu.
- 11/11: nộp/bảo vệ theo yêu cầu môn học.

FileWord đã có, chưa rà soát nội dung cuối trong lượt đánh giá này; slide chưa có.
Nếu rubric bắt buộc AIclosed-loopM4 thì tiêu chí đó hiện chưa hoàn thành; phải trình
bày rõ với giảng viên thay vì gọi shadow là hệ thống tự điều khiển.

## 1. Mở đúng thư mục và Python

PowerShell:

```powershell
$projectRoot = 'D:\Dự Án CNTT\uav-sar-project\uav-sar-project'
Set-Location -LiteralPath $projectRoot
python --version
python -c "import sys; print(sys.executable)"
python -c "import sklearn, xgboost, streamlit; print('sklearn', sklearn.__version__, 'XGBoost', xgboost.__version__)"
```

Môi trường đã kiểm chứng làPython3.12.7, sklearn1.8.0 vàXGBoost3.4.1. Không bắt buộc
cài lại khi máy đang chạy đúng. Nếu tái lập trên môi trường mới, cài snapshot dependency
đã lưu cùngstudy; v2cầnFrozenEstimator nên không dùng sklearnquácũ:

```powershell
$aiStudy = Join-Path $projectRoot 'data\risk_dataset\processed\observed_v2_20261102T023803_dabc7001'
python -m pip install -r (Join-Path $aiStudy 'requirements-runtime.txt')
python -B -m pytest (Join-Path $projectRoot 'tests') -q -p no:cacheprovider
```

273test pass là lần kiểm chứng gần nhất132.48s, không phải chỉ số chất lượngAI.
Nếu mở PowerShellmới, cần khai báo lại projectRoot hoặc chạy lại blockđầu.

## 2. Demo nhỏ, chạy nhanh

```powershell
$demoScript = Join-Path $projectRoot 'scripts\run_demo.py'
$smokeConfig = Join-Path $projectRoot 'configs\experiments_smoke.yaml'
$demoRuns = Join-Path $projectRoot 'data\scenarios_output\manual_demo'
python -B $demoScript --config $smokeConfig --method m2 --seed 42 --runs-dir $demoRuns
```

Script chạy xong sẽ inrun_id,directory,status,reason,distance_m,coverage vàreturned_to_base.
Đây là smoke10x10 để hiểu luồng, không phải benchmark40x40. Mỗi lần chạy tạo thư mục
run_idmới, không ghi đè. Đổi --methodthànhgreedy,m1,m2,m3 để chạy các chính sách:

- greedy: chọn mục tiêu gần theo trọng số ưu tiên, A*nối đoạn; mốc demo phụ.
- m1: thứ tự điểm quét ngẫu nhiên; seedplanner chỉ có tác dụng khi policy dùngRNG.
- m2: quét zíc-zắc theo hàng, A*nối giữa các điểm.
- m3: GAchọn/tối ưu tourwaypoint, A*nối đoạn; không đảm bảo fullcoverage/globaloptimum.
- row_order: thứ tựrow-endpoint cố định, khác m2quét mọi ô.
- row_rule/ga_rule: thêm luật re-plan; chưa phảiM4dùngAI.

Trong smoke, GA8x4là cấu hình kiểm tra; không so với kết quảresearchGA80x150để kết luận
hiệu quả. M3có thểplan_exhausted khi còncoverage vì waypointtour hữu hạn.

## 3. Mở web xem mission và so sánh

Sau demo, dùng cùngPowerShell:

```powershell
python -m streamlit run (Join-Path $projectRoot 'dashboard\app.py') --server.address 127.0.0.1 --server.port 8501
```

Mở http://127.0.0.1:8501/ bằng trình duyệt. Nếu8501đang có server thì mở ngay URL,
không khởi động server thứhai trùngport. Ctrl+C trong terminal để dừng server.
Muốn chạy thêm demo khi web đang chạy thì mởPowerShellthứhai và khai báo lạiprojectRoot.

Giao diện mới có bốn mục, toàn bộ tên hiển thị được diễn giải cho người xem:

1. **Tổng quan:** chọn Bộ thử nghiệm ở thanh bên; lọc Bối cảnh, Chiến lược,
   Kết quả nhiệm vụ và Bản đồ. Các thẻ phân biệt hoàn thành với chỉ về trạm.
   Sáu chuyến được trình bày mỗi trang; Tải kết quả đang xem xuất đúng bộ lọc.
2. **Khám phá chuyến bay:** chọn chuyến theo tên chiến lược và bản đồ. Xem kết quả
   cuối, kéo thanh thời gian để xem lại đường đã bay/vùng đã quét/nguy hiểm tại mốc đó.
   Đồ thị pin và bao phủ thể hiện cả chuyến, gồm chặng về; CSV dùng đơn vị trên nhãn.
   Mở Diễn biến sự cố và quyết định để đọc câu chuyện thay đổi đường bay.
3. **Đối chiếu chiến lược:** A là mốc, B là phương án đối chiếu. Mặc định ưu tiên B
   cùng điều kiện đã đăng ký của A. Đọc đồng thời đường, thời gian, năng lượng,
   bao phủ và phơi nhiễm nguy hiểm. B trừ A là chênh lệch tuyệt đối, bao phủ tính bằng
   điểm phần trăm. Cảnh báo xuất hiện khi không ghép cặp; khác bản đồ không chồng đường.
4. **Đánh giá AI:** tự đọc bản đánh giá observed-v2 mới nhất; mô hình được chọn trên
   tập xác thực. Đồ thị đối chiếu F1, nhận đúng nguy kịch và báo động nhầm với luật
   cùng nguồn quan sát. Thể hiện rõ bỏ sót Critical và M4 chưa được cho điều khiển.
   Kết quả AI thuộc bộ dữ liệu riêng, không thay đổi theo bộ lọc các chuyến bay.

Mặc định chọn bộ đối chứng vùng nguy hiểm và sự cố pin gồm 120 chuyến, 30 bản đồ,
S03/S04 với quét theo hàng và quét có luật ứng phó. Chọn Bản đồ 01 để xem bốn chuyến
của cùng seed môi trường trong bộ này; chọn thêm Bối cảnh để còn một cặp.
Số thứ tự bản đồ/chuyến chỉ là tên hiển thị trong bộ thử nghiệm, không phải mã seed.

Các chuyến demo mới lưu vào manual_demo xuất hiện thành một bộ riêng sau khi nhấn
**Cập nhật danh sách**. Web không yêu cầu người xem nhập đường dẫn, không hiện mã
nguồn, JSON hoặc bảng telemetry thô. Kho gốc lấy từ experiments.output_dir trong
configs/experiments.yaml. Đổi nguồn gốc là cấu hình của người phát triển, không phải
thao tác cần thiết cho người xem. CSV xuất từ web có tên cột tiếng Việt và phần trăm;
artifact JSON/CSV nghiên cứu ban đầu giữ nguyên schema, không bị viết lại.

Dashboard dùng Streamlit>=1.66 và Altair>=6.3,<7; môi trường hiện tại đã có các phiên
bản này. research_app.py là giao diện nghiên cứu cũ, không phải trang trình bày mới.

## 4. Demo sự cố S03/S04

```powershell
$dynamicConfig = Join-Path $projectRoot 'configs\experiments_faults_quality.yaml'
$s03 = Join-Path $projectRoot 'configs\scenarios\s03_bounded_danger.yaml'
$s04 = Join-Path $projectRoot 'configs\scenarios\s04_battery_drop.yaml'
python -B $demoScript --config $dynamicConfig --method row_rule --seed 9600 --scenario $s03 --runs-dir $demoRuns
python -B $demoScript --config $dynamicConfig --method row_rule --seed 9600 --scenario $s04 --runs-dir $demoRuns
```

S03thay đổi risk theo lịch; S04tăng tiêu hao pin2.5lần sau90giây mô phỏng. Hãy đọc
tracechuỗi sự cố→request→route→outcome, vị trí đầu đường mới, pin vàhashcoverage.
Đây là demo luậtv6 với cấu hình đã khai báo, không gọiAIv2hoặc tự bậtM4.

Đọc một run ngoàiweb:

```powershell
$latestRun = Get-ChildItem -LiteralPath $demoRuns -Filter metadata.json -File -Recurse | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
python -B (Join-Path $projectRoot 'scripts\inspect_run.py') $latestRun.DirectoryName
$summary = Get-Content -LiteralPath (Join-Path $latestRun.DirectoryName 'summary.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$summary | Select-Object status, termination_reason, returned_to_base, returned_with_reserve, distance_m, time_s, energy_used_wh, battery_wh, coverage, weighted_coverage, replan_count | Format-List
```

S05/S06dừng dẫn đường khi motor/GPS không đủ điều kiện, có thểexitcode1vàstatusfailed
đúng chính sách. Không có mô hình phục hồi/hạ cánh khẩn cấp; không che failed.

## 5. Đọc trạng thái và năm mục tiêu tối ưu

- completed: quét hết mục tiêu và vềbase. Không đồng nghĩa chỉchạmcoverage90%.
- returned_early: vềbase nhưng còn thiếucoverage; đọctermination_reason để biết pin,
  thời gian, hếtwaypoint, rủi ro hay thiếuquan sát. Đây không phảicompleted.
- failed: nhiệm vụ không kết thúc theo điều kiện vềtrạm; không đồng nghĩa Pythoncrash.
- error/interrupted: lỗi chương trình/bịngắt, dữ liệu có thểpartial.
- not_launched: không bay vì preflight; không gánfitnessbay thành0.
- returned_to_base: đã ởbase. returned_with_reserve: về với pin>=dự trữ; hai khái niệm khác.

Năm mục tiêu:
1. distance_m: mét đã di chuyển thực, gồm cả đường về; nhỏ chỉ có ý nghĩa khi nhiệm vụ
   vàcoverage tương đương. Bỏ cuộc sớm cũng tạo đường ngắn.
2. time_s: giây mô phỏng, gồm bay/quét/hover; không phải thời gian máy chạy script.
3. energy_used_wh: Wh tiêu hao; battery_wh là Wh còn lại, không phải phần trăm.
   Cấu hình tham chiếu80Wh,reserve20%=16Wh,ngân sách khả dụng64Wh. Pin còn72Whlà90%.
4. risk_mean/R_n: trung bình risk môi trường lấy mẫu theo quy ước đường thực thi,
   thang0..1; không phải xác suất rơi hay accuracyAI. Meanrisk thấp có thể đánh đổicoverage.
5. coverage: phần ô mục tiêu đã quét; .30=30%. weighted_coverage: trọng sốP1/P2/P3
   hiện3/2/1; không nhất thiết bằng tỷ lệ diện tích thường. Hai chỉ số phải đọc riêng.

FitnessF (thấp hơn tốt hơn, trong cùng protocol/weight/config):

```text
F = .20 Dn + .10 Tn + .10 En + .15 Rn + .45(1-Cw) + penalty
Dn = D/(D+5000m), Tn = T/(T+1200s), En = E/64Wh trong cấu hình80Wh/reserve20%
```

Penaltyphạt vi phạm. Đây là ưu tiên thiết kế đã khóa, không chứng minh tối ưu toàncục.
Không đổi weight trên testđãxem rồi soF như cùngbài toán. F1củaMLcàngcao tốt;
fitnessFcàngthấp tốt: hai tên gần nhau nhưng hoàn toàn khác mục đích.
Sốvictims_found là người tìm thấy trong mô phỏng, còn chịu detection_prob; không
đồng nhấtcoveragecao với tìm thấy tất cả nạn nhân.

Planning_latency_s là walltime máy tính. GAinitialplanning làoffline; online repair
có modeledhoverdelay1sđược tính pin. P95ML5.164mschỉ là suy luận model,
không phải tổng độ trễ sensor+router+control hoặc chứng nhận realtimeUAV.

## 6. Số liệu benchmark luật hiện tại

Cohortquality-v2:30seed/scenario/arm,120attempts,60cặp cùngworld;mean±sampleSD vàpairedCI
lưu trongpaired_report.json. Cả120returned_early, về đủreserve,0đạtcoverage90%.
D@90%vìthếnull/n_pairs0, không phải0m.

- S03row_order→row_rule: riskmean .055141→.002463, weightedcoverage33.92%→28.76%.
  Fitness .565866→.578872 (xấu hơn theo trọng số hiện tại). Không gọi giảmrisk là thắng
  mọi tiêu chí. Một seed1602dừng vì giới hạn10replan, được giữ nguyên.
- S04: energy63.53→7.95Wh, weightedcoverage9.42%→2.68%, vì luật vềngay khi phát hiệnpin.
  Không có tăng tỷ lệ vềtrạm trong cohort này: cảhai30/30 mỗi kịch bản.

Meanlà trung bình30seed; sampleSDcho biết độ phân tán. PairedCI95%mô tả độ bất định
của chênh lệch cùngseed trong phân bố mô phỏng; không là cam kết an toàn thếgiới thực.

## 7. Xem kết quả AIv2 đã lưu, không train lại

TrongPowerShellđã có projectRoot:

```powershell
$aiStudy = Join-Path $projectRoot 'data\risk_dataset\processed\observed_v2_20261102T023803_dabc7001'
$aiReport = Get-Content -LiteralPath (Join-Path $aiStudy 'report.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$aiReport | Select-Object selected_model, offline_gates_passed, offline_gate_failures, m4_enabled, mission_benefit_demonstrated | Format-List
$aiReport.test_models_and_rules.PSObject.Properties | ForEach-Object {
    [PSCustomObject]@{
        Model = $_.Name
        MacroF1 = [Math]::Round($_.Value.macro_f1, 4)
        CriticalRecallPct = [Math]::Round(100 * $_.Value.critical_recall, 2)
        CriticalMisses = $_.Value.critical_misses
        FalseAlarmPct = [Math]::Round(100 * $_.Value.high_critical_false_alarm_rate, 3)
    }
} | Format-Table -AutoSize
```

Ý nghĩa:
- Target là phơi nhiễm MÔI TRƯỜNG tối đa được lấy mẫu trong15s tiếp theo; lớp0Low,
  1Medium,2High,3Critical với ngưỡng.30/.55/.80. Không phải risk tại thời điểm t.
- Lowvề môi trường không khẳng định pin/motor/GPS antoàn; chúng do hardrules xử lý.
- MacroF1: trung bìnhF1bốn lớp,0..1,càngcao tốt, không bị lớpLowđông che hoàn toàn.
- CriticalRecall: trong những mẫu nhãnCritical, tỷ lệ dự đoán đúngCritical.
- CriticalMisses: không gán đúngCritical; có thể dự đoánHighvà vẫn cảnh báo.
- FalseAlarmrowrate: trong nhãnLow/Medium, tỷ lệ dự đoánHigh/Critical; không phải
  phần trăm tấtcả cảnh báo là sai. Precision có mẫu số khác.
- FalseAlarmepisodes/hour: số đợt cảnhbáogiả/giờ nhiệm vụ mô phỏng trong phần cónhãn.
- Brier/ECE: chất lượng xác suất/calibration, thấp hơn thường tốt hơn trong cùngdata.
- Leadtime: thời gian cảnh báo trước sampledCriticalepisode, bị giới hạn cửa sổ15s;
  không chứng minh hệ thống vật lý báo sớm tương đương.

Kết quảXGBđã chọn bằngvalidationF1=.832614 trước test:
- TestmacroF1=.842164 so với observed-route rule=.677944.
- FalseAlarmrowrate1.368% so5.383%;9.649episode/hourso24.760.
- CriticalRecall86.96% so92.20%;miss112/859so67/859. Gate95%chưađạt.
- F1pairedCIđelta[+.145630,+.187563] theo30nhómseed; không là CIcủa lợi ích nhiệm vụ.
- Policyrow_ruletest chỉ31Criticalmẫu trong6mission,recall48.39%; còn vấn đềtransfer.
- M4=false,mission_benefit_demonstrated=false. Không chọn lạiDTtheo test hoặc đổigate.

Dataset236198hàng:train54735,val59436,calibration59345,test27685,development34997.
540nguồn gồm420missionmới+120seen-development;8missiontrainthiếu15sđược giữnguồn
nhưng không tạo mẫu,532nguồn cómẫu. Test60mission từ30seed, không phải60mapđộc lập.
859mẫuCritical không phải859sự cố độc lập.128episode làlầnvàosampledCriticaltrongmission;
bootstrapvẫn dùngnhómseedđể giữ tươngquan. Developmentkhôngfit/calibrate/select/test.

Các cột risk_prediction trong telemetry vẫn trống vì collection không dùngAIra lệnh.
Dự đoánshadow nằm ởmodels/shadow_predictions.csv; chất lượngmodel nằm ởreport.json,
kiểm toán ởaudit.json/verification.json. Đừng hiểu cộttrống là lỗi hoặc score0antoàn.

## 8. Khi nào mới chạy lại nghiên cứu/huấn luyện

Không cần chạy các lệnh dưới chỉ để xem kết quả. Chúng tạo nhiều run và study mới:

```powershell
python -B (Join-Path $projectRoot 'scripts\run_research.py') --config (Join-Path $projectRoot 'configs\experiments_faults_quality.yaml') --mode evaluation
python -B (Join-Path $projectRoot 'scripts\run_risk_learning_v2.py') --config (Join-Path $projectRoot 'configs\risk_learning_v2.yaml')
```

LệnhAIthu420mission, sinhdataset,fit3model,calibrate,selectvàtest; không phải nút chạyUAV.
Cấu hìnhhiện tái lập seedđãxem, không biến chúng thành testmới độclập. Mọi model/threshold/
policy mới cần đăng ký development/test mới; không tune để đạt95%trên2300..2329.

## 9. Kịch bản demo bảo vệ đề xuất,10–15phút

1. Nêu phạm vi mộtUAV2D/độcaocốđịnh/nănglượngthamchiếu, năm mục tiêu và giới hạn.
2. ChạyM2smoke để thấy mộtmission tạo artifact; mởwebđọc run vừa lưu.
3. MởS03/S04archive, chỉ event→decision→route→outcome/pin/coverage/hash.
4. Chọncặp cùngseed/scenario, giải thích tradeoff; không chọn tourngắn là thắng.
5. MởAIv2report:split/family/packetfairness,3model+rule,Criticalmiss vàgatefail.
6. Kếtluận: predictor cải thiệnF1/falsealarm trongtestmới nhưng chưa chứng minh control
  benefit,M4chưabật. Trìnhbày hướngpháttriểntrên development và testmới.

Chuẩn bị video/ảnhkếtquả dựphòng. Backup sourceZIP cùngdataset/models/rawmission ra
thiếtbịkhác; ZIPtrêncùngổmáy không phải backupngoàithiếtbị. Báocáo/slide phải dùng
đúngsource/protocol vàkhông gọi các missionbaseline làAIcontrol.
