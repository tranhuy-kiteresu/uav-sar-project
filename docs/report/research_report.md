# Báo cáo nghiên cứu: AI đánh giá rủi ro và tối ưu tìm kiếm UAV

## Tóm tắt

Nghiên cứu xây dựng một UAV mô phỏng trên bản đồ mặt phẳng để tìm nạn nhân ẩn
trong vùng ưu tiên, đồng thời hỗ trợ người điều khiển đánh giá rủi ro vận hành.
Thực nghiệm SAR-P12-EVAL trên 30 cặp thế giới S01 cho tỷ lệ phát hiện trung bình
77,50% với quét zíc-zắc và 99,58% với tìm kiếm theo niềm tin.
Đến cùng mốc phát hiện 50% nạn nhân, phương pháp niềm tin giảm trung bình
243,70 giây và 9,72 Wh trên 30 cặp.
Năng lượng toàn chuyến hơi tăng; chưa chứng minh tối ưu toàn cục.

Nhánh AI vận hành dùng 12.600 quan sát tổng hợp từ 210 nhiệm vụ. XGB oost được
chọn theo validation, nhưng test bỏ sót 201/806 quan sát
Critical; chưa chứng minh lợi ích hơn luật tạo nhãn. Hệ thống cung cấp cảnh báo
và khuyến nghị cho người điều khiển, không dùng AI để tự phát lệnh bay.

## 1. Mục tiêu và phạm vi đề bài 21–26

Mô hình hóa khu vực phẳng; phân vùng P1/P2/P3; chọn quỹ đạo tìm kiếm; đánh giá
kết quả và thời gian; tạo dataset vận hành; AI phân hạng và đề xuất xử lý.
Nhánh mục tiêu được chọn là tìm kiếm nạn nhân, không tuyên bố đã triển khai dò mìn.
Một UAV, một lần bay mỗi run, độ cao cố định; vị trí nạn nhân chỉ được biết sau
quan sát. Địa hình 3D, camera phát hiện người thật và M4 tự điều khiển nằm ngoài
phạm vi bằng chứng hiện tại. Hạn nộp đã cập nhật:03/12/2026.

Câu hỏi nghiên cứu tìm kiếm: cùng thế giới, cảm biến, vật lý và ngân sách, thay
chính sách chọn nơi quan sát có cải thiện tỷ lệ phát hiện và chi phí đến cùng mốc?
Câu hỏi AI: các mô hình DT/RF/XGB học phân hạng trạng thái hiện tại theo bộ ngưỡng
mô phỏng tốt đến đâu, đặc biệt khi gặp Critical? Đây không phải dự báo tai nạn thật.

## 2. Mô hình nhiệm vụ và phương pháp

Bản đồ 40 ×40 ô, mỗi ô 10 m; vật cản và các vùng ưu tiên được sinh có seed.
Mỗi thành phần P1 liên thông bốn hướng trên ô trống có ít nhất một nạn nhân ẩn;
P2 có thể có; P3 không có. P3 được phép bay qua, không là vật cản. Có 8 nạn nhân
mỗi thế giới. Planner nhận bản đồ/vùng ưu tiên và quan sát, không nhận tọa độ
nạn nhân ẩn. Quy tắc đặt có khoảng cách tối thiểu tạo thêm phụ thuộc không gian.

Quy trình: cấu hình → môi trường → chọn mục tiêu → tìm đường nối → kiểm tra
bước tới, đường về và dự trữ → bay/quét → cập nhật quan sát → lưu dữ liệu.
M1 chọn điểm ngẫu nhiên; M2 quét zíc-zắc; GA tối ưu danh sách waypoint; A* nối
các điểm theo chi phí lưới đã công bố. A* không tự chọn thứ tự tìm kiếm phủ vùng.
GA là heuristic và kết quả mới ở báo cáo này không được gán thành lợi ích của GA.

Đối chứng chính là M2 với tìm kiếm theo niềm tin. Niềm tin được khởi tạo từ prior
P1/P2, cập nhật sau quan sát âm tính/phát hiện và chọn điểm có độ lợi phát hiện
kỳ vọng trên Wh. Mỗi lựa chọn phải còn khả năng về với dự trữ và trong deadline.
Xấp xỉ Bernoulli độc lập chưa điều kiện hóa đầy đủ bảo đảm có người ở từng P1.

Thông số chung: pin 80 Wh, dự trữ 20%, tốc độ 5 m/s, quét 1 s mỗi hành động, bán kính
quét 1 ô, xác suất phát hiện giả định 0,85, ngân sách 900 s. Thực thi hiện vẫn tính
bay+quét cho các bước, kể cả đường về; quét khởi tạo có chi phí miễn phí theo
quy ước lịch sử. Hai phương pháp dùng cùng quy ước này.

Coverage là tỷ lệ ô mục tiêu P1/P2 đã được cảm biến bao phủ, không phải tỷ lệ
nạn nhân tìm thấy. `completed` yêu cầu bao phủ hết vùng mục tiêu và về trạm.
`returned_early` có thể xảy ra dù tìm đủ người vì còn ô mục tiêu chưa được bao phủ.

## 3. Thiết kế và tính tái lập

Pilot 96010/96011 kiểm tra bộ thu dữ liệu. Pilotđầu có 1 lỗi ghi file Windows;
giữ nguyên lịch sử, sửa ghi file và kiểm tra lại pilot trước evaluation.
Evaluation dùng đủ 30 seed 6100–6129, mỗi seed chạy hai phương pháp, không thay seed
hoặc loại lần về sớm. Seed môi trường, planner và cảm biến được tách; nhiễu phát
hiện được khóa theo cơ hội quan sát tương ứng, không theo thứ tự gọi RNG chung.

Dữ liệu lưu theo run_id: metadata, môi trường, telemetry, summary, ảnh đường bay,
scan events và packet vận hành. Cùng cặp có cùng pair_key; nguồn ZIP và cấu hình
được chụp trước thu thập. Audit đạt 60/60 run,17.375 scan events,17.463 telemetry,
đồng hồ nhất quán, pin không âm, P3 rỗng và chi phí dự đoán/thực thi phù hợp.
Validation 6200–6229 chưa mở, không dùng để chỉnh tham số trong báo cáo này.

Đơn vị thống kê là cặp seed môi trường. Báo trung bình±SD giữa nhiệm vụ và CI 95%
bootstrap theo cặp cho chênh lệch tỷ lệ phát hiện. SD không phải CI. Mốc chưa đạt
được giữ thiếu/kiểm duyệt, không gán thời gian 0. Thời gian mốc là thời gian nhiệm
vụ mô phỏng, không cộng CPU lập kế hoạch; latency CPU được báo riêng.

## 4. Kết quả tìm kiếm

![Tỷ lệ phát hiện và số nhiệm vụ tìm đủ người](figures/search_detection.png)

M2: 77,50±18,69% nạn nhân; tìm đủ 8 người ở 8/30 nhiệm vụ.
Niềm tin: 99,58±2,28%; tìm đủ 8 người ở 29/30 nhiệm vụ.
Chênh lệch theo cặp+22,08 điểm phần trăm, CI 95% bootstrap
[15,42;28,34] điểm phần trăm trong tập điều kiện mô phỏng này.

Bao phủ P1/P2 trung bình 77,60%→99,37%. Hoàn thành bao phủ và về trạm 2/30→15/30;
returned_early 28/30→15/30. Cả hai về có dự trữ 30/30. Không sửa trạng thái về sớm
thành hoàn thành để đồng nhất với tỷ lệ phát hiện cao.

![Chi phí đến cùng mức tìm kiếm](figures/search_matched_target.png)

Tại mốc 50% nạn nhân, cả 30 cặp đều đạt: M2 trung bình 450,50 s và 17,97 Wh; niềm tin
206,80 s và 8,25 Wh. Chênh lệch theo cặp: -243,70 s,
-9,72 Wh, -826,49 m. Đây là chi phí đến
mốc phát hiện; chưa bao gồm toàn bộ chặng về sau mốc. Mốc 75% có 18 cặp cùng đạt;
mốc 100% chỉ 8 cặp cùng đạt. Không dùng trung bình nhóm đạt để suy diễn cho toàn bộ
30 cặp ở hai mốc sau, vì có sai lệch lựa chọn do điều kiện đạt mục tiêu.

Toàn chuyến M2→niềm tin: quãng đường 3046,26±64,53→3031,33±21,06 m;
thời gian 894,28±17,08→898,40±3,02 s; năng lượng 35,678±0,685→35,810±0,118 Wh.
Như vậy năng lượng toàn chuyến tăng khoảng 0,132 Wh, không có kết luận tiết kiệm
năng lượng toàn chuyến. CPU lập kế hoạch cộng dồn trung bình 0,042→5,656 s/nhiệm vụ
trong đợt hai worker; không là latency của một lần re-plan hay deadline UAV thật.

Kết luận được hỗ trợ: chính sách niềm tin cải thiện phát hiện và đạt mức 50% nhanh,
ít chi phí hơn trên S01 đã thử. Chưa hỗ trợ kết luận GA tốt hơn, AI cải thiện
điều phối, hoặc phương pháp tốt hơn trong mọi môi trường động.

## 5. Dataset và đánh giá AI vận hành

Protocol `operational-current-state-v1`, tách biệt AI v2 dự báo phơi nhiễm môi trường
15 giây trước đây. Chín đầu vào: độ cao, khoảng cách điều khiển, áp suất, nhiệt độ,
gió, tỷ lệ pin, mức tiêu hao, tình trạng động cơ và GPS. Nhãn hiện tại là mức cao
nhất theo ngưỡng vận hành giả định. Không dùng ID, seed hoặc nhãn tương lai làm
đặc trưng. Áp suất theo khí quyển tham chiếu và sai lệch tổng hợp; độ cao cố định
trong mỗi nhiệm vụ mặt phẳng. Dataset này là các chuỗi tổng hợp, không được mô tả
là 12.600 quan sát lấy hoàn toàn từ log chuyến bay tìm kiếm hoặc UAV thật.

120 mission train/7.200 hàng;30 validation/1.800 hàng;60 test/3.600 hàng.
Train 7100–7219,validation 7300–7329,test 7600–7659. Dải 7400 đã được dùng một phần
trong fixture ban đầu nên giữ làm development; test chính thức mới đăng ký trước
huấn luyện. Fixture nay dùng seed kỹ thuật riêng. Không chia ngẫu nhiên từng hàng.

Chọn mô hình theo macro F1 validation: DT0,9149, RF0,9174, XGB0,9283.
Giữ lựa chọn XGB trước mở test, dù RF cao hơn trên test. Test đã xem không được
coi là bộ mới chưa biết để tiếp tục lựa chọn hoặc chỉnh tham số.

![So sánh mô hình và luật tạo nhãn](figures/operational_risk_models.png)

Test DT: F1=0,9351,Critical recall 97,15%,bỏ 23 mẫu.
RF: F1=0,9507,recall 97,27%,bỏ 22 mẫu.
XGB đã chọn: F1=0,9174,recall 75,06%,bỏ 201/806 mẫu.
Luật tạo nhãn:F1=1 vì chính luật định nghĩa target, không chứng minh an toàn thật.

![Nhầm lẫn XGBoost trên test](figures/operational_confusion_matrix.png)

201 mẫu Critical bị XGB dự đoán High. Model bỏ sót 6/74 đợt Critical liên tiếp và bỏ
mọi quan sát Critical ở 3/54 nhiệm vụ có Critical.74 đợt có tương quan trong 60 nhiệm
vụ; không coi 74 đợt hoặc 3.600 hàng là các đơn vị độc lập. Báo động High/Critical giả
trên 26/1.832 mẫu Low/Medium;260 giây theo quy ước mỗi hàng đại diện 10 giây. Xác suất
chưa hiệu chuẩn, không phải xác suất tai nạn.

Kết luận AI: đã thực hiện phân hạng/cảnh báo/khuyến nghị, nhưng chưa chứng minh
ưu thế so luật hoặc cải thiện nhiệm vụ. Giao diện hiển thị riêng AI và ngưỡng;
cảnh báo tổng hợp lấy mức cao hơn. Ngưỡng chặn AI bỏ qua Critical quan sát được
không phải thành tích thuần ML và không bảo đảm phát hiện nguy hiểm chưa mô hình hóa.

## 6. Giới hạn và thảo luận

Phân tích đầy đủ: [limitations.md](limitations.md). Những giới hạn chính:

- Vật lý lưới 2D chưa có gia tốc/đổi hướng/địa hình 3D và hiệu chuẩn năng lượng thật.
- P_D=0,85 không đổi, vùng quét hình học và detector tổng hợp chưa đại diện camera thật.
- Bằng chứng mới là S01; các validation động cũ có quy tắc vùng khác, không gộp
  chúng để tuyên bố đã kiểm chứng đồng thời P1/P2 mới và môi trường động.

- Ngân sách 900 s, pin 80 Wh và 8 nạn nhân là giả định nghiên cứu, không là chuẩn SAR chung.
- Niềm tin độc lập chưa mô hình hóa đầy đủ bảo đảm P1 và phụ thuộc giữa nạn nhân.
- GA/A* không tạo bằng chứng tối ưu năng lượng toàn cục hoặc optimalitygap.
- Dữ liệu AI/nhãn từ luật có nguy cơ học lại luật; bộ test cùng cơ chế sinh không
  thay thế kiểm thử thiết bị hoặc chuyển miền. Không có nhãn tai nạn tương lai.

- Kết quả AI chưa đạt phải giữ nguyên; suy luận nguyên nhân cần phân tích riêng,
  không khẳng định domainshift/cảm biến gây 201 miss nếu chưa có kiểm chứng tương ứng.

## 7. Kết luận và phạm vi đóng góp

Đã triển khai chuỗi mô phỏng, ghi/đọc lịch sử, đối chứng có kiểm soát và giao diện
hỗ trợ người điều khiển theo yêu cầu 21–26. Đóng góp thực nghiệm hiện tại là cải
thiện tìm kiếm của chính sách niềm tin trong S01 và báo cáo rõ đánh đổi toàn chuyến.
Nhánh AI chứng minh quy trình dataset/selection/evaluation và đầu ra khuyến nghị;
kết quả âm tính về Critical được công bố, chưa cho AI tự điều khiển M4.

Không dùng tỷ lệ hoàn thiện 90% tự ước lượng hoặc số test pass làm chỉ số hiệu quả
nghiên cứu. Không tuyên bố sẵn sàng UAV thật. Báo cáo này không thay thế quy định
của cơ sở đào tạo về định dạng, trích dẫn hoặc độ dài bài nộp.

## 8. Nguồn bằng chứng và đọc lại

- SAR-P12-EVAL: `data/scenarios_output/assignment_evaluation_20261107_v1`; manifest/report/search_report/collection_audit.
- AI vận hành: `data/risk_dataset/processed/operational_v1/20261107T074324_080082Z_50d0dc11`; manifest/report/models/test_predictions và test_mission_audit.
- Bảng số liệu: [search_results.csv](search_results.csv), [operational_ai_results.csv](operational_ai_results.csv).
- Mã/hash đầu vào: [evidence_manifest.json](evidence_manifest.json).
- Cặp demo: [demo_manifest.json](demo_manifest.json), chọn seed đầu 6100, không chọn vì kết quả đẹp.
- Quy tắc giới hạn/ngưỡng: [assignment.yaml](../../configs/assignment.yaml) và [risk_operational.yaml](../../configs/risk_operational.yaml).
- Hướng dẫn thực thi: [../assignment_implementation.md](../assignment_implementation.md).

Từ thư mục gốc chạy `python -B scripts/build_research_report.py` để dựng lại báo cáo
số liệu/hình từ artifact đã lưu, không mô phỏng hoặc huấn luyện lại. Các tài liệu
phân tích giới hạn và lời thuyết trình được biên soạn riêng, không ghi đè bởi lệnh này.
