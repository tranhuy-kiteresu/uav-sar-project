## English Word report based on the university template

- [x] Tạo bản Word mới 30 trang bằng tiếng Anh, giữ nguyên file mẫu.
- [x] 9 chương, 18 bảng, 8 hình tiếng Anh, 17 công thức chỉnh sửa được và 13 tài liệu tham khảo IEEE.
- [x] Cập nhật mục lục, danh mục hình/bảng và kiểm tra trực quan đủ 30 trang.
- [x] Đối chiếu hash 311 đầu vào cố định, 8 hình nhúng và file mẫu; không mô phỏng hoặc huấn luyện lại.
- [x] Giữ kết quả XGBoost chưa đạt; không khẳng định M4 hoặc UAV thật đã được kiểm chứng.
- [ ] Tác giả rà soát thông tin bìa, lời cam đoan và quy cách nộp của trường.
- [ ] Diễn tập thuyết trình và kiểm tra phục hồi bản sao lưu trên thiết bị khác.

## Báo cáo kết quả, giới hạn và chuẩn bị bảo vệ

- [x] Soạn docs/report/research_report.md, phân biệt hiệu quả tìm kiếm, chi phí đến mốc và chi phí toàn chuyến.
- [x] Soạn docs/report/limitations.md: vật lý/cảm biến giả định, phạm vi S01, thống kê ghép cặp, nhãn theo luật và Critical chưa đạt.
- [x] Soạn docs/slides/presentation_script.md: 10 phần, ngân sách đề xuất 12 phút, 12 câu hỏi phản biện.
- [x] Soạn docs/slides/demo_runbook.md: cặp seed đầu6100, thao tác web và sáu hình ngoại tuyến dự phòng.
- [x] scripts/build_research_report.py đối chiếu60run và dữ liệu AI, xuấtCSV/hình/manifesthash; không chạy mô phỏng, không retrain hoặc mở holdoutsearch.
- [x] Kiểm tra trực quan hình và biên tập lời giải thích; giữ nguyên201/806Critical thànhHigh,6/74đợt và3/54missionCritical bị bỏ sót toàn bộ mẫuCritical.
- [ ] Người trình bày diễn tập thật, ghi thời lượng và điều chỉnh độ dài lời nói.
- [ ] Sao lưu nguồn, dataset vàmodel sang thiết bị khác, kiểm tra đọc lại.
- [x] Chuyển nội dung sang Word theo mẫu đã cung cấp; bản mới đã kiểm tra 30 trang, Word cũ giữ nguyên.

## Chuẩn hóa tên bộ thực nghiệm nghiên cứu

- [x] Đối chiếu mục tiêu/phương pháp/giai đoạn trong manifest của các cohort.
- [x] Đặt mã nghiên cứu và tên chuyên ngành cho29 bộ hiện có, cùng nhóm chạy độc lập.
- [x] Bỏ ngày tháng khỏi nhãn giao diện; mã không đổi theo thứ tự danh sách.
- [x] Cấu hình nhãn tại configs/experiment_labels.yaml; giữ dữ liệu gốc để truy xuất nguồn.
- [x] 19 test dashboard pass/63,23s, gồm kiểm tra tên và chuyển bộ trên giao diện.
- [x] Cập nhật hướng dẫn chọn bộ SAR-P12-EVAL và quy ước trong docs/design.md.

## Kết quả triển khai đúng đề — 07/11/2026

- Bằng chứng và lệnh chạy: docs/assignment_implementation.md.
- Search: cohort assignment_evaluation_20261107_v1;60/60 runs,30 cặp, không lỗi,
  tỷ lệ tìm thấy77,5%→99,58%, thời gian đến50% mục tiêu giảm243,70s.
- AI: operational_v1/20261107T074324_080082Z_50d0dc11, test7600..7659 đã mở;
  chọnXGB theo validation, testF1=.9174, Critical recall=.7506. Không tune lại/test
  hoặc bậtM4. Nhãn theo luật nên không chứng minhAI hơn đối chứng.
- Validation search6200..6229 vẫn khóa. Dải risk7400 đã dùng cho fixture ban đầu
  giữ làm development; fixture mới độc lập với test chính thức.
- [x] Web thật+model thật: mở60 chuyến ~12,03s, cảnh báo và replayAI đạt;23 regression UI/AI pass không warning.
- Còn đóng gói báo cáo/slide, backup sang thiết bị khác và diễn tập trước03/12.

## Triển khai yêu cầu 21–26 — 07/11/2026

- [x] Chốt phạm vi mặt phẳng, P1/P2/P3 và hỗ trợ người điều khiển; hạn 03/12.
- [x] Thêm profile đúng đề, bảo đảm P1 có mục tiêu ẩn, P3 rỗng và bay qua được.
- [x] Đồng nhất target mask P1/P2 giữa baseline và fitness GA.
- [x] Thêm schema/nhãn vận hành hiện tại, pipeline DT/RF/XGBoost và panel khuyến nghị.
- [x] Regression simulator/dataset: 298 pass/161,91s; panel có kiểm thử riêng.
- [x] Pilotv2 và 60 chuyến/30 cặp6100–6129; audit đạt, lỗi pilotv1 giữ nguyên.
- [x] Dataset12.600 hàng/210 mission; DT/RF/XGB so luật; AI chưa tốt hơn luật.
- [ ] Giữ validation 6200–6229 khóa; hoàn thiện báo cáo/slide và backup thiết bị khác.

# Tiến độ

## Hiệu lực hiện tại —07/11/2026: hạn03/12 và đề gốc21–26

- [x] Người dùng xácnhận bối cảnhrừng/núi; sauđócungcấpđềgốcyêucầumặtphẳng2D,
 P1chắccó/P2cóthểcó/P3khôngcómục tiêu,searchtrajectory/hiệuquảtìmkiếm-thờigian,
 datasetvậnhànhUAVvàAIphânloại/cảnhbáo/khuyếnnghịchooperator.
- [x] CậpnhậthạnchínhthứctrongAGENTSthành03/12/2026. Mốc11/11dướiđâylànhậtkýcũ.
- [x] Đốichiếumã:priorP3=.2khôngđúngđề;P1chưabảođảmmỗivùngcómục tiêu;
 targetmaskcòntínhP3.AIv2thiếualtitude/pressure/motorfeaturesvàtargetvậnhànhđầyđủ;
 khuyếnnghịoperatorchưahoànchỉnh. Ướclượngđộkhớpđề60–65%,khôngphảiđiểmgiảngviên.
- [x] docs/requirements_alignment.md ghiđủ6mục,bằngchứng,giớihạnvàthứtựkhắcphục.
- [ ]07–10/11:đăngkýsemanticsvùng/targetmask/tiêuchíhoànthànhvàschema-nhãnAIvậnhành.
- [ ]11–17/11:triểnkhaivùng/mụctiêu/metricsvàdataset môphỏngđúngđề.
- [ ]18–23/11:huấnluyện/kiểmđịnhAIrủirovàgiao diệncảnhbáo-khuyếnnghịoperator.
- [ ]24–28/11:đốichứng30cặpmớivàbáocáokếtquả;29/11–02/12hoànthiệnbàinộp/backup.
- KhôngbắtbuộcDEM3D/ảnhthật/UAVthật/M4tựđiềukhiểnđểđápmục21–26.
 Khôngthaycfg/source/datasetcũtronglượtràsoátnày;chưacóthựcnghiệmtheosemanticsP3=0.


## Không phát hiện nạn nhân / dữ liệu thực —07/11/2026

- [x] DựnglạifootprinttừCSVcho51zero-found/120faultmissions:cả51chưatớivịtrínạnnhân,
 khớpcovered_cells.4zero-foundM2S01mới cũngchưaquétđúngvùng. Khôngquysai choP_D.
- [x] Sửaroute_figuređểvẽdấu nạnnhân đãpháthiện tạiđúngmốcxem, khônghiệnGTchưa
 pháthiện/future. Overlaytáchhaiarm.16dashboardtests pass/49.12s, gồm2testmarker.
- [x] XácminhnguồnchínhthứcWiSARD/NII-CU/CopernicusDEM/NOAA vàtạo references.md
 (trướcđóchỉđượcliệtkêtrongcấutrúcđềxuất). Chưadownload/train/tíchhợpdatađịahình.
- Người dùng hỏi có cần tự tìmdatađểbuild:agentcóthểtìmnguồnmở; chưa chốtbốicảnh
 rừngnúi/vùnglũ. Khôngyêucầungườidùngtựgomnhiềubộdatahaycungcấpdữliệuriêng.
- [ ] Táchgroundaccessibility/airspacefeasibility/sensorvisibility;unknownsearchkhác
 known-targetrouting. Dẫnđườngchođộicứuhộmặtđấtlàmộtlớpbàitoánkhác.
- [ ] Nhánhảnhthật:đánhgiápersondetector/P_Dngoạituyếntrước;RiskAIhiệntạilàmôhình
 nguyhiểumôphỏngriêng. Khôngdùngdatasetảnhđểgọi lànhãnlỗipin/motor/GPS.
- Chỉsửagiaodiệnhịểnthị,tài liệu; khôngsửastatus/dataset/thuậttoánvậnhành.
 CóthểcầnkhởiđộnglạiStreamlitđểnạpmoduletrìnhbàymới. Chưachạylạifullsuite.


## Chẩn đoán KPIhoànthành0 theo ảnh người dùng —07/11/2026

- [x] Đối chiếu đúng cohort120S03/S04ngày01/11:89dừngđểgiữđườngvề+dựtrữ,
 30vềngaytheoluậtlỗipin,1đạtgiới hạnreplan. Không có m3GAtrong cohort này.
- [x] KPIcompleted=coverage100%+base,khácratio tìm nạnnhân. UIdefaultưu tiêncohortcũ,
 nhãnHoànthànhnhiệmvụchưađủrõ theo mục tiêuSARmới.5/30belief đãtìm8/8vẫnreturned_early.
- [x] S01mớiN1390..1412,footprint≤5vàthêm≤3ô/bước,ít nhất3s/bước:phủtoànbảnđồ
 cầnítnhất1386..1407s.900sđãkhóa khiếncompleted100%khôngthểđạt; chưa cómultisortie.
- [x] Khôngđánhđồng285testpassvớithànhcôngSAR; các33completedởkhochỉdemobảnđồ
 nhỏhoặclegacy9ô,khônglàbằngchứngphủđủ40x40chuẩn. Xemdocs/victim_search.md.
- [ ] Chỉnh nhãn/chỉsốwebtheomụctiêu:phủkínvùng,tỷlệpháthiện,vềvớidựtrữ,lýdodừng.
- [ ] Nếu yêu cầu100%coverage:đánhgiákhảthipin/thờigian vàthiếtkếquétphủhoặcmulti-sortie;
 nếu ưu tiênnạnnhân:đăngkýngưỡngmụctiêuvàthờihạn,khôngđổikếtquảsaukhixemtest.
- Chỉphântíchsource/dữliệuhiệncó; chưasửathuậttoán/giaodiệnhaychạybenchmarkmới.


## Đã triển khai và kiểm chứng —05/11/2026, nhánh tìm nạn nhân S01

- [x] Đăngkýprotocolmới trước code; mục tiêuvictim_found_ratio, m2vsbelief_search,
 cùng80Wh/20%reserve/P_D=.85/scan1s và900s môphỏng. Từchối gió/faults/methodkhác.
- [x] Beliefchọnmọitâmquét từprior/quan sát, cập nhật âm tính, cóquétlạicóphí;
 khôngtruycậpGT. Testbản đồ78ô phủđủ78vớiP_D=1/ngân sách lớn; đây làtestthiếtkế.
- [x] Sensorseedtáchbiệt/keyedopportunity; sidecarquét/detection/cost/hash/reserve;
 metricpháthiện/censor vàthờigian–Wh–đườngđếncácmốctìmthấy, pairedbootstrap.
- [x] 285testpass/123.42s;9testnhánh mới/10.28s, gồmCLIthật vàchặnpilotarm sai.
- [x] Pilot4/4/dataaudit1170scan; cohort
 research_pilot_20261105T022513_611920Z_d4217a29.
- [x] Evaluationthực hiện sớm khi pilotđạt:30cặp/60run,0lỗi,17573scan/17663rows,
 ZIP/source/cost/sensor/worldpairs audited. Tất cảreturned_early với dựtrữ và dưới900s.
 Cohort:research_evaluation_20261105T022836_021760Z_f5a1b512.
- [x] Tỷlệ tìm nạnnhân:M218.75±13.83% →belief80.83±13.02%;delta+62.08pp,
 bootstrap95%[54.58,69.17]pp. Wh35.774→35.852;đường3023.50→3041.97m.
 Khôngclaim giảmWh/globaloptimality. CPUplanningbelief6.995s/mission táchclock.
- [x] Giữ pilotlỗi banđầu research_pilot_20261105T022105_233633Z_935062ad:
 thiếupilot_methods,kếthừaM3,2attemptbịguardtừchốitrướcbay. Đãsửacấu hình/chặnCLI,
 khôngxóalịch sử hoặc thayseedtheokếtquả. Xem docs/victim_search.md.
- [x] Hướngdẫn/cấu hình/filecode mới, kếtquả vàgiới hạn được cập nhật.

### Còn lại trước hạn11/11
- [ ] Giữ validation5200..5229chưamở; khôngtune trên evaluation5100..5129đãxem.
- [ ] Hoàn thiện báo cáo/slide/video demo/backupngoàimáy vàdiễntập09–10/11.
- [ ] Gióvector/turn-state/energy-optimalreturn/S03-S04cho policy mới,
 calibrationcảm biến thật vàM4vẫnchưa kiểmchứng. Đâykhôngphảiphần đãfixtrongS01.
- [ ] Prior sai/P_Dkhác/môi trườngđộng cầnprotocol vàdữliệuđốichứng tiếp theo.

Phạm vikhảthi trước hạn: báo cáoprototypemôphỏng vớibằngchứngS01mới vàđánhđổitrungthực.
Không camkết hoànthành toàn bộ UAVthật/độnglựchọc/AIđiềukhiển trong6ngày còn lại.


## Đánh giá 05/11/2026 — mức sẵn sàng và chất lượng dữ liệu

### Bằng chứng vừa đối chiếu
- [x] Đọc bản hạn chế người dùng gửi, đối chiếu các caller A*, fitness, config và báo cáo AI.
- [x] Chạy lại audit_path_planning.py chỉ đọc:80trường hợp,74cóđường, sai khác tối đa
 7.11e-15; vẫn tái hiện77/78ô và ví dụ chi phí gió. Đây là audit, không phải full pytest.
- [x] Fitness vẫn45%coverage, P_D=.85 vẫn là giả định, deadline faults-quality vẫnnull.
- [x] AIobserved-v2 vẫn gate=false/M4=false; XGBF1 .842164, Criticalrecall .869616,
 112mẫuCriticalbỏsót. Không có bằng chứng cải thiện nhiệm vụ do điều khiển bằngAI.
- [x] Wordreport có file; chưa rà soát nội dung hoàn thiện trong lượt này.
 docs/slides mới có.gitkeep; backup ngoài máy chưa được xác nhận.

### Ước lượng quản lý, không phải thước đo khoa học
- Khoảng65–70% cho toàn bộ đồ án nghiên cứu theo mục tiêu mới: tìm nạn nhân hiệu quả,
 kiểm chứng mô hình/đánh đổi, báo cáo và slide. Mức80% từng nêu là phần prototype
 kỹ thuật đã có nền/methods/store/benchmark/dashboard; không phải80%giải quyết SAR.
- Mốc11/11/2026 còn6ngày lịch. Có thể hoàn thiện báo cáo prototype mô phỏng nếu
 chốt phạm vi; chưa có cơ sở cam kết M4an toàn hoặc động lực học/UAVthật trong mốc này.

### Điều chỉnh được đề xuất, chưa triển khai
- [ ] Sửa và đóng băng hợp đồng gió/vector vận tốc, chi phí quét/đổi hướng trước khi
 bật tối ưu năng lượng; tối ưu có turn cost cần trạng thái hướng, không chỉ tọa độ.
- [ ] Bộ nối và dự trữ đường về dùng cùng chi phí; gió bất đối xứng cần reverse graph
 đúng chi phí nếu xây cây vềtrạm, không đảo cây thuận năng lượng từbase một cách máy móc.
- [ ] Chọn vùng theo độ lợi phát hiện kỳ vọng/prior và cập nhật sauquan sát; giữGTchỉ
 cho evaluator. Không đánh đồng scanned với đã phát hiện mọi nạn nhân trong vùng đó.
- [ ] Tách seed môi trường/planner/cảm biến; bản thân cùng seed cảm biến chưa làm hai
 policy có cùng nhiễu cho cùng cơ hội quan sát nếu số/thứ tự gọi RNGkhác nhau.
- [ ] Ghi thêm cơ hội quét và phát hiện, dự đoán/thực thi từng pha, pin dự trữ/chi phí
 về, risk theo thời gian, replanning/hover và các phiên bản simulator/sensor/objective.
 Lưu dạng artifactbổsung/phiên bản mới, không viết lại schema/dataset cũ.
- [ ] Đánh giá tỷ lệ nạn nhân duy nhất tìm được trên số nạn nhân thật, thời gian đến
 phát hiện đầu tiên/các mức mục tiêu, Wh và quãngđường đến cùng mức tìm kiếm,
 coverage, risk, vềvớidựtrữ, latency. Không coi không phát hiện là thời gian0.
- [ ] Đăng ký30cặpseedmới/họ môi trường và testkhóa; giữ mọi lỗi/returnedearly trong
 mẫu số. Kết quảnhạyP_D/gió là phân tíchgiảđịnh, không phải calibrationthiếtbịthật.

### Phạm vi khả thi trước hạn
1. 05–06/11: chốt mục tiêu/hợp đồngdữliệu; chuẩn bị đúngmột thayđổi chính sách.
2. 07/11: pilot và regression; ưu tiên S01khônggió, cùng vật lý/cảm biến, để cô lập
 lợi ích chọn vùng và tránh kết luận từ mô hình gió đang có hạn chế.
3. 08/11: nếu pilot đạt,30cặp đối chứngmới với thông số đã khóa; S03/S04 chỉ mở rộng
 khi có thời gian và đủ kiểm chứng. Không hứa lợi ích trước khi có kết quả.
4. 09–10/11: báo cáo/slide/demo dự phòng/backup và diễn tập. Nếu cải tiến chưa đạt,
 dùng kết quả đã kiểm chứng và phân tích giới hạn để báo cáo trung thực.

Lượt này chỉ đánh giá/cập nhật kế hoạch; không sửa thuật toán, trainmodel hoặc sinh
 thêm dataset. Test276pass02/11 và56pass03/11 là bằng chứng lịch sử, không phải chạy mới05/11.


## Cập nhật 03/11/2026 — rà soát A*, heuristic và mục tiêu tìm nạn nhân

### Đã kiểm chứng
- [x] Checklist28/10 là lịch sử, không phải tình trạng hiện tại của demo/bộ lưu.
- [x] 56test A*/energy/fitness/baseline pass/5.69s. Chưa chạy lại toàn bộ suite hôm nay.
- [x] Thêm scripts/audit_path_planning.py chỉ đọc;80trường hợp đối chiếu độc lập,
 74cóđường/6khôngđường, sai khác tối đa7.11e-15. Không phát hiện sai nghiệm A* trong tập này.
- [x] Phản ví dụ bản đồ liên thông78ô:row-endpoint+skip-covered vẫn sót(7,4),77/78ô,
 không giới hạn pin và có đường về. Không nhầm ô không tới được với ô bị bỏ quét.
- [x] Ví dụ gió4m/s:đường20m/1.23889Wh so đườngchéo28.284m/.76842Wh theo mô hình;
 chưa có gió ngang/đổi hướng đầy đủ, chưa coi là bằng chứng năng lượng UAV thật.
- [x] Đọc120run S03/S04 cũ:30/nhóm, tính lại tìm nạn nhân/coverage/đường/zero-gain;
 kiểm hash751file trước-sau giống nhau, không ghi đè artifact hoặc chạy mission mới.
- [x] docs/path_planning_review.md có chi tiết, file liên quan và lệnh tự kiểm chứng.

### Định hướng người dùng đã xác nhận / việc tiếp theo
- Người dùng ưu tiên tỷ lệ tìm nạn nhân cao, ít diện tích quét cần thiết/ít năng lượng,
 thời gian phù hợp môi trường. Chưa có ngưỡng số hoặc deadline từng họ kịch bản.
- [ ] Đăng ký objective mới theo lợi ích phát hiện kỳ vọng và chi phí; coverage là
 chỉ số phụ, không đưa vị trí nạn nhân ẩn vào planner. Không ghi đè fitnessv3 cũ.
- [ ] Kiểm chứng mô hình gió/đổi hướng, cảm biến/P_D và chọn vùng có niềm tin cập nhật.
- [ ] Sau khi người dùng đối chứng bản rà soát: triển khai từng thay đổi riêng,
 pilot trước rồi ít nhất30cặp mới/họ môi trường; giữ pin/đường về/dự trữ và luật an toàn.
- Chưa đổi thuật toán chạy, config vật lý, AI/M4 hoặc kết luận UAV thật trong buổi này.


## Cập nhật 02/11/2026 — thiết kế lại web trình bày kết quả

### Đã hoàn thành
- [x] Bốn mục Tổng quan / Khám phá chuyến bay / Đối chiếu chiến lược / Đánh giá AI.
- [x] Nhãn tiếng Việt, thẻ kết quả, bản đồ và biểu đồ có đơn vị; ẩn bảng thô,
  run_id/seed/đường dẫn/JSON/code và công cụ xem dữ liệu/sao chép cấu hình biểu đồ.
- [x] Lọc từng bộ thử nghiệm, phân trang, CSV theo bộ lọc với cột dễ hiểu.
- [x] Xem lại thời điểm trên bản đồ; đồ thị pin có mức dự trữ cấu hình;
  diễn biến quyết định bằng câu chữ, giữ trạng thái lỗi/dữ liệu từng phần.
- [x] Đối chiếu A/B ưu tiên cùng study/pair/scenario/protocol; kiểm tra bản đồ trước
  overlay; không chọn thắng vì chỉ có đường ngắn. Màu A/B thống nhất bản đồ/biểu đồ.
- [x] Đọc report observed-v2: XGBoost F1 .842, Critical recall 86.96%,112 mẫu bỏ sót
  so với luật67; thể hiện ngưỡng95% chưa đạt và chưa có lợi ích điều khiển.
- [x] Toàn bộ276test pass/137.56s; sau chỉnh hiển thị cuối,14test dashboard pass/48.67s.
  Kiểm thử có chặn import simulator, đối chiếu hash archive, dữ liệu thiếu/lỗi, CSV,
  chọn cặp khác bối cảnh và hiển thị giới hạn AI. Không sửa dữ liệu nghiên cứu/model.
- [x] Server được khởi động lại để bỏ module trình bày cũ đang cache; HTTP trang
  chính và health đều200. Preview thực mở bộ120chuyến, cặp cùng điều kiện, bản đồ
  trên màn hình hẹp; không còn traceback/module cũ. Cấu hình lỗi chi tiết giữ ở log.
- [x] Cập nhật AGENTS, design, hướng dẫn chạy và khai báo thư viện giao diện trực tiếp.

### Giới hạn / việc tiếp theo
- [ ] AI/M4 điều khiển, chuyển mô hình mới sang GA và UAV thật vẫn chưa kiểm chứng.
- [ ] Tiếp tục báo cáo, slide và backup ngoài thiết bị theo kế hoạch; thiết kế web
  không bổ sung bằng chứng thực nghiệm hoặc thay đổi kết quả nghiên cứu đã khóa.


## Khôi phục web preview —02/11/2026

- [x] Nguyên nhân: không có tiến trình Streamlit; HTTP localhost8501 trả WinError10061.
- [x] Khởi động serverẩn bằng Start-Process, bind127.0.0.1:8501, headlesstrue,
 giữ chạy nền vàredirectstdout/stderr ra results/logs/streamlit_20261102T033914903Z.*.log.
- [x] Health và trang chính đềuHTTP200; previewthực hiển thị830run và3tabLịch sử/
 Chi tiết/So sánh, các bộ lọc và nútCSV; không thấy lỗi trìnhduyệt trong kiểmtra.
- [x] Mở tabpreviewmới và giữlại đểngườidùngsửdụng; tablỗi cũ cóthể cầnreload.
- [x] Không sửa source/model/dataset hoặc mở thêmquyềnnetwork; vẫn chỉlocalhost.


## Hướng dẫn chạy và rà soát hạn nộp —02/11/2026

- [x] Kiểm tra CLI/demo/inspect/dashboard và artifact model/benchmark hiện tại.
- [x] docs/run_and_read_results.md hướng dẫn PowerShell chạy demo,web,trace,
 đọcAIv2khôngtrainlại, giải thích5mục tiêu/status/FvsF1/CI/missingprediction.
- [x] Ước lượng quản lý khoảng80%prototypePython, còn9ngàyđến11/11/2026;
 kịp reportmôphỏng nếu đóng băngscope vàưu tiên đónggói, không cam kết M4/UAVthật.
- [ ] Rà soát nội dung Word cuối và làm slide (hiện thư mụcslide chỉ.gitkeep).
- [ ] Video/demo dựphòng,diễntập,backupngoàithiếtbị, kiểm tra máytrước nộp.
- [ ] AIreportviewer research_app hiện schema1; chưa tích hợpAIv2vào web. Dùng
 reportv2/guidePowerShell đểđọc đúng, không chỉ nhầm oldAIreport. Không sửaUItronglượt này.

Chỉ cập nhật tài liệu, không chạy thêmmission/test/train, không đổi tham số/model.
Lịch đề xuất02–03chốtphạmvi,04–06report,07–08slide/video,09–10diễntập/backup.


## Bước9 — xử lý điểm chặn và đánh giá observed-route AI v2,02/11/2026

- [x] AGENTS25 đăng ký targetenvironment15s, obs/split/family/model/calibration/gate trước chạy.
- [x] Reader v2 kiểm tra v6/quality-v2/sourcehash; giữv5,seen120run chỉdevelopment local-only.
- [x] observations.jsonl ghi packet timestamp + currentknownplan; controlleropt-in dùng
 cùngobservedmap cho routing/trigger. Rule vàML đọc cùngfeature packet, cùngfallback.
- [x] Test không dùngtươnglai/missingkhônggọiML; warmup/drain/return/fault hardrules giữ.
- [x] Train2000..2029,val2100..2129,calib2200..2229,test2300..2329; testdouble_onsetfamily
 khôngfit/calibrate; DT/RF/XGB3.4.1, sigmoid calibration groups riêng, chọn bằngvalidation.
- [x] 273fulltests pass132.48s,16focusedAItests;420/420missionmới,0Pythonerror.
- [x] Dataset236198mẫu/540nguồn gồm120seen-development;8missiontrain không đủ15s do
 coldmissingreturn giữnguyên,532nguồn cómẫu. Test60mission/30seed,khôngbỏseed.
- [x] Audit240956telemetry/202967observations/toàn236198labels/sourceZIP/hashes/split;
210worldpairs; serializedmodel inference khớp predictions, khôngfitlại trongaudit.
- [x] XGBvalidationF1 .832614,selected trước test; testF1 .842164 vsrule .677944,
 pairedCI delta[.145630,.187563]. Falsealarm1.368%vs5.383%,nhưngCriticalmiss112vs67/859.
- [x] Đánhgiáprobability/episode/FARperhour/leadtime/stale-outage; khônggộp với antoànthực.
- [x] GateCriticalrecall95%fail (86.96%); M4tắt, ghi chưa chứngminh lợiích điều khiển.
- [ ] Tăngsupporttheopolicy trên development; row_ruletest31Critical/6mission recall48.39%.
- [ ] Môhìnhmới chưa kiểmchứngGA/prospectiveonlineshadow/closed-loopAIvsrule; chỉthử
 khi đạtgate đăngký mới, khôngepotestnày hoặcgọiF1 làmissionbenefit.
- [ ] Recovery/hạcánhthaythế/UAVthật,backupngoàithiếtbị,báocáo/slide vẫn còn.

Study:data/risk_dataset/processed/observed_v2_20261102T023803_dabc7001/.
Chi tiết file/lệnh/kếtquả:docs/risk_learning_v2.md. Các cohort/test cũ và source không sửa.
Đánh giá trước bước9 ở mục dưới là lịch sử đã xử lý các điểm1–5; điểm6 giữ kết luận
khoa học chưa có bằng chứng điều khiển, không đánh dấu M4 hoàn thành.


## Rà soát trước bước9 — 02/11/2026, chỉ đánh giá

- [x] Đọc pipeline dataset/features/ObservationDevice/train/evaluate/RiskModel,
 controller/trigger và báo cáo lưu; source hiện tại khớp source cohort quality-v2.
 Lần fulltest được xác minh từ artifact:265pass/124.29s ngày01/11, không chạy lại hôm nay.
- [x] Đủ nền nghiên cứu mô phỏng: shared runner, physics/reserve/clock, actualfaults,
 qualitygate, paired30seed/scenario, provenance, telemetry/trace và web offline.
- [ ] Chặn trực tiếp: build_dataset chỉ nhận protocolv5, trong khi120run mới làv6;
 risk_learning.yaml còn trỏ nguồn28/10. Cần hợp đồng input v6/quality-v2 riêng và kiểm
 tra provenance/feature schema; không chỉ bỏ filter hoặc trộn im lặng nhiều version.
- [ ] Chốt target: hiện maxsampled environmental exposure trong(t,t+15s] trên đường
 đãthựcthi, conditionalpolicy. Toàn60mission S04 có environment_risk=0; nhãn này
 không đại diện nguy hiểm nội tại pin/motor/GPS. Đề xuất giữ target môi trường15s
 cho ML và giữ luật cứng nội tại; nếu mở rộng target phải định nghĩa/kiểm chứng riêng.
- [ ] Chốt nguồn quan sát chung: rule đọc risk toànremainingpath trực tiếp từenv;
 AI chỉ nhậnlocalpacket/noise/delay. Phải cùng sensor/age/missing/known-route contract
 trước AI-versus-rule. Không lấy route thựcthi tươnglai làm feature hiện tại.
- [ ] Mở rộng development scenarios và causal route/history features; hiệnCritical
 sampled xuất hiện29/30row_order S03,0/30row_rule S03; không coi thiếupositive là antoàn.
- [ ] Seed-group split hiện đã đúng cho cùngcohort, nhưng thiếu scenario-family holdout
 và calibration partition. Các test/transfer cũ đã xem chỉ là development cho chu kỳ
 mới; cần testsealed/newseed/newfamily và kiểm tra support theo mission/episode.
- [ ] Train hiện chỉ DT/RF; XGBoost không có trong Python hiện tại dù requirements
 khai báo. Thêm cấu hình/adapter và kiểm tra môi trường khi triển khai, không cài hôm nay.
- [ ] Đối chứng hiện là persistence của localrisk, chưa phải cùng cơ chế re-plan bằng
 luật. Cần prediction benchmark chung target và prospective pairedmission trial nếu
 offline gates đạt; giữ router/budget/coverage/failsafe/observations giống nhau.
- [ ] Bổ sung calibration, stale/missing fallback và thống kê cảnhbáo theoepisode/time,
 Criticalmiss/leadtime, CI theo nhóm; hiện có rowmetric/ECE/Brier nhưng chưa calibration.
- [x] Xác minh kết quả cũ: RFholdoutF1=.5014/Critical19of29; transferGA F1=.2931,
 Critical0of17. M4 vẫn tắt; không coi offlineF1 là lợi ích nhiệm vụ.
- [ ] Hạ cánh thay thế/energy-optimalreturn/recovery/UAVthật chưa kiểm chứng; đây là
 giới hạn giữ nguyên cho bước9 mô phỏng, không tự mở thêm phạm vi hardware.
- [ ] Backup ngoài thiết bị và hoàn thiện báo cáo/slide vẫn còn.

Kết luận: bắt đầu được phần chốt protocol/target/observation/split của bước9;
chưa chạy lệnh train cũ như đánh giá chính thức hệ thống mới. Hôm nay không sửa code,
không sinh dataset, không train/calibrate, không chạy mission mới, không bật AI/M4.
Chỉ cập nhật ghi chú tiến độ này theo quy ước AGENTS; ưu tiên sửa các điểm chặn trên
trước lần sinh dữ liệu tiếp theo. Chưa tuyên bố bước9 hoàn thành.


## Quality-v2 và benchmark faults — hoàn tất01/11/2026

- [x] AGENTS24 và docs/fault_benchmark.md đăng ký gate/phân bố/method/seed/CI trước chạy.
- [x] Legacy generator giữ đúng bytes seed42/1328; v2 opt-in>=50%reachable,32candidates,
 10000placementdraws, deterministic rejection, lưu diagnostics, lỗi rõ nếu hết giới hạn.
- [x] 19focused và265fulltests pass (124.29s); pilot9700/9701:8/8 và4worldpairs audit.
- [x] S03/S04x30seed1600..1629x2method=120/120, không lỗi Python, source không đổi.
- [x] Cùng world/waypoints/state/config ngoài method cho60cặp; RNG namespace riêng;
 30map độc lập1395..1411ô, không phải retry trong evaluation; không bỏseed.
- [x] Audit36.069rows geometry/P*t/clock/coverage/state/sourceZIP; bootstrap2000seed20261101;
 mọi120run returned_early về cònreserve,0đạt90%, D@90null.
- [x] Web đọc120run/lọc1600còn4run/traceS03,S04,0exception; không import/write simulator.
- [x] S03risk giảm.055141→.002463 nhưng weightedcoverage33.92→28.76%,fitness xấu hơn.
 S04energy63.53→7.95Wh nhưngweightedcoverage9.42→2.68%; không tăng tỷ lệ vềbase.
- [x] S03seed1602 chạm10replan giữ nguyên; không chọn method thắng chỉ vì đường ngắn.

Cohort: data/scenarios_output/faults_quality_evaluation_20261101_v2/.
Pilot: data/scenarios_output/research_pilot_20261101T091957_590417Z_f036376a/.
Chi tiết/CI/hướng dẫn: docs/fault_benchmark.md. Các mục AI/M4/recovery/return-optimal/
backup ngoài thiết bị/báo cáo-slide còn lại như kế hoạch; không tự đánh dấu hoàn tất.
Tập1600..1629 đã xem, mọi thay đổi thuật toán tiếp theo cần development/evaluation mới.


## Bước 8 — Re-plan luật và sự cố nội tại, hoàn tất 31/10/2026

- [x] AGENTS mục23 đăng ký trước triển khai; protocol v6 tách cohort trước.
- [x] S03 quan sát hazard → trigger → repair A* từ vị trí hiện tại, giữ scanned.
- [x] S04 áp hệ số2.5 vào Wh bay/quét/chờ; đường về dùng hệ số mới và pin còn lại.
- [x] Phát hiện sự cố cả khi search, planning hover và return; không reset về base.
- [x] Kiểm tra ứng viên đường về/dự trữ/deadline; không đủ pin thì failed, không pin âm.
- [x] Tách returned_to_base khỏi returned_with_reserve; giữ cả ca chi vào dự trữ.
- [x] S05/S06 áp trạng thái thực; motor hỏng/GPS dưới0.2 dừng dẫn đường và failed.
- [x] decision_trace.json flush nguyên tử, fault/event → decision → route → outcome;
  ghi lý do/latency, fault scheduled/observed; lỗi Python giữ recording_outcome/error.
- [x] Web chi tiết đọc trace offline, cảnh báo trace hỏng, tải JSON; không chạy simulator.
- [x] 252 fulltests pass,121.98s; test cả sự cố trong hover/return, lỗi xuất ảnh sau fault.
- [x] Validation cuối8/8, không lỗi Python; S03/S04 bốn về đủreserve, S05/S06 bốnfailed
  đúng chính sách dừng. Không coi failed là bug hoặc completed.
- [x] Audit độc lập1306hàng; geometry/P*t/clock/coverage/hash/state khớp; source/ZIP xác minh.
- [x] AppTest đọc8run và4scenario,0exception; chặn import simulator; byte artifact không đổi.

Cohort cuối: data/scenarios_output/rule_faults_validation_20261031_v6_final/.
13 re-plan được chấp nhận, max repair Python wall latency39.28ms trong đợt này;
không phải cam kết deadline thiết bị thật. Hướng dẫn: docs/rule_replanning.md.
Hai cohort validation043805 và044157 giữ nguyên làm lịch sử phát triển, dùng cohort
v6_final cho bằng chứng phiên bản cuối.

Còn lại:
- [x] Quality gate/generator version và benchmark faults S03/S04 hoàn tất01/11/2026;
 1600..1629:120run/60cặp, không tune/dropseed; xem cohort quality-v2 phía trên.
- [ ] AI transfer/calibration/shadow theo scenario-family; M4 vẫn tắt do bỏ sót Critical.
- [ ] Motor/GPS dự phòng, INS, mô hình hạ cánh/động lực học và UAV thật chưa kiểm chứng.
- [ ] Return xét hai ứng viên; chưa chứng minh tối ưu năng lượng toàn cục hoặc có
  điểm hạ cánh thay thế. S04 hiện là luật về ngay, chưa tối ưu coverage sau sự cố.
- [ ] Backup sourceZIP/dataset sang thiết bị khác; hoàn thiện báo cáo và slide.


## Bước7 — Trước/sau greedy→M2, hoàn tất31/10/2026

- [x] AGENTS mục22 và docs/before_after.md đăng ký1factor trước pilot/evaluation.
- [x] Before/afterversionJSON cùngsourceZIP; env1500..1529, planner_request+100000;
  deterministicpolicies ghi rõ không dùngRNG, không giả seed có tác động.
- [x] Pilot4/4 vàevaluation60/60,30worldpairs hợp lệ, không đổi/dropseed.
- [x] Audit28.805rows geometry/P*t/coverage/state/fitness/source; mọi run về còn>=16Wh.
- [x] 30cặp/bootstrap95%: distance-380.56m nhưng weightedcoverage-24.29pp;
  energy gần không đổi, cả60returned_early và không đạt90%. Không chọn M2 là cải thiện SAR.
- [x] Chẩn đoán hậu nghiệm nhiều quét trùng của M2, giữ tách khỏi primary đã đăng ký.
- [x] 11focused/230fulltests pass (104.28s); ảnh đã xem, web đọc60run và cặp1500 không lỗi.

Evaluation: data/scenarios_output/research_evaluation_20261031T040657_906588Z_f27871e1/.
Pilot: data/scenarios_output/research_pilot_20261031T040458_658103Z_36319526/.
Kết luận/điều kiện/tradeoff/lệnh tái lập: docs/before_after.md.
Đợt tiếp theo cần đăng ký một thay đổi riêng, không tune lại trên tập1500..1529.

## Bước6 — Web cơ bản chỉ đọc, hoàn tất31/10/2026

- [x] AGENTS mục21 chốt4chức năng; giữ giao diện nghiên cứu cũ tại research_app.py.
- [x] Lịch sử/lọc mọi nhóm/method/status/seed, run lỗi và archive hỏng có thông báo.
- [x] Chi tiết đường bay/pin/coverage, partial data, tải telemetry gốc; thiếu ảnh dựng offline.
- [x] Chọn2run A/B, bảngdelta và overlay cùng geometry, cảnh báo khác điều kiện.
- [x] 4CSV đúng dữ liệu đang xem; không ghi artifact nguồn, catalog cache trong RAM.
- [x] 19focusedtests,220fulltests pass;6overlaytests pass sau chỉnhlegend.
- [x] AppTest trên8run thật, lọcM2/M3seed42,4CSV kiểm chứng; không import simulator.
- [x] Fixture lỗi có nhãn UI-only nằm riêng results; không tạo dữ liệu lỗi UAV giả trong dataset.
- [x] Server127.0.0.1:8501 health200; ảnh overlay đã xem; byte giao diện nghiên cứu cũ khớp snapshot.

Hướng dẫn/file/lệnh: docs/dashboard_v1.md.
Bằng chứng: results/dashboard_v1_verification_20261031T034931_197730Z/.
Không thêm batch-run button/tài khoản/cloud/database; dữ liệu nghiên cứu cũ giữ nguyên.

## Hai lỗi rà soát bước5 đã sửa —31/10/2026

- [x] AGENTS mục20 đăng ký trước sửa;6regression đều fail trên mã cũ/pass sau sửa.
- [x] Mọi planner_signature chứa path_planning, catalog tách risk_weight0/20 thành2variant.
- [x] Batch lưu methods/seeds/scenarios thực tế; configured_batch giữ selector khai báo.
- [x] CLI đọc scenario snapshot, chạy lại config đã lưu khi YAMLscenario gốc không còn.
- [x] Giữ nguyên caller config, CSV/schema1, physics/fitness và các artifact cũ.
- [x] 31focusedtests và207fulltests pass (58.13s);3run đối chứng, sourceZIP/hash khớp.

Artifacts: data/scenarios_output/shared_runner_fix_validation_20261031T025804_753449Z_6d8513a0/.
Chi tiết ở docs/shared_runner.md, phần sửa lỗi sau rà soát. Chưa thêm benchmark hoặc sự cố mới.

## Bước5 — Bộ chạy chung, hoàn tất31/10/2026

- [x] AGENTS mục19 chốt policy M1/M2/M3/greedy và phạmvi S01 trước code.
- [x] Dùng chung run_scenarios/controller/UAV/EnergyModel/budget/metrics/schema1.
- [x] YAML method/methods, CLI ưu tiên, legacydefaults giữ nguyên; batch rỗng/sai bị từ chối.
- [x] M2 zigzagallfreecells +A*, M1shuffleallremaining; lưu thứ tự/policy để audit.
- [x] 8S01demo/2seed,7completed/1returned_early;672rows audit, tất cả về cònreserve.
- [x] Greedy42/43 giống telemetry bước4; sourceZIP/hash khớp, dữ liệu cũ không đổi.
- [x] 21focusedtests,201fulltests pass (51.54s); lỗiM2 không làm dừng cácmethod khác.

M3seed42 hết waypoint khi coverage97.78%, không gọi completed hoặc kết luận ngắn hơn là tốt hơn.
Artifacts: data/scenarios_output/shared_runner_s01_20261031T022506_281082Z_4a4da6a8/.
Hướng dẫn/file/lệnh: docs/shared_runner.md. Chưa mở rộng sự cố mới hoặc đổi map/AI/M4.

## Bước4 — Thu dữ liệu greedy, hoàn tất31/10/2026

- [x] AGENTS mục18 đăng ký đúng phạm vi người dùng; không thay map generator/AI.
- [x] Ghi đúng greedy; tái dùng recorder gồm telemetry search+return và trạng thái thật.
- [x] Sửa reason return_insufficient_energy, test fail trước/pass sau; không đổi budget.
- [x] Offline audit summary/phase distance-energy-time; xuất lại trajectory+battery PNG.
- [x] 4demo: seed42/43, repeat42, early time20s; 3completed/1returned_early, mọi audit pass.
- [x] Repeated seed42 cùng telemetry, khácrun_id; hash artifact không đổi sau export.
- [x] Test offline chặn import UAV/controller; lỗi đường/pin/Python giữ trạng thái thật.
- [x] 20 focusedtests và187 fulltests pass (53.16s); ảnh seed42 đã xem trực quan.

Artifacts: data/scenarios_output/greedy_development_20261031T021411_092353Z_4854cde3/.
Hướng dẫn/demo/test: docs/greedy_collection.md. Đây là development data, không benchmark.
Các vấn đề nghiên cứu map quality/AI transfer/M4/backup từ30/10 vẫn giữ ở phần dưới;
không coi chúng là điều kiện còn thiếu của bước4 do người dùng vừa chốt.

## AI shadow và GA động30 — 30/10/2026

- [x] AGENTS mục17 đăng ký trước code; 8 test AI mới, toàn bộ182 test pass (lần cuối45.47s).
- [x] Target future sampled exposure15s, feature allowlist, latency/noise/dropout packet.
- [x] Dataset53.183 mẫu/120 mission, seed groups18/6/6, hash archive không đổi.
- [x] DT/RF chỉ fit train, chọn RF bằng validation; test F1=0.5014, Critical recall65.52%.
- [x] Bỏ sót10/29 Critical: không bật M4, không tune sau test hoặc gọi là an toàn thực.
- [x] Web mở rộng AI shadow chỉ đọc report/trace/confusion matrix.
- [x] Khắc phục test dashboard timeout: cô lập đầu vào dữ liệu tạm, không tăng timeout.
- [x] Benchmark120/120 hoàn tất: research_evaluation_20261030T101549_302773Z_3d67997f.
  M3/ga_rule, seed1300..1329, S02_BOUND/S03_BOUND, GA80x150, workers4.
- [x] Audit49.006 hàng,60 cặp,30 đối chứng âm;16repair, pin>=reserve.
- [x] Transfer RF sang GA mới:48.055 mẫu, F1=.2931, bỏ sót17/17 Critical; không bật M4.
- [x] Giữ seed1328 có9ô khả dụng trong kết quả; ghi hạn chế4 completed đều là seed này.
- [x] Device perfect/configured/stress/outage; model/archives không đổi.
- [ ] Đăng ký chất lượng bản đồ trước cohort mới, bổ sung thông tin causal route/history.
- [ ] Scenario-family holdout, calibration, thu dữ liệu đa dạng trước AI closed-loop/M4.
- [x] Người dùng chọn tiếp tục Python, không cài autopilot; sensor packet không gọi là SITL.
- [ ] Chưa có UAV vật lý hoặc backup ngoài thiết bị.

AI artifacts: data/risk_dataset/processed/shadow_20261030T095930_996575Z_bebd3e20/.
Hướng dẫn/giới hạn: docs/risk_learning.md.

## Hiện tại: hoàn tất ngân sách gió và luật re-plan — 28/10/2026

- [x] AGENTS mục16 đăng ký trước code; source v4 ZIP; người dùng đồng ý mô phỏng tham chiếu.
- [x] WindBudget chung, stateful fitness/GA, flight limits/not_launched, hover và trace luật.
- [x] 174 test pass; test tie đường về fail trước/pass sau fix, không đổi seed/params.
- [x] Research cuối 120/120: `data/scenarios_output/research_evaluation_20261028T144702_801498Z_fb57ebc2/`, 54.147 hàng audit.
- [x] S02 đối chứng âm 30 cặp giống nhau. S03 risk giảm nhưng coverage giảm 5.26pp.
- [x] GA validation 8/8: `data/scenarios_output/research_validation_20261028T144752_704546Z_066a9a04/`, cùng khởi tạo, hai repair S03.
- [x] Bốn ca không cất cánh trên gió cũ vượt giới hạn; thống kê launch/return đúng.
- [x] AppTest trace/replay/30 cặp risk/preflight pass; server khởi động lại, HTTP200.
- [x] Cập nhật AGENTS/README/design và docs/dynamic_planning.md theo số đo thật.

Cohort đầu 143847 giữ làm chẩn đoán; chỉ cohort cuối 144702 dùng kết luận chính.
Chưa ML/M4, chưa GA động30 seed/scenario, chưa UAV thật hoặc backup ngoài thiết bị.

### Tiếp theo

1. Chốt target/features/nhãn AI và nguồn quan sát, tránh circular labels/leakage.
2. Sinh dataset theo mission/seed/scenario, split nhóm; faults nội tại còn thiếu.
3. Huấn luyện baseline, Critical recall/calibration/latency, shadow mode rồi M4.
4. Benchmark GA động30 seed/scenario, sensitivity trên development cohort riêng.
5. Backup ra thiết bị khác, SITL/hiệu chỉnh vật lý.

## Lịch sử trước protocol v5


## Hiện tại: ablation và kiểm chứng động — 28/10/2026

- [x] Sao chụp source v3 trước sửa; AGENTS.md mục 15 đăng ký thiết kế trước code.
- [x] Thêm row_order/row_random cùng waypoint pool/hash với M3; M1/M2 giữ nguyên.
- [x] Sửa risk geometry, on_path, reset và xác thực weather/clock.
- [x] Replay offline theo bước trong dashboard, giữ semantics archive cũ.
- [x] 160 test pass; Streamlit AppTest tua S03 bước 11/24 không exception.
- [x] Validation S02/S03 x 2 seed x 3 method = 12/12 run, không lỗi, có source ZIP.
- [x] Kiểm toán 2.032 hàng: energy/time/wind/risk/coverage/clocks đúng trong sai số số học.
- [x] Tạo bốn ảnh replay trước/sau event; đã kiểm tra trực quan event_1.png.
- [x] S01 ablation 30 seed mới: 90/90 run tại data/scenarios_output/research_evaluation_20261028T134206_906703Z_11285e9d/.
- [x] Audit 45.344 hàng, cùng pool; AppTest 90 run/30 cặp và HTTP health 200.

Validation: data/scenarios_output/research_validation_20261028T134019_790513Z_2a81c43c/; hướng dẫn và kết luận trong docs/dynamic_validation.md.
S02 coverage thấp do envelope bảo thủ; không coi best_fitness tĩnh là kết quả động.
Chưa có AI/re-plan. Ablation hoàn tất: weighted coverage row_order 34.58 ± 6.52%, row_random 58.12 ± 4.52%,
M3 73.36 ± 2.42%; M3-row_random +15.25 điểm phần trăm. Mọi run về trạm,
chưa run nào đạt coverage thường 90%. Bằng chứng đầy đủ: docs/dynamic_validation.md.

### Bước tiếp theo đã xác định

1. Đồng nhất fitness động với quy tắc dự trữ/forecast; đo sai số trên development seeds riêng.
2. Chốt flight envelope, giới hạn gió và tiêu hao khi chờ planner; chưa coi S02 là bay thực an toàn.
3. Xây trigger/re-plan bằng luật từ trạng thái hiện tại, giữ coverage và pin, có test trước AI.
4. Sinh/tách dataset theo mission/scenario, đánh giá Critical recall rồi tích hợp ML/M4.
5. Nghiên cứu động >=30 seed/scenario sau các bước trên; backup ZIP/source/dataset sang ổ khác.

## Lịch sử trước ablation v4


## Hiện tại: chốt fitness, waypoint M3 và research 30 seed — 28/10/2026

- [x] Cập nhật AGENTS.md và đăng ký docs/research_protocol.md trước triển khai.
- [x] Fitness v3, fixed pool row_endpoints, mutation permutation và cache snapshot.
- [x] Đối chứng dự đoán/thực thi S01; thêm test và process-pool test Windows.
- [x] Toàn bộ **141 test pass**, python -B -m pytest tests -q -p no:cacheprovider.
- [x] Pilot hai seed riêng; evaluation giữ GA 80x150, map 40x40, 4 process.
- [x] S01 x seed 1000..1029 x M1/M2/M3 = **90/90 run**, không lỗi, source không đổi.
- [x] Kiểm toán 45.064 hàng telemetry: pin/dự trữ/đồng hồ nhất quán,
  30 cặp cùng môi trường, dự đoán M3 khớp thực thi.
- [x] Lưu report.json, statistics.csv, paired CSV và archive_audit.json trong data/scenarios_output/research_evaluation_20261028T121751_438748Z_e8e09d86/.
- [x] Cập nhật AGENTS.md, README.md, docs/design.md và research_protocol.md theo kết quả.
- [x] Streamlit AppTest trên cohort thật: 90 history rows, ba method, 30 cặp M3-M1;
  không exception. HTTP health localhost:8501 trả 200.

Weighted coverage: M1 57.38 ± 5.34%; M2 34.63 ± 6.10%; M3 72.91 ± 2.03%.
Cả 90 về trạm nhưng returned_early; **0/30 mỗi method đạt coverage thường 90%**.
Chưa thể so đường tại mốc đó. Latency M3 57.94 ± 10.89 s dưới tải 4 process,
chưa phù hợp tuyên bố điều khiển thời gian thực.

### Tiếp theo

1. Ablation cùng waypoint pool để tách hiệu quả GA khỏi chọn điểm/warm start.
2. Baseline coverage tốt hơn; thử marginal coverage/cost hoặc chọn điểm theo footprint.
3. Độ nhạy trọng số trên development seeds; đăng ký cohort mới trước evaluation.
4. Đo latency tuần tự và mô hình chờ planner; bổ sung faults/re-plan bằng luật/AI rồi SITL.
5. Sao lưu source/dataset. Không sửa hoặc gộp nhầm các cohort cũ.

### Tự cập nhật tiến độ

Sau mỗi phiên: ghi việc đã test, đúng lệnh và số pass, cohort/manifest/report,
điều còn thiếu và bước tiếp theo tại đây. Chỉ đánh dấu hoàn tất khi có bằng chứng.
Đổi kiến trúc/quy ước: cập nhật AGENTS.md trước code; ghi lý do/giới hạn ở design.md.
Đổi fitness/waypoint/budget: tăng version hoặc mở cohort mới, không sửa dữ liệu đã lưu.

## Lịch sử baseline và các bước trước

Các phần dưới giữ nguyên bằng chứng tại thời điểm chạy.


## Hiện tại: chi phí đường về, baseline chung và web thống kê — 28/10/2026

### Đã làm

- [x] Ghi tiên quyết, protocol v2 và file mới trong AGENTS.md trước khi triển khai.
- [x] Sửa năng lượng đường về gồm bay+quét, xử lý pin đúng bằng chi phí hành động.
- [x] Energy-aware A* dùng h=0; path_cost dùng cùng chi phí với Dijkstra, gồm quét.
- [x] Kiểm tra bước tới + đường về + dự trữ trước từng bước, chung cho các phương pháp.
- [x] Gió cố định dùng đúng hướng từng cạnh; profile biến thiên dùng cận bảo thủ.
- [x] M1 ngẫu nhiên, M2 quét hàng zíc-zắc, M3 dùng GA hiện có, chung A* nối đoạn.
- [x] Tách mission_controller khỏi CLI, thêm run_all_experiments và YAML override/smoke.
- [x] Ghi planner seed, latency, protocol, study_group, pair_key và planner_signature.
- [x] compare.py và dashboard Streamlit đọc archive, thống kê/ghép cặp/tải CSV.
- [x] Cài Streamlit đã khai báo trong requirements; AppTest và HTTP localhost 200.
- [x] Toàn bộ test: **132 passed**, lệnh python -B -m pytest tests -q -p no:cacheprovider.
- [x] Chạy batch CLI sáu run smoke, ghép hai cặp M1/M2 hợp lệ tại coverage 90%.
- [x] Chạy M2/S03 mặc định, ghi event tại 127.313708 và 201.970563 s; về với dự trữ.

### Bằng chứng phiên bản cuối

- results/tables/baseline_final_verification_20261028T110134_518189Z.json.
- results/tables/baseline_final_statistics_20261028T110134_518189Z.csv.
- results/tables/baseline_final_pairs_20261028T110134_518189Z.csv.
- Batch: data/scenarios_output/baseline_final_20261028T110134_518189Z/.
- M2/S03: data/scenarios_output/20261028T110139_768030Z_6068e0533e2549b4847fe18eacf24c1d/.
- Smoke seed 42: M1 1291.543289 m/100%; M2 1096.984848 m/100%;
  M3 427.279221 m/85.555556%, plan_exhausted.
- Smoke seed 43: M1 1086.690476 m/100%; M2 809.705627 m/100%;
  M3 341.421356 m/68.965517%, plan_exhausted.
- M3 chưa đạt coverage 90% ở hai run này; không có distance_at_target để ghép cặp.
- M2/S03: 4175.979797 m, coverage 30.250896%, returned_early do dự trữ.
- Đây là kiểm chứng tích hợp; chưa đủ cỡ mẫu 30 seed để kết luận phương pháp tốt hơn.

### Công việc tiếp theo

1. Sử dụng dashboard để rà soát lý do dừng, coverage/energy/latency và nhóm tương thích.
2. Đo hiệu năng cấu hình research; cân nhắc cache segment có snapshot key nếu GA chậm.
3. Thiết kế thực nghiệm M3 theo cùng coverage/ngân sách; phân tích fitness và số waypoint.
4. Chạy tối thiểu 30 seed ở cấu hình research đã chốt; giữ cả thất bại và báo n đạt mục tiêu.
5. Internal faults, re-plan bằng luật, Risk AI/M4, rồi kiểm chứng vật lý/SITL.
6. Sao lưu source và dataset; source hash không thay thế bản sao code.

### Cách chạy

- Web đã được khởi động tại http://127.0.0.1:8501 trong phiên kiểm chứng này.
  Nếu server đã dừng: python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501.
- Chọn nhóm smoke/S01/protocol v2 để xem đủ M1/M2/M3; nhóm S03 mới chỉ có M2.
- Không trộn protocol cũ/v2; số liệu mean/std lấy theo nhóm source/cấu hình và variant.
- Ở dashboard, coverage mục tiêu là coverage thường; weighted coverage có cột riêng.

## Lịch sử trước đợt baseline và web

Phần dưới giữ nguyên snapshot tại thời điểm trước, không phải trạng thái hiện tại.

## Hiện tại: bước 3 đã kiểm chứng cho greedy — 28/10/2026

### Đã làm

- [x] Cập nhật hợp đồng schema v1 và danh sách file trong AGENTS.md trước khi code.
- [x] Tạo configs/experiments.yaml và experiments/run_store.py bằng thư viện chuẩn.
- [x] Sửa lỗi entry point demo; tích hợp ghi khởi tạo/từng bước/đường về/kết thúc.
- [x] Thêm inspect_run.py: chỉ đọc JSON/CSV, không tạo môi trường/UAV.
- [x] Lưu cấu hình, seed thực, source SHA-256, runtime và environment ground truth.
- [x] AI chưa có được lưu null/ô trống; risk môi trường là trường riêng.
- [x] Phân biệt completed, returned_early, failed, error và interrupted.
- [x] Chống ghi đè kể cả ID collision; lỗi/interrupt vẫn giữ telemetry từng phần.
- [x] `python -B -m pytest tests -q -p no:cacheprovider`: **107 passed**.
- [x] Hai CLI S01 cùng seed 42: khác run_id, snapshot và telemetry giống nhau
  sau khi bỏ run_id. Mỗi lần có metadata/environment/telemetry/summary/trajectory.
- [x] CLI S03 seed 42 ghi hai event và risk; đọc lại cả ba run bằng inspect_run.py.
- [x] Kiểm tra trực quan ảnh S01: đường bay, coverage, vật cản, vị trí trạm và
  trạng thái returned_early hiển thị; ảnh là ground truth phục vụ nghiên cứu.

### Bằng chứng lưu trên đĩa

- results/tables/step3_verification_20261028T093137_283276Z.json.
- S01 run A: data/scenarios_output/20261028T093112_425803Z_cb752e671aeb4fa2868b743369b0bd9c/.
- S01 run B: data/scenarios_output/20261028T093123_650373Z_ea7b871097774bafa0cb21ff66e34ffd/.
- S03: data/scenarios_output/20261028T093134_641277Z_61a08ce06ead4b8bbd3988b7fc1c89f8/.
- S01 mỗi lần: 5809.747468 m, 1597.949494 s, 64.159007 Wh,
  coverage 57.562724%, 3/8 nạn nhân, 438 hàng telemetry.
- S03: 1122.670273 m, 526.068109 s, 26.811679 Wh,
  coverage 10.322581%, 0/8 nạn nhân, 89 hàng telemetry.
- Cả ba về trạm nhưng status=returned_early do return_reserve_triggered.
  Không ghi thành hoàn thành nhiệm vụ hoặc kết luận S03 tối ưu hơn vì đường ngắn.

### Đang làm / bước kế tiếp

- [ ] Rà soát dữ liệu bằng inspect_run.py, thống nhất điều kiện so sánh coverage.
- [ ] Bổ sung kiểm tra đường về có quét và pin đúng bằng chi phí hành động.
- [ ] Kiểm chứng energy-aware A* với Dijkstra; đồng nhất path_cost total.
- [ ] Tích hợp các baseline trong cùng bộ chạy có cùng điều kiện kết thúc/metrics.
- [ ] Viết tổng hợp trước-sau theo cặp scenario/seed; sau đó dashboard lịch sử.
- [ ] Thực nghiệm 30 seed, internal faults, re-planning bằng luật và Risk AI.
- [ ] Sao lưu dataset và source: data/scenarios_output chưa được Git theo dõi.

### Giới hạn

- Bước 3 hoàn thành cho greedy, không có nghĩa toàn bộ bước 2/đồ án hoàn thành.
- Chưa có database/web, chưa tự động tối ưu tham số và chưa có suy luận Risk AI.
- Chưa hiệu chỉnh mô hình vật lý, chưa chạy SITL/UAV thật.
- Không có Git repository tại workspace khi kiểm tra; dùng source SHA-256 để
  nhận diện code. Phải sao lưu source riêng nếu cần tái lập phiên bản về sau.

## Lịch sử trước bước 3

Các mục dưới là snapshot tại thời điểm cũ; kết quả và backlog hiện tại ở phía trên.

## Cập nhật kiểm chứng ngày 28/10/2026 — bước 2

### Đã làm và bằng chứng

- [x] Đọc lại mã, test và ba tài liệu chính; cập nhật trạng thái theo hiện trạng.
- [x] Toàn bộ kiểm thử: **94 passed**, không có test fail/skip trong lần chạy này.
  Lệnh: `python -B -m pytest tests -q -p no:cacheprovider`.
- [x] Sửa end=null và thụt lề active_at(); test khoảng hữu hạn và thiếu end pass.
- [x] Kiểm tra pin bay+quét; từ chối hành động thiếu pin; scan thiếu pin giữ trạng thái.
- [x] Đồng bộ đồng hồ qua UAV._advance_time(); test dự đoán/thực thi một bước pass.
- [x] Kiểm tra GA đọc hướng gió; test S03 kích hoạt risk qua mốc 120 giây pass.
- [x] Kiểm tra decode cập nhật khi risk/map đổi và cô lập bonus P1 trên cùng đường.
- [x] Đọc code xác nhận truyền path_planning.risk_weight vào fitness và đường cuối GA.
- [x] Thử `python -B scripts/run_demo.py --help`: **thất bại**, do import tests.
  Đây là kiểm tra entry point, không phải một lần chạy nhiệm vụ thành công.

### Đang làm / ưu tiên ngay

- [ ] Bỏ import fixture từ tests trong scripts/run_demo.py.
- [ ] Sửa thụt lề đoạn về trạm vào main(); tách báo cáo khỏi nhánh thất bại.
- [ ] Đặt env.step(0.0) một lần trước khi tạo UAV; kiểm tra CLI --help chạy được.
- [ ] Chạy demo S01 và S03, seed 42; ghi thời gian môi trường/UAV,
  pin còn lại, risk, coverage và vị trí cuối; chưa có kết quả demo xác nhận.

### Kiểm thử còn thiếu trước khi thu dữ liệu chính thức

- [ ] Event list rỗng và nhiều sự kiện (120/200 giây).
- [ ] Pin đúng bằng chi phí bay+quét; chi phí đường về bao gồm quét.
- [ ] Test tích hợp risk_weight từ cấu hình tới decode/đường kết quả GA.
- [ ] A* năng lượng đối chiếu Dijkstra theo cùng chi phí, có gió thuận/ngược.
- [ ] Thống nhất cách báo cáo chi phí energy-aware và fitness thực tế.
- [ ] Quyết định/kiểm thử reset môi trường trước khi tái sử dụng giữa nhiều lần chạy;
  trước mắt tạo mới môi trường và UAV cho mỗi lần chạy.

### Công việc kế tiếp

1. Hoàn tất demo đối chứng; không đồng nhất unit test với nhiệm vụ thành công.
2. Lưu metadata, bản đồ/kịch bản, telemetry và summary trong thư mục run_id riêng.
3. Tích hợp greedy/M1/M2/M3 vào bộ chạy có cùng metrics và điều kiện kết thúc.
4. Hoàn thiện internal faults, re-planning bằng luật rồi mới đối chứng Risk AI.
5. Xây dashboard đọc lịch sử; thực nghiệm ít nhất 30 lần/kịch bản/phương pháp.

### Giới hạn và trạng thái

- Chưa coi bước 2 hoàn thành toàn bộ; demo vẫn bị chặn dù 94 unit test pass.
- Chưa chạy SITL, UAV thật, benchmark hiệu quả hoặc thực nghiệm 30 seed.
- Chưa có kho dữ liệu lịch sử và bộ chạy chung; dữ liệu mô phỏng chưa chứng minh
  thuật toán tốt hơn hoặc an toàn ngoài đời thực.

## Cách cập nhật ở các buổi tiếp theo

- AGENTS.md: quy ước và trạng thái tổng thể; cập nhật trước khi đổi thiết kế.
- docs/design.md: quyết định, giả định, bằng chứng và giới hạn kỹ thuật.
- File này: đã làm / đang làm / vướng mắc / việc tiếp theo; ghi ngày, lệnh và kết quả thật.
- Chỉ đánh dấu [x] khi có bằng chứng; không sao chép số test cũ thành kết quả mới.
- Bản kiểm chứng này ghi nhận stdout/traceback trực tiếp; chưa tạo log demo mới.

## Lịch sử rà soát trước khi hoàn tất các bản sửa nền

Phần dưới là snapshot lịch sử, không phải backlog hoặc kết quả kiểm thử hiện tại.

## Rà soát ngày 28/10/2026

### Đã làm
- [x] Đối chiếu trạng thái tài liệu với mã nguồn.
- [x] Xác nhận đã có A*, Dijkstra, Random planner và GA.
- [x] Xác nhận demo hiện dùng greedy BFS.
- [x] Ghi nhận kiểm thử gần nhất: 77 pass, 1 fail.

### Đang làm
- [ ] Thống nhất AGENTS.md là nguồn hướng dẫn chính.
- [ ] Rút CLAUDE.md về hướng dẫn dẫn chiếu.
- [ ] Bổ sung phạm vi mô phỏng và quy ước quãng đường.
- [ ] Ghi rõ khác biệt fitness giữa thiết kế và code.

### Công việc kế tiếp
- [ ] Sửa end: null của dynamic events.
- [ ] Ngăn pin âm khi quét.
- [ ] Đồng nhất hướng gió.
- [ ] Đồng bộ đồng hồ môi trường và UAV.
- [ ] Kiểm tra heuristic A* khi dùng chi phí năng lượng.
- [ ] Kiểm tra cache đường khi risk/map thay đổi.
- [ ] Sửa test bonus P1 theo đúng phạm vi kiểm tra.
- [ ] Lưu metadata, telemetry và summary theo run_id.

### Vướng mắc
- Chưa có dữ liệu lịch sử để so sánh phiên bản.
- Chưa có bộ chạy chung cho các phương pháp.
- Chưa kiểm chứng khả năng bay bằng mô phỏng động lực học.


## Hướng dẫn mở/setup/chạy —05/11/2026

- Đã kiểm tra Python3.12.7 hệ thống; thư viện chính hiện đã có, chưa có.venv.
- CLIrun_demo.py--help hoạt động, hỗ trợbelief_search và các baseline.
- Hướng dẫn người dùng mở đúng root bằng PowerShell/VSCode, setup.venv khi cần,
 chạy hai demo cùngexperiments_search.yaml, mởStreamlit và chọn bộ dữ liệu.
- Nhắc phân biệt demo/test/benchmark; evaluation30cặp đã có, validationgiữchưamở.
- Không cài lại thư viện, tạo môi trường hoặc chạy thêm mission trong lượt hướng dẫn.


### Điều hướng dashboard SAR

- Menu chính gồm Tổng quan, Nhiệm vụ tự động, Khám phá chuyến bay và Đối chiếu chiến lược. Nhiệm vụ tự động là trang mặc định và chứa khuyến nghị AI theo mốc.
- Trình phát đường bay dùng chung giữa Nhiệm vụ tự động và Khám phá chuyến bay. Lượt mô phỏng mới tự phát khoảng 10 giây. Trong Khám phá chuyến bay, bấm Phát lại để bắt đầu.

- Danh mục dùng nhóm 2–3 biến thể. Các mẫu dùng toàn bản đồ và để thuật toán tự lập đường. Phần gợi ý hiển thị kết quả, lý do và hành động cho người điều khiển.
- Bộ chọn mẫu hiển thị tên tình huống. Mã mẫu và giá trị cấu hình nằm trong YAML và phần xem thông số.
- Tổng quan hiển thị số nạn nhân trung bình và thời gian đạt mục tiêu theo độ khó. Chạy lại bằng `python -B scripts/run_sar_overview_benchmark.py --profile extended` hoặc chọn `--profile standard` cho cấu hình thư viện.
- Tổng quan hiển thị bảng và bản đồ thực thi của ba chiến lược trên bản đồ đang chọn, dùng chung cấu hình thống kê và chỉ đánh dấu nạn nhân đã phát hiện.
- Bản đồ Tổng quan đọc được cả báo cáo phiên cũ chưa có danh sách ô đã quét.

### Benchmark mục 24 khi chưa biết số nạn nhân

- Runtime quyết định dừng từ độ phủ P1/P2, đường quét, ngân sách và sự cố. Tổng
  số nạn nhân thật chỉ dùng để chấm sau chuyến bay. Dashboard tách độ phủ và
  kết quả phát hiện đủ.
- Chạy lại đủ 180 lượt trên 12 bản đồ trong `results/sar_defense_paired_unknown_count`.
  Các cột chung khớp cả 180 dòng của bộ cũ vì không lượt nào phát hiện đủ 8/8.
  Bản v2 lưu thêm mốc 8/8 dưới dạng rỗng cho các ca chưa đạt.
- Kiểm thử hồi quy đối chiếu cùng chuyến bay với và không có nạn nhân ẩn.
  Bộ runtime/corpus đạt 25 test. Lượt chạy toàn bộ test được dừng khi nhóm
  kiểm thử dashboard lưu trữ không tiến triển.
  Để đo thời gian hoàn thành ở corpus, vẫn cần một nghiên cứu riêng với phân khu
  và ngân sách đủ khả thi cho các phương pháp tham gia.

- Đã chạy lại 2.000 lượt cho Tổng quan theo cùng quy tắc chưa biết số nạn nhân. Hai bản thống kê được lưu tại results/sar_corpus_overview_unknown_count và results/sar_corpus_overview_extended_unknown_count. Cột tìm đủ và về trạm là phép chấm sau lượt bay, độc lập với trạng thái hoàn thành vùng quét.
- Mục 24 có benchmark ghép cặp mốc năm nạn nhân trên toàn bộ 102 bản đồ kiểm thử. Tổng quan hiển thị tỷ lệ đạt mốc, thời gian ghép cặp và kết quả tìm đủ rồi về trạm. Chạy bằng `python -B scripts/run_sar_target_benchmark.py`.

## Đồng bộ GitHub — 03/12/2026

- Khởi tạo Git cho thư mục dự án và chuẩn bị bản nhập đầu tiên trên nhánh main.
- Thiết lập kho đích riêng tư 	ranhuy-kiteresu/uav-sar-project. Giữ các quy tắc bỏ qua tệp hiện có.
