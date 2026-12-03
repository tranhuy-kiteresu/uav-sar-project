# Trạng thái triển khai các mục 21–26 — 07/11/2026

Đã triển khai trong phạm vi mô phỏng mặt phẳng, không mở rộng UAV thật hoặc M4:

1. **21:** bản đồ lưới 2D, đơn vị khoảng cách, độ cao cố định mỗi nhiệm vụ.
2. **22:** profile mới bảo đảm mỗi vùng P1 liên thông có nạn nhân ẩn; P2 có thể có;
   P3 không có và vẫn bay qua được. Có kiểm thử trên toàn bộ30 bản đồ đăng ký.
3. **23:** M1/M2/GA dùng mục tiêu P1/P2, cùng mô hình di chuyển/ngân sách/đường về;
   A* nối đoạn, GA và tìm kiếm niềm tin là heuristic, không nhận vị trí người ẩn.
4. **24:** đã chạy60 chuyến/30 cặp mới; audit đạt. Tỷ lệ phát hiện M2 77,50% so với
   niềm tin99,58%; báo cáo cả thời gian, Wh, coverage, về sớm và đánh đổi.
5. **25:** dataset vận hành hiện tại12.600 quan sát/210 mission, đủ9 trường quan sát
   kể cả độ cao/áp suất/động cơ; train/validation/test theo mission và nguồn/version.
6. **26:** web nhận trạng thái hoặc đọc packet chuyến bay, AI phân lớp, cảnh báo,
   hiển thị khuyến nghị cho người điều khiển; ngưỡng quan sát được trình bày riêng.

**Giới hạn cần giữ trong báo cáo:** nhãn tổng hợp theo luật giả định, chưa có lợi ích
AI hơn luật. XGB chọn trên validation nhưng test bỏ sót201/806 mẫuCritical và6/74
đợt;3/54 mission cóCritical bị bỏ sót toàn bộ. Chưa phải hệ thống an toàn UAV thật.
Không đồng nhất đủ chức năng đề bài với tối ưu toàn cục hoặc chứng nhận độ tin cậy.

Hướng dẫn, cấu hình, kết quả, test và lệnh chạy:
[assignment_implementation.md](assignment_implementation.md).
Hạn nộp03/12/2026. Báo cáo/slide/backup thiết bị khác là việc đóng gói còn lại;
không mở rộng nghiên cứu hoặc tune test đã xem trong lượt này.

---

## Rà soát trước triển khai — giữ làm lịch sử

# Đối chiếu đề bài21–26 —07/11/2026

## Căn cứ và phạm vi

Người dùng vừa cung cấp sáu mục21–26 của đề. Dùng chúng để đánh giá độ khớp;
không đồng nhất với một hệ thống SAR thực địa hoàn chỉnh. Hạn hiện tại03/12/2026.
Bối cảnh rừng/núi đã được người dùng đồng ý là ví dụ ứng dụng; phần triển khai cốt
lõi vẫn có thể dùng mặt phẳng/lưới2D theo mục21. Chủ đề tìm nạn nhân là một lựa
chọn trong “mìn/nạn nhân”, không tự buộc triển khai cả cảm biến dò mìn.

Đánh giá quản lý khoảng60–65%đápứng đề hiện tại, không phải điểm giảng viên, không
được tính từ số file/test. Chưa có trọng số chấm chính thức; bằng chứng dưới đây
quan trọng hơn một con số phần trăm. Prototype có nhiều hạ tầng bổ sung nhưng vẫn
thiếu một số tiêu chí trực tiếp của đề.

## 21 — Mặt phẳng Trái Đất: đáp ứng

Đã có lưới2D, tọađộ(x,y), đơn vị10m/ô và mô hình UAV độ cao cố định. Không cần
DEM3D, GPSđịacầu, UAVthật hoặc ảnhthật để đáp ứng riêng giả thiết này.

## 22 — Vùng ưu tiên xen kẽ: đáp ứng một phần, lệch semantics

Có P1/P2/P3và màu/trọng số, nhưng cấu hình hiện sinh mục tiêu theo xác suất
P1=.5,P2=.3,P3=.2. P3còn20%khả năng sinh nạnnhân, trái với “P3khôngcó”.
P1hiện chỉ là ưu tiên xác suất, chưa bảo đảm mỗi vùngP1đãtô cóít nhấtmộtnạnnhân.
Mô hìnhvùng hiện làlõitrònP1/vànhP2, cần đối chiếu yêu cầu“xenkẽ”bằngbảnđồ minh họa.

Cần chốt hợp đồng mới: mỗi vùngP1đãkhai báo cóít nhấtmộtmục tiêu ởvịtríẩn;
P2cóthểcóhoặckhông;P3khôngsinhmục tiêu. P1khôngcónghĩamọiôP1đềucóngười.
GiữregionIDvàkiểmchứngđiềukiệnsinh/khảthi số lượng,khoảngcách tối thiểu; không
chỉđổiP3=0rồimặcđịnhP1đãđúng. GTđượclưucho evaluator;plannerbiết vùng,khôngbiếttọađộẩn.

P3vẫnđượcbayqua nếu antoàn,khôngđổithànhvậtcản. Targetmask cần khớpP1/P2;
khôngbắtmộtnhiệmvụtìmkiếmphảiphủhếtP3mớitínhhoànthành.

## 23 — Quỹ đạo tìm kiếm: đã có nền và cải tiến, chưa hoàn chỉnh

Có M1/M2/M3, A*nối đoạn, dự trữ đường về, re-plan bằng luật vàbelief_searchS01.
ĐãxácminhA*theochiphíđãkhai báo,khôngphải bằngchứngtốiưutoànnhiệmvụ.
Vẫn có quéttrùng/đinối, tập đầu-cuối hàngkhôngbảođảmphủkín, fitnessv3đặtcoverage
là45%vàtargetmaskgồmcảP3. Cần đánhgiá lại trên vùng tìm kiếm đúngđềP1/P2.

## 24 — Hiệu quả qua tìm kiếm và thời gian: có bằng chứng giới hạn

Đãcó30cặpS01m2vsbelief_search,mean±std vàpairedCI:tỷlệpháthiện18.75→80.83%,
Wh35.774→35.852, khôngtuyênbốgiảmWhhoặctốiưutoàncục. Đãgiữmọilỗi/vềsớm,
metricthờigiannhậnbiết/censor vàdeadline. Nhưng datasetnàyvẫn dùngP3=.2,
khôngđượccoi làbenchmarkcuốicùng đápứng mục22sau khi sửa quy tắc vùng.

Cần đăngkýtrước“hoànthànhtìmkiếm”trongP1/P2,đồngthời xem tìm thấy nạnnhân và
vềvớidựtrữ. Báocáotỷlệđạtmục tiêu/thờigianđếncùngmứctìmkiếm,các ca khôngđạt
vàenergy/risk/latency;khôngcho thời gian0với ca chưapháthiện. Chạycohortmới cùng
map/seedgiữactácphươngpháp khi quy tắc sinh/targetmaskđãthayđổi,khôngviếtlạidata cũ.
Cận dưới900s/100%mọiô của bản cũ không tự trở thành yêu cầu của đề mới: P3đãbiết
khôngcómục tiêu khôngnhấtthiếtphảiquét, cầntínhkhảthitrên targetmaskđúng.

## 25 — Dataset rủi ro vận hành: có pipeline, thiếu trường/target đúng đề

Đã có dữ liệu mô phỏng,manifestnguồn,seed/mission split,temperature/wind/battery/
distance, nhiễu/độtrễ vàfaultmotor/GPS trong môphỏng. Tuy nhiên:
- Không có altitude/pressure trongschemafeature AIhiện tại;độngcơcótrongstate/trace
 nhưngkhôngcótrongallowlist của model hiện hành.
- TargetAIv2làphơinhiễmmôitrườngtrênđườngđãbaytrong15sgiâytiếp,pin/motor/GPSfaults
 chưađượcđạidiệnđầyđủbởinhãnnày.

Đăngkýschemaoperational-risk riêng gồm altitude_m,distance_to_control_m,
pressure_pa,temperature_c,wind_m_s,battery_remaining,state_motor vàcáctimestamp/
provenance cầnthiết. Đơnvị/vật lý/phụthuộcvídụpressure-altitudephảinhấtquán,
khôngtựgiảđịnhmỗitrườnglàđộclậphaycónghĩadựbáo. Sinhnhãn môphỏng minhbạch,
so với luật và chia train/test theo mission;khônglộriskclass/nhãntươnglai vào input.
Đề cho phép“tạobộdữliệu”,khôngbuộcđợidữliệubaythậtđểbắtđầu.

## 26 — AI, cảnh báo, phân hạng và khuyến nghị cho người điều khiển: một phần

CóDT/RF/XGB,calibration,phânlớpLow/Medium/High/Critical vàđánhgiáheldout.
XGBv2F1=.842164,Criticalrecall=.869616,112/859Criticalmisses; đúngphạmvi nhãn
phơinhiễmmôitrường,khôngsuythànhriskmọithànhphầnvậnhành. Dashboardđọcreportngoạituyến,
chưađầyđủmànnhậntrạngtháihiệntại→AIrisk→cảnhbáo→khuyếnnghịchooperator.
RuleTrigger/re-planluật khôngphải bằngchứng modelML đãđiềukhiểnhaykhuyếnnghịtoàn bộ.

Cầnđầu ra human-in-the-loop:risklevel/probabilities,thôngtinthiếu/cũ,lýdo/yếutốliên
quanvàkhuyếnnghịkiểmtra/giảmnguyhiểmtheotìnhhuống. Phânbiệt dựđoánAIvớiluật
cứngbảođảmngânsách/điềukiệnđiềuhướng. Khuyếnnghịkhôngtựphátlệnhbay.
Mục26khôngbuộcM4tựđiềukhiển;giữgatean toàncũnếuvềsaucóauto-control.

## Thứ tự công việc đến03/12

1.07–10/11:chốthợpđồngP1/P2/P3,targetmaskvàtiêuchíhoànthành;địnhnghĩaschema/
 nhãnriskvậnhành/đầuraoperator. WiSARD/ảnhthật làmởrộngtùychọn,khôngchặncore.
2.11–17/11:triểnkhai vàtest vùng/sinhmục tiêu/selection/metrics;pipeline trạngthái
 rủi ro cóđơnvị/clock/nhãnđãđăngký. Chưađổiartifactcũ.
3.18–23/11:train/calibration/testđộclậpcácmodelrisk;hoànthiệnpanelcảnhbáo/khuyếnnghị.
4.24–28/11:benchmarkít nhất30cặp phùhợp đề,phântíchpháthiện/thờigian/energy/risk,
 giữfailuresvàtestkhóa;khôngtune trênheldoutđãxem.
5.29/11–02/12:khóasource/dataset,báocáo,slide,demo/video,backupvàdiễntập;03/12nộp.

Lượt07/11nàylàràsoát/vănbảnđịnhhướng;chưađổiquytắcsinh,P3prior,targetmask,
feature/labelAIhoặcchạybenchmarktheođềmới.
