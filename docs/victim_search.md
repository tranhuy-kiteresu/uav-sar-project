# Nhánh tìm kiếm nạn nhân S01 — đăng ký 05/11/2026

## Phạm vi trước hạn11/11

Nhánh opt-in victim-belief-search-s01-v1 so sánh m2 với belief_search trên S01
không gió, không sự cố. Cả hai dùng cùng thế giới, pin80Wh/dựtrữ20%, bán kính1ô,
quét1s/bước, P_D=.85giảđịnh và thời hạn900s mô phỏng. Đây là thời hạn tham chiếu,
không phải quy định SAR thực tế. Không thay fitnessv3, GA, mô hình gió hoặc bậtM4.

Thay đổi chính là lựa chọn vùng tìm kiếm. m2 giữ thứ tự zíc-zắc mọi ô trống rồi bỏ
mục tiêu đã được quét; belief_search xếp mọi tâm quét khả thi theo độ lợi phát hiện
kỳ vọng tại điểm đến trên Wh của đường nối được định giá. Độ lợi trên đường đi
chưa được dự báo vào điểm xếp hạng; các quan sát thực trên đường vẫn cập nhật niềm tin.
Không gọi heuristic này là nghiệm tối ưu toàn cục.

## Hợp đồng thuật toán và quan sát

- Belief độc lập theo ô, khởi tạo từ số lượng/prior vùng đã công bố. Không nhận env
 hoặc danh sách vị trí nạn nhân. Các prior này chưa điều kiện hóa đúng ràng buộc
 số lượng cố định/khoảng cách tối thiểu của bộ sinh; đó là xấp xỉ phải báo cáo.
- Quan sát âm cập nhật Bernoulli: b_new=b*(1-P_D)/(1-b*P_D). Ô có phát hiện mới được
 loại khỏi khối xác suất nạn nhân chưa tìm thấy. Chỉ dùng phát hiện thực đã nhận.
- Không loại một vùng chỉ vì scanned=true. Quét tại chỗ được tính đủ hover/time;
 kiểm ngân sách điểm đến+đường về+dựtrữ và deadline trước khi lựa chọn.
- Tính đường nối hình học như baseline, định giá cùng EnergyModel/WindBudget.
 Không bật energy-aware dưới gió đang có hạn chế, không cam kết tối ưu có turn cost.
- Điều kiện dừng: không còn độ lợi đạt ngưỡng tối thiểu có thể chi trả, hạn quyết
 định, hoặc hạn pin/thời gian. Ngưỡng1e-4 là cutoff heuristic, không phải cam kết
 xác suất tìm thấy toàn bộ nạn nhân.
- Dự trữ16Wh là sàn cộng thêm chi phí đường về, không phải16Whđược dùng hai lần.
- Thời gian mô phỏng gồm bay/quét như trước. CPUwalllatency báo riêng; thời gian
 tính chọn vùng trong chuyến chưa được mô hình hóa thành chi phí hover thiết bị.
 Do đó deadline900s chỉ là đảm bảo ngân sách trong mô hình hành động hiện tại.

Sensor seed = environment seed+200000; planner seed đăng ký độc lập. Trong nhánh
mới, draw lấy SHA-256 của(sensor_seed,victim_id,position,visit_index_at_position).
Thứ tự gọi RNG tại vị trí khác không làm đổi cùng cơ hội này. Không khẳng định
hai quỹ đạo khác nhau có cùng kết quả phát hiện, hoặc cơ hội khác thời điểm dưới
thời tiết động có thể dùng hợp đồng này. Chỉ triển khai S01cốđịnh P_D; guard từ chối
S03/S04/gió/faults hoặc phương pháp khác trước khi tạo archive.

P_Dvà cảm biến là tổng hợp; không có mô hình che khuất, ảnh camera, báo giả hoặc
calibration thiết bị thật. GTvẫn tồn tại ở environment.json để evaluator kiểm tra,
không truyền vào BeliefSearch. Sensor mô phỏng có quyền truy cập GTđể sinh phát hiện.

## Dữ liệu và chỉ số

CSVschema1 và artifact nền giữ nguyên. Mỗi run mới thêm scan_events.jsonl:
- scan_index, thời gian, vị trí và số lần quét tại vị trí;
- footprint, xác suất phát hiện giả định, các phát hiện mới đã quan sát;
- phase/telemetry_step, pin hiện tại/dự trữ, coverage/risk;
- dự đoán chi phí hành động/chi phí về sau hành động, gia số D/T/E thực.

Summary ghi hash sidecar, search_metrics và legacy_fitness_reporting_only=true.
Tỷ lệ tìm thấy = số victimIDduynhất phát hiện / số nạn nhân thực được sinh.
Thời gian phát hiện đầu tiên không có dữ liệu được đểnull và gắn censored=true.
Các mốc25/50/75/100% ghi thời gian, Wh và quãng đường khi đạt; không đạt đểnull.
Rủi ro tích lũy là proxy lấy risk ở ranh giới trái nhân dt; S01risk=0.

Trạng thái completed/returned_early vẫn theo hợp đồng coverage+return cũ.
returned_early không có nghĩa tự động thất bại theo mục tiêu tìm nạn nhân mới;
đọc victim_found_ratio cùng returned_with_reserve và trạng thái lỗi. Không dùng
fitnesscoverage cũ để chọn thắng cho nghiên cứu này.

Runner bổ sung search_report.json với từng lần thử, mẫu số gồm lỗi, số outcome
thiếu, cận tỷ lệ khi cho thiếu=0/1, mean±sampleSD, các cặp và bootstrap theo seed.
Thời gian phát hiện chỉ trên tập đã phát hiện không được dùng để tuyên bố thắng
mà bỏ qua các chuyến không phát hiện. Hiện báo null/censor từng run, chưa ước lượng
đường cong sống còn tổng thể. Báo cáo tổng hợp cũ còn được giữ để tương thích.

## Đăng ký và lệnh chạy

Cấu hình: configs/experiments_search.yaml.
- Pilot95010/95011:2seed×2policy=4chuyến. Chỉ kiểm tra tích hợp, không chứng minh ưu thế.
- Evaluation5100..5129:30cặp/60chuyến S01. Chưa được chạy khi chỉ có pilot.
- Validation5200..5229:30cặp độc lập, để nguyên chưa mở; không dùng tune rồi gọiholdout.
- Giữ mọi lỗi và seed, không thay thế bản đồ hoặc seed theo kết quả.

```powershell
python -B -m pytest tests -q -p no:cacheprovider
python -B scripts/run_research.py --config configs/experiments_search.yaml --mode pilot
# Chỉ sau khi chốt code/config và kiểm tra pilot:
python -B scripts/run_research.py --config configs/experiments_search.yaml --mode evaluation
# Giữ validation chưa mở nếu chưa đến vòng kiểm tra độc lập:
# python -B scripts/run_research.py --config configs/experiments_search.yaml --mode validation
```

Mỗi lệnh tạo cohort UTC+UUID, manifest trước chạy, ZIP nguồn, progress theo từng
attempt và search_report.json. Không ghi đè bộ dữ liệu cũ. Metadata primary_metric
phải là victim_found_ratio và methods phải đúng[m2,belief_search]. Công cụ chặn
pilot thiếu một nhánh trước khi tạo thư mục. Thí nghiệm evaluation chỉ là bằng
chứng S01 trong mô phỏng; chưa suy rộng sang gió/sự cố/UAVthật.

## Kiểm chứng cần giữ

Test âm tính/positive/dedup quan sát, cùng cơ hội có cùng sensor draw, quét tại chỗ
có phí, giới hạn pin và deadline, snapshot ghép cặp, GTkhông trong APIpolicy,
chi phí dự đoán/thực thi, outcome bịcensor và scanlogtừngphần khi lỗi.
Bản đồ phản ví dụ78ô được kiểm tra với P_D=1 và ngân sách lớn: nhánh mọi tâm quét
phủ đủ78ô, gồmô(7,4). Đây là test thiết kế, không phải hiệu quả cảm biến P_D=.85.

## Việc ngoài phạm vi nhánh này

Gióvector/động lực học/turn-state routing, tối ưu năng lượng toàn đồ thị dưới gió,
điểm hạ cánh thay thế, thu dữ liệu cảm biến thật và M4điều khiển vẫn còn lại.
Cần một protocol mô phỏng mới rồi mới đối chiếu năng lượng giữa các phiên bản.
Không tăng P_D/bánkính/pin hoặc hạ dựtrữ để làm đẹp số liệu.


## Bằng chứng pilot và lịch sử lỗi triển khai

Suite cuối:285test pass/123.42s;9testnhánh tìm kiếm pass/10.28s, gồm chạy CLI thật.
Pilot hợp lệ:data/scenarios_output/research_pilot_20261105T022513_611920Z_d4217a29/.
4/4returned_early với dựtrữ, dưới900s;1170scan được audit, sai khácD/T/Etốiđa1.14e-13.
Haiworldpair khớp;1cơhội sensor chung đủ điều kiện được đối chiếu, và toàn bộ trial
sensor trong1170scan được tính lại từ key. ZIP/source/sidecarhash được xác nhận.
M2tìm0/8và3/8; belief_search tìm6/8và7/8. E tương ứng35.71–35.88Wh, không chứng
minh giảmWh. CPUplanning tổng nhánh mới4.86–5.49s, tách khỏi đồng hồ mô phỏng.
Đây là pilot2seed, không phải chứng minh ưu thế; xem collection_audit.json và
search_report.json. Nghiệm tối ưu toàn cục/thời gian thực chưa được xác nhận.

Pilot lỗi ban đầu vẫn giữ nguyên:
data/scenarios_output/research_pilot_20261105T022105_233633Z_935062ad/.
Cấu hình thiếupilot_methods khiến runner kếthừaM3;2attempt bịguardtừchối trước bay,
không tạo missionarchive. Đã thêm khai báo haiarm và testCLI/chặntrước tạo cohort.
Đây là lịch sử lỗi kỹ thuật, không phải kết quả haiarm được thayseed hay xóa lỗi.


## Evaluation đã thực hiện sớm sau khi pilot đạt —05/11/2026

Cohort:data/scenarios_output/research_evaluation_20261105T022836_021760Z_f5a1b512/.
Đủ30cặp/60run,seed5100..5129, khôngthayseed/khôngtune saupilot,0lỗi Python/read.
Sourcehashgiữ nguyên vàZIPnguồnkhớp. Auditđộc lập17573scan/17663telemetryrows,
6trial sensor chung đủđiềukiện và mọi sensortrial được tính lại từkey; sai khác
D/T/E từng hành động tối đa1.14e-13. Cả60vềtrạm với dựtrữ/trong900s môphỏng,
đều returned_early theo định nghĩa coverage cũ, không gọi là60completed.

Mean±sampleSD, mỗi nhánh30mission:
- M2: tìm1.50±1.11/8người, tỷ lệ18.75±13.83%;35.774±.071Wh;
 3023.50±12.82m;897.63±1.74s môphỏng;coverage20.38±1.76%.
- belief_search:tìm6.47±1.04/8người,tỷlệ80.83±13.02%;35.852±.062Wh;
 3041.97±17.74m;899.23±1.37s môphỏng;coverage39.46±4.64%.
- Chênh tỷ lệ tìm thấy ghép cặp+62.08điểm phần trăm; bootstrap95%theoseed
 [54.58,69.17]điểm phần trăm. CIcó giá trị trong cohort/môhình giảđịnh này.
- Nănglượng tăng.078Wh và đường tăng18.48m trungbình; không kết luận giảmWh hoặc
 coverage tối thiểu. Điểm cải thiện là tìm nhiều nạn nhân hơn ở ngân sách gần nhau.
-4M2mission không phát hiện được nạnnhân được giữ dạngcensored, không gánthờigian0;
 belief_search0/30censored. Không so thời gian đầu tiên chỉ trên các ca tìm thấy.
- CPUplanning tổng mỗi mission:M2.0505±.0333s;belief_search6.995±.851s dưới2workers.
 Đây không phải latency mỗi quyết định, không tínhvào clock900s và chưa đảm bảo
 realtime trênUAV. Chưa chứng minh globaloptimality hoặc lợi ích M4/RiskAI.

Xem search_report.json (tỷlệ/paired/censor/denominator) và collection_audit.json
(auditvàchỉsốchi tiết). Bộ evaluation này đã được mở; sau khi sửa policy không
coi5100..5129 làholdoutchưađụng. Validation5200..5229 vẫnchưachạy/chưamở.
Cần đối chứng prior sai, P_Dkhác vàmôi trường động trước khi suy rộng kết luận.

Trong web, chọn Bộ thử nghiệm ngày05/11có60chuyến. Chiếnlược mới hiển thị là
“Tìm kiếm theo xác suất nạn nhân”. Chỉ số nghiên cứu chính nằm ở search_report;
fitness/coverage trong web vẫn là chỉ số phụ của hợp đồng cũ.


## Giải thích KPI0 và vềtrạmsớm —07/11/2026

Ảnh người dùng đang chọn cohortfaults_quality_evaluation_20261101_v2,120chuyến,
khôngphảicohortbelief_search mới. Dashboard mặcđịnh ưu tiên cohortfaults_quality
nếu có, và chỉđọc dữliệu cũ. Hai phương pháp trong cohort này làrow_order/row_rule,
khôngphảim3GA. Dashboardđếmstatuscompleted rồi gắn nhãnHoànthànhnhiệmvụ.
Controllerđịnhnghĩacompleted=quétmọiôtrốngvàvềbase; khôngdùngtỷlệnạnnhân.
Nhãn KPIvìvậy quá tổngquát đối với mục tiêutìm nạnnhân mới. Không được đổi status
hoặc sửa dữliệu cũ để che0; cần diễn giải/đổi nhãn thànhphủkínvùngvàvềtrạm,
và trìnhbàyriêng tỷlệpháthiện/vềvớidựtrữ/lýdodừng.

Đọc lại đúng120run:89return_reserve_triggered,30battery_fault_return,
1replan_limit_return;120returned_earlyvới dựtrữ. S03row_ordercoverage33.85%,
E63.865Wh/pincòn16.135Wh;row_rulecoverage28.76%,E63.066Wh/pincòn16.934Wh.
S04row_ordercoverage10.37%,E63.529Wh;row_rulecoverage3.20%,E7.949Wh,
pincòn72.051Wh. S04luậtvềngaykhidrainfactor>1sau90s là nguyênnhân quayvềkhipin
cònnhiều; khôngphảipinđãcạn. Chưatốiưutìmkiếmtiếpsausựcố. S03vòngtránhvùng
nguyhiểmtăngchặngđinối;1run đạt10replan rồi về. Không có deadline900strongcohortnày.

Riêng S01mới:30M2dừngreturn_time_budget_triggered;30beliefdừng
belief_no_affordable_gain (khôngcònmục tiêuđạtgaintrongngânsách/thờigianvàđườngvề).
Thờigiankếtthúctrungbình897.63/899.23s;pin44.23/44.15Wh. Đây không phải thiếu pin.
5/30beliefmission tìmđủ8/8nạnnhân nhưng vẫnreturned_earlydo chưaquét100%.

Kiểmtra khảthi phủvùng S01:1390..1412ôtrống,cells10m,speed5m/s,quét1s,
footprintcrossradius1 gồm tối đa5ô. Mọi bước kề8hướng chỉthêm tối đa3ôchưaquét,
đãđối chiếucácphép dịchfootprint. Mỗibước mấtítnhất3s khi khônggió.
Vìvậy cầnítnhấtceil((N-5)/3)=462..469bước, tức1386..1407s chỉtheocậndướilýtưởng.
Deadline900s chỉcho tốiđa300bước, nêncoverage≤905/N=64.09..65.11%.
Dođó chỉtiêu100%coverage+return bấtkhảthi trong hợpđồng900s hiện tại dùđổi thuậttoán.
Đây là cậndưới cầnthiết, chưa đủcho đườngvề/vật cản; không chứngminhpin80Whđủ
haykhôngđủ cho mọibảnđồ. Tăngdeadline khôngtựđộngbảođảm phủkín trongngânsáchpin.

Khohiệncó33completed:29demobảnđồ10x10(80..90ôtrống) và4legacy40x40chỉ9ôtrống.
Khôngdùng các ca này chứngminhđã phủđủbảnđồ40x40chuẩn. Mỗirunhiệntạilàmộtlần
cấtcánh; chưa có sạc/thaypin rồi tiếp tụcphủvùng qua nhiều sortie.

Ràsoát này chỉđọcsource/artifacts vàtínhcậndướitừhợpđồng môphỏng; khôngchạy lại
mission, khôngđổiKPI/status/dataset vàkhôngtune trên evaluationhoặc mởvalidation.
