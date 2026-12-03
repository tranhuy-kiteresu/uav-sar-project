# Rà soát A*, heuristic và hiệu quả tìm kiếm — 03/11/2026

## Kết luận và mục tiêu người dùng vừa xác nhận

Ưu tiên tìm thấy nhiều nạn nhân nhất; chỉ quét những vùng cần thiết để tiết kiệm
năng lượng; thời gian nhiệm vụ phụ thuộc điều kiện môi trường. Coverage không còn
là mục tiêu chính độc lập. Đây là định hướng nghiên cứu do người dùng nêu, chưa có
ngưỡng số về tỷ lệ phát hiện hay hạn thời gian để kết luận đạt một quy định cụ thể.

Chưa phát hiện sai nghiệm tối ưu của A* trên các đồ thị hợp lệ đã kiểm tra. Có các
hạn chế rõ ràng ở chi phí nối đoạn, lựa chọn waypoint, mô hình cảm biến/gió và mục
đích fitness. Rà soát này không sửa thuật toán vận hành, trọng số hoặc artifact cũ.

## 1. Checklist 28/10 không còn là trạng thái hiện tại

scripts/run_demo.py hiện import bộ điều phối chung, không import fixture từ tests.
mission_controller.py tạo env mới, gọi env.step(0.0) trước UAV, ghi cả đường về,
metadata/telemetry/summary và trạng thái thật. Bộ chạy chung và dashboard đã có.
Không dùng 77 pass/1 fail hoặc 94 test trong snapshot lịch sử làm kết luận hôm nay.

Hôm nay chạy tests/test_astar.py, test_energy_model.py, test_research_fitness.py,
test_baselines.py: **56 pass / 5.69s**. Không chạy lại toàn bộ suite trong lượt này.

## 2. A* đang tối ưu gì?

src/uav_sar/planning/astar.py:
- _chebyshev thực chất tính octile: max(dx,dy)+(sqrt(2)-1)*min(dx,dy).
- Không truyền EnergyModel: g là tổng độ dài theo ô cộng phạt risk trung bình hai
  đầu mỗi cạnh. Không có risk thì đây là đường ngắn nhất giữa hai điểm trên lưới,
  với láng giềng/cấm cắt góc đã khai báo; không phải đường tối ưu cả nhiệm vụ SAR.
- Với EnergyModel: g là năng lượng bay+quét chuẩn hóa cộng risk; h=0 (Dijkstra).
  Điều này giữ tính tối ưu chi phí trên snapshot nhưng có thể duyệt nhiều nút.
- Cận dưới heuristic hợp lệ giúp giảm công tìm kiếm; không tự cải thiện giá trị
  đường ngắn nhất theo cùng hàm chi phí. Không dùng Manhattan cho lưới có chéo
  với chi phí sqrt(2), hoặc tăng hệ số heuristic rồi tuyên bố vẫn tối ưu tuyệt đối.

Kiểm chứng bổ sung: script audit dùng Dijkstra riêng và tự tính lại công thức chi
phí cạnh, không gọi _step_cost/path_cost/dijkstra_from của project. 80 trường hợp,
74 có đường,6 không có đường; sai khác chi phí tối đa7.11e-15. Phép đối chiếu vẫn
chia sẻ định nghĩa láng giềng GridMap; không chứng minh mô hình vật lý đúng.

Tài liệu gốc: [Hart, Nilsson, Raphael,1968](https://ai.stanford.edu/~nilsson/OnlinePubs-Nils/PublishedPapers/astar.pdf).
Phủ vùng là bài toán khác với nối hai điểm: [Choset,2001](https://publications.ri.cmu.edu/coverage-for-robotics-a-survey-of-recent-results).

## 3. Năm hạn chế cần ưu tiên

### 3.1 Nối đoạn chính chưa tối ưu năng lượng

mission_controller.py:496/508, planning/replanner.py:24 và
planning/ga/chromosome.py:100 gọi A* không truyền EnergyModel/gió.
fitness.py:109 xây cây về trạm theo khoảng cách rồi mới định giá bằng WindBudget.
Controller:540–553 chọn giữa hai đường về đã khai báo, không tìm nghiệm năng lượng
nhỏ nhất trên toàn đồ thị. Đây là giới hạn hiện có, chưa phải lỗi h gây đường dài.

Nếu thay bộ nối: cập nhật cả controller, chromosome, fitness, replanner và khóa
cache. Không chỉ sửa h trong astar.py. Khóa cache hiện không cần chứa gió/năng lượng
vì bộ nối chưa dùng chúng; nếu thêm đầu vào phải cập nhật khóa tương ứng.

### 3.2 Tập đầu–cuối hàng không bảo đảm quét hết vùng

coverage.py:row_endpoints chọn đầu/cuối từng khoảng trống, không bắt buộc đi hết
các ô trong khoảng. Controller bỏ waypoint nếu bản thân ô đó đã được quét. Việc
đầu/cuối đã quét không chứng minh toàn vùng giữa chúng đã quét.

Audit có bản đồ liên thông78ô, bán kính1, không giới hạn pin, không risk; thực hiện
đúng quy tắc bỏ waypoint đã quét, kể cả đường về, vẫn chỉ quét77ô. Ô(7,4) còn thiếu.
JSON của script chứa toàn bộ grid và đường để người dùng kiểm tra.
Đây là phản ví dụ cho cam kết phủ kín; không khẳng định là nguyên nhân duy nhất
của coverage thấp trong benchmark vốn còn bị giới hạn pin/sự cố.

### 3.3 Fitness tối ưu coverage, chưa trực tiếp tối ưu tìm nạn nhân

configs/fitness_weights.yaml dành45% cho weighted coverage. Fitness không dùng
xác suất phát hiện, niềm tin nạn nhân hay xác suất bỏ sót sau quét. Điều này tránh
lộ vị trí nạn nhân ẩn, nhưng chưa sát mục tiêu mới của người dùng.

uav_model.py:119–121 đánh dấu scanned tách biệt với _detect_victims:233–236.
Một vùng đã quét không đồng nghĩa mọi nạn nhân tại đó đã được phát hiện.
Mặc định P_D=.85 là giả định, chưa hiệu chỉnh bằng cảm biến thật; nếu chỉ quan sát
một lần, xác suất bỏ sót theo mô hình là15%. Không thể suy ra độ tin cậy thực tế.

Với giả định các lượt độc lập và P_D không đổi, k lượt cho xác suất phát hiện
1-(1-.85)^k; mô hình cảm biến cần kiểm chứng giả định độc lập trước khi áp dụng.
Không tăng bán kính/P_D hoặc đưa tọa độ nạn nhân ẩn vào planner để làm đẹp kết quả.

### 3.4 Nối năng lượng có thể khai thác hạn chế của mô hình gió

Ví dụ3x3, start(0,1),goal(2,1), gió FROM+x4m/s, cùng UAV5m/s:
- Đường thẳng20m:22s,1.23889Wh, gồm quét.
- Đường hai bước chéo28.284m:15.0248s,.76842Wh theo mô hình hiện tại.

Bộ tìm đường làm đúng hàm chi phí. Mô hình chỉ chiếu gió lên hướng bay, chưa xử lý
đầy đủ gió ngang/quan hệ vector vận tốc, gia tốc và năng lượng đổi hướng.
Vì thế chưa nên coi đường năng lượng này là quỹ đạo tốt hơn ngoài thực tế hoặc
bật energy-aware đại trà rồi kết luận thiết kế UAV đã được tối ưu.

### 3.5 Thời gian và cảm biến chưa có hợp đồng chấp nhận nhiệm vụ mới

UAV tham chiếu: pin80Wh,dự trữ20%=16Wh,tốc độ5m/s, ô10m, bán kính quét1ô,
quét1s sau mỗi bước, giới hạn gió4m/s trong config faults-quality; chưa có UAV thật.
experiments.time_budget_s của bộ này=null. Tính toán GA offline chưa bị trừ toàn bộ
wall latency vào thời gian bay. Vì vậy chưa có cơ sở khẳng định hạn thời gian SAR.
Chưa có động lực học/đổi hướng/hạ cánh/độ cao-camera-che khuất cho UAV thật.

## 4. Đọc lại120chuyến đã lưu, không chạy lại mô phỏng

Nguồn: data/scenarios_output/faults_quality_evaluation_20261101_v2/.
Mỗi nhóm30seed, mỗi chuyến có8nạn nhân thực được sinh. Dưới đây mean±sampleSD:

- S03 quét hàng:5352.05±10.77m; coverage33.85±1.53%; tìm2.77±1.98/8người.
- S03 quét có luật:5314.25±394.80m; coverage28.76±2.39%; tìm2.50±1.96/8người.
- S04 quét hàng:1460.11±28.35m; coverage10.37±1.48%; tìm.60±.93/8người.
- S04 quét có luật:308.84±2.10m; coverage3.20±.29%; tìm.20±.41/8người.

Tất cả120chuyến returned_early, không phải completed. Đây là mô tả, chưa phải kiểm
định ưu thế nạn nhân của chính sách. S03 luật giảm phơi nhiễm nguy hiểm theo benchmark
đã đăng ký nhưng đánh đổi coverage. S04 luật về ngay khi gặp lỗi pin, chưa tối ưu
phần tìm kiếm còn lại; không suy ra tốt hơn từ đường ngắn.

Tỷ lệ bước search thành công không tăng coverage: S03 quét hàng38.01±5.11%,
quét có luật53.78±5.03%. Số này không gồm return và không nói các bước đều vô ích:
có thể cần để tránh vật cản/nguy hiểm hoặc thử phát hiện lại. Cần tách độ lợi quét,
chi phí đi nối và an toàn khi thiết kế lại thứ tự mục tiêu.

## 5. Đề xuất để người dùng kiểm chứng trước khi đổi thuật toán

Giữ protocol/kết quả cũ. Đăng ký một biến thể mới theo mục tiêu tìm nạn nhân:

1. Mục tiêu chính: tối đa số nạn nhân phát hiện kỳ vọng trong pin/thời gian khả thi.
   Chấm kết quả bằng tỷ lệ thực tìm được trên số nạn nhân ground truth sau chuyến.
   Khi lợi ích tương đương, ưu tiên năng lượng thấp hơn rồi đường/thời gian ngắn hơn.
2. Chọn vùng từ bản đồ niềm tin nạn nhân, xây từ prior theo vùng và thông tin quan sát
   đến hiện tại. Ưu tiên theo độ lợi phát hiện kỳ vọng trên chi phí; cập nhật niềm tin
   sau quét và cân nhắc quét lại có mục đích. Đây là heuristic, chưa tối ưu toàn cục.
3. Coverage là chỉ số kiểm chứng, không tự động phải đạt100% và cũng không tối thiểu
   hóa nó độc lập: nghiệm không quét/không tìm thấy ai sẽ tiết kiệm nhất nhưng sai mục tiêu.
4. Giữ kiểm tra pin hiện tại+đường về+dự trữ và quan sát nguy hiểm. Khai báo deadline
   theo họ môi trường trước khi đánh giá; không biết trước lịch sự cố trong planner.
5. Sửa/kiểm chứng hợp đồng gió/đổi hướng trước khi dùng cost năng lượng làm quyết định
   chính; sau đó mới thêm cận dưới heuristic năng lượng nếu cần giảm latency.
6. Đối chứng từng thay đổi với cùng bản đồ/nạn nhân/thời tiết và seed tách biệt.
   Pilot nhỏ trước, sau đó ít nhất30cặp mới/họ môi trường; báo mean±std và chênh lệch
   ghép cặp của tỷ lệ phát hiện, thời gian tìm thấy đầu tiên, năng lượng, risk, về trạm,
   coverage và latency. Không tune trên bộ AIholdout đã xem hoặc ghi đè cohort cũ.

Ngưỡng tỷ lệ phát hiện mong muốn và deadline từng môi trường chưa được người dùng
định lượng. Có thể lập đường đánh đổi phát hiện–Wh–thời gian trước, thay vì tự gán
một tỷ lệ hoặc thời hạn rồi gọi đó là quy định. Chưa sửa fitness chính thức/M4.

## 6. Người dùng tự kiểm chứng

Từ thư mục project, PowerShell:

```powershell
python -B -m pytest tests/test_astar.py tests/test_energy_model.py tests/test_research_fitness.py tests/test_baselines.py -q -p no:cacheprovider
python -B scripts/audit_path_planning.py
python -B scripts/audit_path_planning.py --cohort data/scenarios_output/faults_quality_evaluation_20261101_v2
```

Script chỉ in JSON, không tạo run, không sửa dữ liệu. Để đọc gọn trong PowerShell:

```powershell
$audit = python -B scripts/audit_path_planning.py --cohort data/scenarios_output/faults_quality_evaluation_20261101_v2 | ConvertFrom-Json
$audit.shortest_path_oracle
$audit.wind_objective_example | ConvertTo-Json -Depth 6
$audit.row_endpoint_coverage_example | Select-Object free_cells, covered_cells, uncovered
$audit.saved_cohort | ConvertTo-Json -Depth 8
```

Kỳ vọng:80đối chiếu chi phí không sai, ví dụ gió20m so28.284m, ví dụ phủ vùng77/78.
Script có assert; nếu thay thuật toán khiến phản ví dụ biến mất, cần đọc lại bằng
chứng thay vì bỏ assert hoặc dùng kết quả cũ cho source mới.
