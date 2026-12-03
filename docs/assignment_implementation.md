# Đáp ứng đề bài 21–26 — phiên bản mô phỏng P1/P2

Hạn nộp hiện tại: **03/12/2026**. Phạm vi: một UAV, bản đồ mặt phẳng 2D,
nạn nhân ẩn, phân vùng ưu tiên và hỗ trợ người điều khiển đánh giá rủi ro.
Không yêu cầu ảnh thực, UAV thật hoặc AI tự phát lệnh bay.

## 21–23: Quy tắc bản đồ và tìm kiếm

Dùng `configs/assignment.yaml` cho greedy/M1/M2/M3. Dùng
`configs/experiments_assignment.yaml` cho đối chứng M2 với tìm kiếm theo niềm tin.
Các cấu hình cũ giữ nguyên để tái lập lịch sử; không dùng chúng làm bằng chứng
P3 rỗng của đề mới.

- P1 được xác định thành các thành phần liên thông bốn hướng trên ô trống.
  Mỗi thành phần có ít nhất một nạn nhân ẩn, không phải mọi ô đều có người.
  ID vùng được lưu trong `environment.json`. Planner không nhận vị trí nạn nhân.
- P2 có thể có nạn nhân. P3 không có nạn nhân, vẫn là không gian di chuyển được.
  Bộ sinh kiểm tra đúng số nạn nhân và khoảng cách tối thiểu; nếu không đặt được
  sau số lần thử đã cấu hình thì báo lỗi, không giảm số người hoặc thay seed.
- Target mask chỉ gồm ô trống P1/P2. Coverage và weighted coverage dùng mask này.
  M1 chọn ngẫu nhiên các ô mục tiêu; M2 quét zíc-zắc các ô mục tiêu; GA chọn thứ tự
  waypoint trong các ô mục tiêu. Các đoạn nối và đường về có thể đi qua P3.
- A* tối ưu chi phí đoạn nối trên lưới đã định nghĩa, không tự giải bài toán chọn
  vùng tìm kiếm. GA và tìm kiếm theo niềm tin là heuristic, chưa bảo đảm tối ưu toàn cục.
- Tìm kiếm theo niềm tin cập nhật sau quan sát, chọn độ lợi phát hiện kỳ vọng trên
  Wh có tính đường về và dự trữ. Prior là xấp xỉ Bernoulli độc lập: chưa biểu diễn
  đầy đủ ràng buộc có ít nhất một người trong từng vùng P1 hoặc khoảng cách giữa người.
- `completed` nghĩa là đã bao phủ hết P1/P2 và về trạm. Tỷ lệ phát hiện nạn nhân là
  chỉ số riêng. Với xác suất phát hiện 0,85 giả định, quét hết chưa chắc tìm thấy hết.
  Một nhiệm vụ 900 giây không bắt buộc bao phủ hết vùng lớn.

## 24: Thực nghiệm đăng ký trước

Cùng bản đồ, nạn nhân, mô hình vật lý, cảm biến và thời gian tối đa 900 giây;
chỉ khác chính sách M2/belief_search. Gió bằng không trong S01 để cô lập chính sách.
Pilot: 96010/96011. Evaluation mới: 6100–6129, 30 cặp. Validation khóa:
6200–6229, không dùng để chỉnh thuật toán. Không thay thế lỗi hoặc lần về sớm.

Chỉ số chính: số nạn nhân duy nhất phát hiện / tổng nạn nhân thật do evaluator biết.
Chỉ số bổ sung: thời điểm phát hiện đầu tiên và đạt 25/50/75/100%, Wh/quãng đường
đến cùng mức tìm kiếm, coverage P1/P2, năng lượng toàn chuyến, thời gian, về có dự trữ
và latency tính toán. Mốc chưa đạt là dữ liệu kiểm duyệt/`null`, không phải thời gian 0.
So sánh thời gian chỉ trên nhóm đạt mục tiêu cần ghi rõ số lượng và nguy cơ chọn mẫu;
luôn báo tỷ lệ đạt trên toàn bộ 30 lần của mỗi phương pháp.

Mỗi run giữ metadata/environment/telemetry/summary/trajectory, scan events và
`operational_observations.jsonl`; nguồn ZIP và cấu hình trong manifest của cohort.
Không sửa lại dataset cũ để hợp đề mới. Kết quả và audit thực tế được bổ sung sau chạy.

## 25: Dataset rủi ro vận hành hiện tại

`configs/risk_operational.yaml` là hợp đồng `operational-current-state-v1`,
tách biệt nhãn phơi nhiễm môi trường 15 giây của AI v2 trước đây.
Chín đầu vào: độ cao (m), khoảng cách tới điều khiển (m), áp suất (Pa), nhiệt độ
(°C), gió (m/s), tỷ lệ pin, tiêu hao (Wh/s), tình trạng động cơ và chất lượng GPS.
Chỉ lấy quan sát hiện tại; ID nhiệm vụ, seed, lớp nhãn và tương lai không vào model.

Độ cao cố định trong từng nhiệm vụ mặt phẳng; áp suất tham chiếu bằng
`P0 * exp(-altitude / scale_height)` cộng sai lệch mô phỏng. Đây không phải cảm biến
độc lập đã hiệu chuẩn. Dữ liệu huấn luyện là các chuỗi nhiệm vụ tổng hợp với sự
suy giảm theo thời gian; không được mô tả là log UAV thật hoặc toàn bộ dữ liệu
đến từ bộ điều phối chuyến bay. Log cảm biến của chuyến tìm kiếm được lưu riêng
để replay trên cùng giao diện, chưa có nhiễu/độ trễ của thiết bị thật.

Nhãn = mức cao nhất khi các yếu tố vượt ngưỡng vận hành giả định, công bố đầy đủ
trong YAML. Không phải xác suất tai nạn hay dự báo lỗi trong tương lai. Tình trạng
động cơ là chỉ số mô phỏng; chưa có mô hình vật lý hỏng hóc động cơ.

Train: 120 nhiệm vụ, seed 7100–7219; validation: 30, seed 7300–7329; test: 60,
seed 7600–7659. Mỗi nhiệm vụ 60 quan sát, bước 10 giây. Dải 7400–7459 được giữ làm phát triển vì fixture kiểm thử ban đầu đã dùng một phần; unit test nay dùng các dải 17100/17300/17400 riêng. Chọn DT/RF/XGBoost theo
F1 validation, cố định lựa chọn trước đánh giá test. Giữ report và predictions
của cả ba model, confusion matrix, Critical recall/misses, false alarms, số sự
kiện Critical độc lập và thời gian cảnh báo giả. Xác suất chưa hiệu chuẩn.

Vì nhãn do luật tạo ra, chính bộ luật có lợi thế biết cách tạo nhãn. Phải báo cáo
trung thực nếu AI không tốt hơn luật; không dùng F1 làm bằng chứng tăng hiệu quả
nhiệm vụ. Các nhiệm vụ test độc lập với train, nhưng cùng cơ chế sinh, chưa phải
kiểm chứng chuyển miền hoặc trên thiết bị thật. Chạy lại cùng seed là tái lập,
không phải một bộ test mới độc lập để tiếp tục tune.

## 26: Cảnh báo và khuyến nghị cho người điều khiển

Trong tab Đánh giá AI, panel vận hành cho phép nhập trạng thái hoặc xem packet
của chuyến bay mới đã chọn. Hiển thị riêng AI phân hạng, kiểm tra ngưỡng, mức cảnh
báo và khuyến nghị xử lý. Cảnh báo giữ mức cao hơn giữa AI và ngưỡng quan sát;
AI phân hạng thấp không che được ngưỡng Critical. Lý do liệt kê là kiểm tra ngưỡng,
không được diễn giải như giải thích nhân quả bên trong model.

Từ chối dữ liệu thiếu, ngoài miền hoặc quá cũ. Mốc khởi tạo chưa đo được tiêu hao
phải để thiếu; chọn mốc sau để đánh giá. Không có lệnh bay hoặc trigger M4 từ panel.
Bộ AI môi trường cũ vẫn được xem riêng và không đổi nghĩa nhãn.

## Lệnh chạy PowerShell tại thư mục gốc

```powershell
python -B -m pytest tests -q -p no:cacheprovider
python -B scripts/run_demo.py --config configs/assignment.yaml --method m2 --seed 96010
python -B scripts/run_demo.py --config configs/assignment.yaml --method m3 --seed 96010
python -B scripts/run_research.py --config configs/experiments_assignment.yaml --mode pilot
python -B scripts/run_research.py --config configs/experiments_assignment.yaml --mode evaluation
python -B scripts/run_operational_risk.py
python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501
```

Không chạy validation 6200–6229 để chọn tham số. Các lệnh tạo thư mục mới, không ghi đè.
Xem kết quả từ dữ liệu đã lưu vẫn được sau khi đóng mô phỏng.


## Kết quả đã chạy và audit ngày 07/11/2026

Bộ chính: `data/scenarios_output/assignment_evaluation_20261107_v1/`.
60/60 lần chạy, 30 cặp; không lỗi Python, source không đổi trong khi thu dữ liệu.
Audit xác nhận 17.375 scan events, 17.463 hàng telemetry và packet vận hành,
đúng ghép cặp thế giới, số nạn nhân, P3 rỗng, mask P1/P2, đồng hồ, chi phí dự đoán/
thực thi, pin không âm và hash nguồn ZIP/scan. Xem `collection_audit.json`.

- M2: tỷ lệ phát hiện trung bình 77,50 ± 18,69%; tìm đủ 8 người ở 8/30 nhiệm vụ.
- Niềm tin: 99,58 ± 2,28%; tìm đủ 8 người ở 29/30 nhiệm vụ.
- Chênh lệch tỷ lệ theo cặp +22,08 điểm phần trăm; bootstrap95% [15,42;28,34]pp.
- Cả hai về có dự trữ 30/30. M2 hoàn thành bao phủ P1/P2 và về trạm 2/30;
  niềm tin 15/30. Các lần còn lại vẫn giữ returned_early, không sửa trạng thái.
- Cùng mức tìm 50% nạn nhân, cả30 cặp đều đạt: M2 trung bình450,50s/17,97Wh;
  niềm tin206,80s/8,25Wh. Chênh lệch theo cặp −243,70s/−9,72Wh/−826,49m.
- Năng lượng toàn chuyến35,678±0,685Wh →35,810±0,118Wh; thời gian894,28±17,08s
  →898,40±3,02s. Không kết luận giảm năng lượng toàn chuyến.
- Quãng đường toàn chuyến3046,26±64,53m →3031,33±21,06m; coverage P1/P2
  77,60±14,42% →99,37±1,00%. CPU lập kế hoạch cộng dồn .042s →5,656s/nhiệm vụ
  trong đợt hai worker; không là cam kết deadline điều khiển trực tuyến.

Mốc75% chỉ có18 cặp cùng đạt; mốc100% chỉ8 cặp cùng đạt, nên không suy diễn trung
bình nhóm đạt thành hiệu quả vô điều kiện. S01 không gió; chưa mở rộng kết luận
này sang môi trường động. Validation6200..6229 vẫn chưa mở. Không tune trên6100..6129.

Pilotv1 giữ3 hoàn thành/1 lỗi khóa file Windows, không xóa. Sửa atomic JSON với
retry có giới hạn cho lỗi chia sẻ Windows; lỗi quyền thật vẫn được raise. Pilotv2
4/4 hoàn thành, audit đạt trước khi mở evaluation. Kết quả cũ giữ nguyên.

Dataset vận hành chính thức:
`data/risk_dataset/processed/operational_v1/20261107T074324_080082Z_50d0dc11/`.
12.600 quan sát/210 nhiệm vụ;120train/30validation/60test. Source và dataset/ZIP hash
đã kiểm tra. XGBoost được chọn theo validationF1 .9283, rồi mới mở test:
DT F1 .9351, RF .9507, XGB .9174; luật tạo nhãn1.0000.
XGB Critical recall75,06%, bỏ sót201/806 mẫu,6/74 đợt liên tiếp; trong54 mission
có Critical,3 mission bị bỏ sót mọi quan sátCritical.74 đợt không phải74 sự kiện
độc lập: đơn vị độc lập là mission.26 báo động giả/1832 mẫuLow/Medium,260 giây
mẫu theo quy ước mỗi hàng10s. Không chọn lại RF dựa trên test; giữ nguyên kết quả.

Kết luận AI: đã có phân hạng/cảnh báo/khuyến nghị theo yêu cầu, **chưa chứng minh
AI hơn luật**. Panel dùng kiểm tra ngưỡng bổ sung để AI không che cảnh báoCritical;
đó là cơ chế kết hợp luật, không được báo như kết quả thuầnAI. M4 không bật.

Kiểm thử toàn bộ:298 pass/161,91s sau thay đổi simulator/dataset. Thay đổi UI đọc
cohort trước khi tải telemetry được kiểm thử riêng sau đó. Mở kho thật trước sửa
vượt60s; giữ bằng chứng thất bại và kiểm tra lại sau sửa, không coi unit test thay
cho kiểm chứng giao diện thực tế.


### Kiểm chứng web cuối cùng

23 test hồi quy web/AI pass trong58,42s, không warning. Web chọn bộ trước khi đọc
telemetry; bộ17.463 hàng mở khoảng12,03s trong lần đo. AppTest dùng kho thật và
model thật kiểm tra thành công:60 chuyến/17 hoàn thành/60 về trạm, nhập lỗi động
cơ nhận cảnh báoCritical, chuyển sang packet chuyến bay nhận phân hạng AI.
Nhãn widget cố định qua tương tác. Các test cũ dùng fixture độc lập với dữ liệu thật.

Nếu web đang mở từ trước, dừng tiến trình bằng Ctrl+C trong terminal chạy Streamlit
rồi chạy lại lệnh Streamlit ở trên để nạp toàn bộ module mới. Chọn bộ
“SAR-P12-EVAL · Đối chứng tìm kiếm nạn nhân P1/P2”, rồi tab“Đánh giá AI” để dùng panel vận hành.
Muốn chỉ xem kết quả đã có không cần chạy lại benchmark hoặc huấn luyện.

Nguồn cuối được lưu tại results/assignment_delivery_20261107_v1/source_snapshot.zip
và delivery_manifest.json. Dataset và các cohort vẫn ở đường dẫn riêng đã nêu;
ZIP nguồn không chứa chúng và không phải backup sang thiết bị khác.
