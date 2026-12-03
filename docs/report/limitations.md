# Phân tích giới hạn và mức độ được phép kết luận

Tài liệu đi cùng [báo cáo kết quả](research_report.md). Chỉ phân tích bằng chứng
đã có; không chỉnh mô hình, trọng số hoặc mở bộ kiểm thử khóa.

## 1. Kết luận nào được hỗ trợ?

Trong SAR-P12-EVAL, 30 cặp S01 không gió có cùng thế giới, cảm biến và ngân sách:
chính sách niềm tin tăng tỷ lệ phát hiện trung bình từ 77,50% lên 99,58%; chênh lệch
+22,08 điểm phần trăm, CI 95% theo cặp[15,42;28,34]. Đến mốc 50% nạn nhân, cả 30 cặp
đều đạt; thời gian giảm 243,70 s và năng lượng giảm 9,72 Wh trung bình theo cặp.
Đây là bằng chứng cho chính sách chọn nơi tìm kiếm trong mô hình đã đăng ký.

Năng lượng toàn chuyến lại tăng 35,678→35,810 Wh. Cả hai vẫn về có dự trữ 30/30.
Vì thế báo cáo được sự cải thiện hiệu quả tìm kiếm và đánh đổi; không báo giảm
mọi loại chi phí hoặc phương pháp luôn tốt hơn.

AI vận hành cho thấy mô hình học được phần lớn quy tắc phân lớp, nhưng XGB đã
chọn có Critical recall 75,06%, bỏ 201/806 mẫu. Các chức năng cảnh báo/khuyến nghị đã
có; chưa chứng minh AI hơn luật hay làm nhiệm vụ tốt hơn. Giữ nguyên lựa chọn đã
khóa theo validation, không chọn RF dựa trên test đã xem.

## 2. Giới hạn môi trường và mô hình UAV

Mặt phẳng và độ cao cố định đáp ứng giả thiết đề 21, nhưng không có địa hình 3D,
che khuất thực, gia tốc, quán tính, giới hạn bán kính quay hoặc mô hình hạ cánh.
Do đó đường hợp lệ trên lưới không đồng nghĩa đường có thể thực thi trên UAV thật.

Năng lượng dùng công suất×thời gian và xấp xỉ gió đã công bố. Chưa đo công suất
thiết bị; chưa thể chuyển Wh mô phỏng thành thời lượng bay thật. S01 không gió
cô lập chính sách, không xác nhận tính đúng của mô hình gió hoặc tối ưu năng lượng
khi gió bất đối xứng. Chi phí đổi hướng chưa được mô hình hóa.

Một bước vẫn gồm bay và quét, kể cả đường về; quan sát khởi tạo miễn phí. Cả hai
phương pháp dùng cùng giả định nên đối chứng nội bộ có ý nghĩa, nhưng thiết kế
cảm biến khác có thể làm thay đổi lợi ích.900 s/80 Wh/20% dự trữ là cấu hình giả định,
không phải ngưỡng chuẩn áp dụng cho mọi nhiệm vụ SAR.

Phương án về xét các tuyến đã định nghĩa; chưa chứng minh đường về tối ưu năng
lượng toàn cục hay có điểm hạ cánh thay thế. “Về có dự trữ” là kết quả trong mô
phỏng đã kiểm tra, không là chứng nhận an toàn hàng không.

## 3. Giới hạn mô hình nạn nhân và cảm biến

P1 có ít nhất một người theo thành phần liên thông ô trống; không phải mỗi ô có
người. P2 có thể có; P3 rỗng. Ràng buộc này là giả thiết sinh thế giới, không phải
tri thức định vị người cụ thể cho planner. Không được đưa GT vào policy.

Niềm tin dùng xấp xỉ Bernoulli độc lập, chưa biểu diễn đầy đủ phụ thuộc do bảo đảm
P1 và khoảng cách tối thiểu giữa người. Cần coi giá trị kỳ vọng là xấp xỉ chính
sách, chưa được hiệu chuẩn thành bản đồ xác suất thực nghiệm đáng tin ngoài đời.

P_D=0,85 là giả định hằng số. Không có bộ nhận diện người từ ảnh, false positives,
ảnh hưởng tán cây/ánh sáng/độ cao hoặc cơ chế xác minh nạn nhân thật. “Phát hiện”
ở đây là sự kiện cảm biến mô phỏng, không có nghĩa đã cứu hộ hoặc có đường tiếp
cận trên mặt đất. Không tuyên bố đã triển khai dò mìn chỉ vì đề có dấu “/”.

## 4. Giới hạn thuật toán và phép so sánh

A* tối ưu đoạn nối theo đồ thị/chi phí và điều kiện heuristic tương ứng; nó không
chọn vùng tìm kiếm tốt nhất. GA tối ưu trên không gian waypoint hữu hạn; không có
chứng minh tối ưu toàn cục hoặc optimalitygap. Bộ 30 cặp mới so M2 với niềm tin,
không so GA với niềm tin và không đo lợi ích ML. Không đổi tên niềm tin thành M3/M4.

Lợi ích quan sát được gồm lựa chọn nơi quan sát và quan sát lại khi còn bất định,
không được quy hết cho thuật toán nối đường. Hai policy có số lượng/vị trí quan
sát khác nhau; cùng cơ hội quan sát được khóa theo seed cảm biến, không ép chúng
nhận cùng một chuỗi kết quả bất kể quỹ đạo.

CPU5,656 s là thời gian lập kế hoạch cộng dồn mỗi mission trong đợt haiworker,
không phải mỗi lầnre-plan, tốc độ chạy trên autopilot hoặc cam kết thời gian thực.
Đồng hồ nhiệm vụ không tự cộng CPU thực; so sánh thời gian tìm kiếm là theo clock
mô phỏng. Điều này phải nói rõ khi có người hỏi về triển khai trực tuyến.

## 5. Giới hạn thống kê và khả năng khái quát

Đơn vị độc lập là cặp thế giới/seed, không phải 17.463 hàngtelemetry. Trung bình±SD
đo biến thiên giữa nhiệm vụ. CI 95% bootstrap theo cặp là bất định trên cơ chế sinh
đã dùng; không bao trùm sai số do mô hình vật lý hoặc cảm biến sai.

Mốc 50% có đủ 30 cặp cùng đạt.75% chỉ 18 và 100% chỉ 8 cặp cùng đạt. Loại các mission
chưa đạt khỏi trung bình thời gian có thể gây thiên lệch chọn mẫu. Giữ rõ số đạt/
tổng số, trường hợp kiểm duyệt và returned_early; không đặt thời gian chưa đạt 0.

30 seed hỗ trợ kết luận trong tập thiết lập đã thử, không chứng minh mọi môi
trường. Các cohortđộng trước đây có quy tắc vùng/phiên bản khác, không gộp số liệu
để tuyên bố đã kiểm chứng đồng thời semantics P1/P2 mới với S03/S04. Tập search
6100–6129 đã phân tích là tập đã xem;6200–6229 vẫn khóa, không dùng cho minh họa hoặc tune.

## 6. Giới hạn nhãn và đánh giá AI

Nhãn operational-current-state-v1 là mức cao nhất theo ngưỡng giả định ở trạng
thái hiện tại. Nó không là nhãn tai nạn, xác suất hỏng thiết bị hoặc dự báo rủi ro
15 giây tới. AI v2 môi trường trước đây có target khác; không trộn metric hai mô hình.

Luật tạo nhãn đạtF1=1 do định nghĩa, không do đã chứng minh mô hình thế giới đúng.
AI học lại các ngưỡng nên có “tính vòng” trong đánh giá; không chứng minh dữ liệu
thực sẽ tuân theo ngưỡng này. Mục tiêu đúng là kiểm tra khả năng học lại và lỗi
phân lớp trong mô phỏng, đồng thời công bố sự không vượt được đối chứng.

Độ cao cố định mỗi mission, áp suất sinh từ khí quyển tham chiếu có sai lệch;
đây không phải hai cảm biến độc lập được đo thật. Động cơ là chỉ số sức khỏe tổng
hợp, chưa có mô hình động lực học hỏng rotor. Dữ liệu chủ yếu thay đổi một yếu tố
mỗi mission, chưa kiểm chứng đầy đủ tương tác nhiều sự cố đồng thời.

Chia theo mission ngăn trộn hàng của cùng chuyến bay, nhưngtrain/test cùng cơ
chế sinh nên chưa chứng minh chuyển miền. Ghi nhận đã mở một phần dải 7400 qua
fixture ban đầu và chuyển test chính thức sang 7600 trước train; không che lịch sử.
Các khả năng gây sai số như ngưỡng khó học hoặc phân bố đầu vào khác nhau mới là
hypothesis; chưa có ablation để quy 201 miss cho một nguyên nhân xác định.

XGB bỏ 201 mẫu Critical thành High. Nếu chỉ xét có phát cảnh báo High/Critical haykhông,
các mẫu đó vẫn có thể cảnh báo; nhưng nhiệm vụ yêu cầu xếp hạng đúng Critical nên
chúng vẫn là lỗi cần công bố. Không được gọi 201 mẫu là 201 lần hoàn toàn không có
cảnh báo.74 đợt liên tiếp có tương quan trong 60 mission;6 đợt bỏ sót không tương đương
6 nhiệm vụ bỏ sót. Audittheomission cho 3/54 mission Critical bị bỏ sót mọi mẫu Critical.

Xác suất lớp chưa hiệu chuẩn, không dùng như xác suất tai nạn. F1 cao không đủ
để giao quyền điều khiển. M4 chưa bật và chưa chứng minh lợi ích nhiệm vụ là trạng thái có chủ ý dựa
trên bằng chứng, không phải lỗi cần giấu trong báo cáo.

## 7. Giới hạn cảnh báo và khuyến nghị

Cảnh báo cuối=max(mức AI, mứcngưỡngquan sát). Cơ chế này giữ cảnh báo khi AI đánh giá
thấp yếu tố đã nằm trong luật, nhưng không phát hiện được nguy hiểm không có đặc
trưng/cảm biến hoặc không có ngưỡng phù hợp. Ngưỡng và AI có thể cùng sai.

Các “lý do” hiển thị lấy từ ngưỡng quan sát, không phải giải thích nhân quả nội
tại XGB. Khuyến nghị là gợi ý kiểm tra, không bảo đảm có đường về/điểm hạ cánh khả
thi ở ngoài đời. Người điều khiển quyết định; giao diện không phát lệnh UAV.
Dữ liệu thiếu/cũ bị từ chối không đồng nghĩa đã có dự phòng định vị hoặc INS.

## 8. Cách trình bày kết quả âm tính

Nên nói: “XGB được chọn trước test, đạtF1 macro 0,917 nhưng Critical recall 0,751.
Luật tốt hơn trên target do luật định nghĩa. Chúng tôi giữ kết quả và chưa cho AI
điều khiển; cảnh báo hỗ trợ ngưỡng được báo riêng.”

Không nói: “AI an toàn 99%”, “GA đã tìm đường tối ưu tuyệt đối”, “ítWh toàn chuyến
hơn”, “201 Critical hoàn toàn không phát cảnh báo”, hoặc “12000 hàng là 12000 chuyến”.
Không đổi sang RF dựa trên test rồi trình bày như lựa chọn trước khi mở test.

## 9. Việc đóng gói trước bảo vệ

Chốt bản báo cáo, tập dượt 12 phút, xác minh đường dẫn bằng chứng, mở trước web và
hình dự phòng, sao lưu nguồn+dataset+models sang thiết bị khác và kiểm tra đọc lại.
Việc sao lưu sang thiết bị khác và thời lượng nói thực tế cần người dùng thực
hiện/kiểm tra; không đánh dấu hoàn thành chỉ vì đã có ZIP trên cùng ổ đĩa.
Không phát sinh benchmark mới, chỉnh threshold hoặc chọn model lại trong giai
đoạn đóng gói này. Mọi đề xuất mở rộng được ghi thành hạn chế/hướng nghiên cứu.
