# Quyết định thiết kế

| Mục | Quyết định | Lý do |
|-----|-----------|-------|
| Bản đồ | Lưới 2D 40x40, ô = 10 m | Đơn giản, hợp A*/GA |
| Vật cản | Cụm hình chữ nhật, ô cô lập → thành vật cản | Mọi mục tiêu đều tới được |
| Vùng ưu tiên | P1 lõi tròn, P2 vòng ngoài, còn lại P3; trọng số 3/2/1 | Coverage có trọng số |
| Nạn nhân | Ẩn đến khi vào vùng quét; xác suất rơi vào vùng 0.5/0.3/0.2 | Phản ánh ưu tiên tìm kiếm |
| Quét | Footprint tròn r=1 gồm tối đa 5 ô trước lọc biên/vật cản; detection_prob cấu hình được | Coverage khác xác suất phát hiện nạn nhân |
| Di chuyển | 8 hướng, cấm cắt chéo góc vật cản | An toàn, nhất quán với A* |
| Năng lượng | E = P·t, có xấp xỉ headwind và chi phí hover khi quét | Chưa hiệu chỉnh bằng dữ liệu bay thật |
| Greedy demo | Tạm thời, không phải thuật toán đề xuất | Chỉ chứng minh UAV bay/quét được |

## Hạn chế đã biết
- Bản đồ sinh ngẫu nhiên, không phải địa hình thật.
- Mô hình năng lượng và cảm biến đơn giản hóa.
## Quy ước tính quãng đường

Tọa độ waypoint sử dụng đơn vị ô lưới.
cell_size là kích thước một ô, đơn vị mét.

Với đường thực thi p[0], ..., p[n]:

D = cell_size * tổng hypot(
    x[i+1] - x[i],
    y[i+1] - y[i]
)

- Bước ngang/dọc dài cell_size.
- Bước chéo dài sqrt(2) * cell_size.
- Quãng đường nhiệm vụ bao gồm đoạn về điểm hạ cánh.
- Báo cáo riêng planned_distance và executed_distance nếu có cả hai.
- Không dùng số bước làm đại diện cho mét khi cho phép bước chéo.

## Phân tầng thuật toán

- A*: tìm đường giữa hai điểm trên bản đồ.
- Coverage policy: chọn vị trí quét và thứ tự mục tiêu.
- GA: tối ưu danh sách waypoint theo fitness.
- Re-planner: lập lại phần nhiệm vụ còn lại từ trạng thái hiện tại.

## Điều kiện đánh giá tối ưu quãng đường

Đánh giá trong cùng bản đồ, vị trí nạn nhân, lịch sự kiện
và quy ước mô phỏng.

Báo cáo đồng thời:
- Quãng đường thực thi.
- Coverage có trọng số.
- Năng lượng.
- Số nạn nhân phát hiện.
- Trạng thái kết thúc và việc về điểm hạ cánh.

Đường ngắn do nhiệm vụ thất bại hoặc dừng sớm
không được tự động coi là kết quả tốt hơn.

## Bản kiểm chứng nền ngày 28/10/2026 (lịch sử trước bước 3)

### Bằng chứng và phạm vi

- `python -B -m pytest tests -q -p no:cacheprovider`: **94 passed**.
- Đã kiểm chứng unit test các event, pin, thời gian, gió, decode và bonus P1.
- `python -B scripts/run_demo.py --help` dừng tại import fixture từ tests,
  báo ModuleNotFoundError: No module named 'tests'. Chưa chạy xong S01/S03 qua CLI.
- Đọc AST/mã demo thấy đoạn về trạm nằm ngoài main(); báo cáo/lưu ảnh nằm trong
  nhánh thất bại. File đúng cú pháp Python nhưng sai phạm vi thực thi.
- Kết quả pytest không bao gồm việc chạy entry point demo và không chứng minh
  tối ưu quãng đường hay khả năng bay thực tế.

### Sự kiện động

- Event có hiệu lực trong [start, end); thiếu end hoặc end=null nghĩa là không hết hạn.
- Điều kiện hoạt động được kiểm tra bên trong vòng lặp, cho từng event.
- Test đã có: trước/đúng start, trong/đúng end, end=null và thiếu end.
- Còn thiếu test riêng cho danh sách rỗng và hai event bắt đầu khác thời điểm.
- Test S03 cho UAV quét tại chỗ qua mốc 120 giây và xác nhận risk_map > 0;
  không chứng minh UAV tránh nguy hiểm, re-plan hoặc tìm cứu nạn thành công.

### Hành động UAV, pin và thời gian

- move_to() gồm bay một ô rồi scan(); kiểm tra đủ tổng fly_wh + scan_wh trước khi bay.
  Thiếu pin trả False, giữ nguyên trạng thái, coverage và đồng hồ.
- scan() riêng thiếu pin phát sinh ValueError trước khi thay đổi trạng thái.
- Khởi tạo tại trạm có đánh dấu quét/phát hiện miễn phí theo giả định hiện có;
  cần giữ cùng giả định giữa các phương pháp so sánh.
- env.t là đồng hồ chính; UAV._advance_time(dt) gọi env.step(dt), rồi gán
  state.time_s = env.t. UAV được tạo với time_s = env.t.
- Gió được lấy tại đầu bước bay; môi trường cập nhật sau pha bay và sau pha quét.
  Chưa mô phỏng tác động liên tục của sự kiện xuất hiện giữa một bước.
- Trong demo, env.step(0.0) hiện còn ở trong vòng lặp; cần chuyển về khởi tạo
  trước UAV. Không được cộng thêm thời gian giả ngoài thời gian hành động.
- Kiểm tra pin không âm cho từng hành động không bảo đảm đủ pin về trạm.
  return_cost_wh() hiện chưa cộng năng lượng quét, trong khi follow_path() vẫn quét.
  Cần xét cả chi phí đi tới mục tiêu trước khi quyết định còn đủ đường về.

### Quy ước gió và đối chứng

- YAML dùng wind_dir_deg; Weather lưu wind_dir; hàm năng lượng nhận wind_dir_deg.
- GA và UAV hiện đọc Weather.wind_dir. Test GA đọc gió và test dự đoán/thực thi
  một bước gió cố định đều pass.
- Công thức hiện dùng headwind = wind_speed*cos(move_dir-wind_dir):
  hướng trùng wind_dir được tính là ngược gió. Góc tham chiếu trục tọa độ lưới;
  không tự coi +y là Bắc khi mảng bản đồ dùng chiều y hướng xuống.
- Công suất tuyến tính theo headwind và sàn tốc độ là xấp xỉ, chưa phải mô hình
  khí động học đã hiệu chỉnh. Test nhất quán không đồng nghĩa độ chính xác vật lý.

### A*, risk và decode

- configs/fitness_weights.yaml có path_planning.risk_weight = 1.0.
  Đây là hệ số chi phí risk của A*, khác w4_risk của fitness toàn nhiệm vụ.
- FitnessEvaluator và GAPlanner đều truyền hệ số này vào decode; xác nhận qua đọc code,
  còn thiếu test riêng theo dõi toàn bộ đường truyền cấu hình tới kết quả GA.
- Chromosome.decode() tính lại đường mỗi lần; _full_path chỉ là kết quả gần nhất.
  Property valid cũng decode lại. Test risk đổi tại chỗ và vật cản chặn đường đều pass.
- Chi phí đường hình học: ngang/dọc 1, chéo sqrt(2), không cắt góc vật cản.
  BFS demo tối ưu số cạnh, không bảo đảm tối ưu mét khi cạnh có độ dài khác nhau.
- A* hiện vẫn dùng octile heuristic (hàm đặt tên _chebyshev) trong chế độ năng lượng.
  Còn phải kiểm chứng cận dưới khi gió thuận làm chi phí giảm; có thể dùng h=0
  làm mốc đối chứng và so với Dijkstra trên cùng chi phí.
- path_cost()['total'] hiện cộng movement + risk, chưa phản ánh năng lượng chuẩn hóa
  như _step_cost() khi energy_model được cung cấp. Không dùng total đó để kết luận
  energy-aware A* tối ưu cho tới khi cách tính được thống nhất.
- Tính lại đường có thể tăng latency; chỉ khôi phục cache theo phiên bản đầu vào
  sau khi đo hiệu năng và có test invalidation. Không dùng riêng id(risk_map).

### Fitness tham chiếu và thực tế

- Thiết kế tham chiếu dùng mean risk; code lấy mean của max(1, len(path)//4)
  điểm risk cao nhất. Đây là thống kê đuôi theo vị trí, không phải xác suất sự cố.
- D_n, T_n, E_n bị chặn tại 1; code thêm bonus P1 = 0.1*w5*p1_ratio và chặn fitness
  dưới tại 0. Hệ số bonus còn hard-code; coverage đã có trọng số ưu tiên.
- Test bonus hiện giữ cùng đường và coverage, thay giá trị bonus bằng monkeypatch;
  chứng minh độ giảm đúng công thức, không chứng minh hiệu quả tìm kiếm của bonus.
- Test risk tail hiện chủ yếu kiểm tra phép tính thủ công; cần kiểm tra trực tiếp
  ảnh hưởng lên evaluator trước khi kết luận implementation đạt mục tiêu nghiên cứu.
- Các khẳng định tốc độ 20x/100x trong docstring chưa được đo trong đợt kiểm chứng này.

### Điều kiện trước khi thu dữ liệu chính thức

1. Sửa entry point demo, phạm vi main() và vị trí khởi tạo môi trường.
2. Chạy S01/S03, ghi kết quả đồng hồ, pin, coverage, risk và vị trí cuối.
   Ghi thất bại trung thực; về trạm thất bại không được bỏ qua.
3. Bổ sung kiểm thử đường về, pin sát biên, heuristic và risk-weight integration.
4. Tạo mới env/UAV cho mỗi lần chạy; chưa coi reset() đã được kiểm chứng tái lập.
5. Lưu cấu hình, seed, bản đồ, lịch sự kiện, phiên bản simulator/fitness và kết quả
   theo run_id. Không gộp dữ liệu trước/sau sửa simulator như cùng một điều kiện.
6. Sau đó mới so sánh phương pháp, mở rộng Risk AI và dashboard; ít nhất 30 lần
   với cùng bộ môi trường cho mỗi phương pháp và báo cáo cả thất bại.


## Thiết kế lưu thực nghiệm — bước 3, schema v1 (28/10/2026)

Phần này cập nhật trạng thái mới hơn bản kiểm chứng nền phía trên: demo đã được
sửa và chạy thật. Các hạn chế thuật toán/đường về chưa được tự động coi là đã giải quyết.

### Phạm vi thay đổi

- experiments/run_store.py chỉ nhận dữ liệu dict và dùng thư viện chuẩn.
  Việc đọc trạng thái env/UAV nằm ở demo, không thêm dependency vào mô hình bay.
- configs/experiments.yaml quy định output_dir; mặc định data/scenarios_output.
- scripts/run_demo.py chỉ chạy greedy hiện có; sửa import tests và thụt lề,
  khởi tạo env.step(0) trước UAV, ghi từng bước thay cho follow_path không quan sát.
- Chính sách greedy BFS, mô hình pin/gió và ngưỡng must_return được giữ nguyên.
- Default scenario nạp rõ S01 YAML có nhiệt độ 28 C, thay vì Weather fallback 30 C
  trước đây. Snapshot lưu cấu hình thực để tránh trộn hai điều kiện này.

### Danh tính và vòng đời một run

- Thư mục run_id gồm thời gian UTC đến microsecond và UUID; mkdir exist_ok=False.
- metadata.json có schema_version=1, method, simulator_version, seeds, config,
  scenario, code_version, runtime, model_version=null, feature flags và status.
- Greedy không dùng RNG cho planner nên planner seed=null; seed môi trường và
  phát hiện nạn nhân được ghi riêng, hiện cùng giá trị --seed.
- source_version băm tên/bytes các file Python trong src/scripts và requirements;
  cấu hình thực đã nằm trong metadata. Hash không phải Git commit hoặc bản sao code.
- running chỉ là đang ghi. completed yêu cầu coverage đầy đủ và về trạm.
  returned_early là về an toàn nhưng chưa đủ coverage; failed là không về được.
- error/interrupted giữ summary partial=true và last_telemetry, rồi truyền tiếp lỗi.
  Lỗi cấu hình/khởi tạo trước khi mở RunStore chưa có run để lưu.
- JSON ghi qua file tạm rồi replace, CSV flush từng hàng; không bảo đảm fsync hoặc
  phục hồi sau mất điện. Run còn running không được đưa vào nhóm thành công.

### Các artifact và cách đọc

- environment.json lưu trước khi tạo UAV: grid, priority, weights, cell_size_m,
  base_station, victims với found=false, weather, dynamic_events và faults_requested.
  Ground truth của nạn nhân không được dùng làm quan sát đầu vào planner.
- telemetry.csv có run_id/step; initial, từng move_scan, hành động bị từ chối và final.
  Đơn vị: m, s, Wh, m/s, độ và độ C. Coverage/battery_ratio ở dạng tỷ lệ, không phải %.
- Ghi cả thời gian UAV và môi trường, found_victim_ids, coverage P1/P2/P3,
  gió, risk_at_uav/risk_max và active/started/ended_event_ids dạng JSON trong CSV.
- Event IDs là chỉ số trong dynamic_events; ghi event vượt qua trong khoảng giữa
  hai hàng, kể cả event đã kết thúc trong một hành động. Timestamp hàng là cuối
  hành động, không phải thời điểm bắt đầu chính xác trong lịch sự kiện.
- AI chưa tích hợp: JSON null và CSV rỗng. Không dùng risk môi trường làm dự đoán AI.
  planning_latency_s cũng null vì chưa đo; replan_count=0 đúng với greedy.
- summary.json bình thường chứa status/reasons, chỉ số cuối, returned_to_base,
  coverage_complete, covered_cells (x,y), found_ids, số hàng và tên ảnh.
  elapsed_wall_s bao gồm cả tạo artifact/ảnh, không phải latency riêng của planner.
- environment_risk_peak_sampled_at_uav là peak tại điểm lấy mẫu, không phải xác suất
  sự cố hay tích phân mức phơi nhiễm dọc toàn đường bay.
- trajectory.png vẽ ground truth để xem nhanh; không phải ảnh quan sát camera thật.
- --out tạo thêm ảnh dưới <out>/<run_id>/; ảnh gốc luôn thuộc run để không thất lạc.
- read_run() kiểm tra schema, ID, chuỗi step, số hàng; trả scalar CSV dạng chuỗi.
  Summary có thể None khi metadata còn running; run lỗi có thể chưa có ảnh.
- inspect_run.py chỉ đọc artifact, không sinh map hay tạo UAV; đủ dữ liệu để dựng
  lại đường từ CSV và xem coverage cuối từ covered_cells mà không chạy mô phỏng.

### Kết quả kiểm chứng

- Toàn bộ 107 test pass, bao gồm collision, không ghi đè, exception/interrupt,
  null AI, flush, đọc dữ liệu hỏng ID và tích hợp demo nhỏ.
- Hai CLI S01 seed 42 trên bản đồ mặc định: ID khác, toàn bộ telemetry giống nhau
  khi bỏ run_id. Mỗi run 438 hàng, 5809.747468 m, coverage 0.575627,
  returned_early; không khẳng định đã tối ưu đường bay.
- CLI S03 seed 42: 89 hàng, 1122.670273 m, coverage 0.103226, returned_early.
  Event 0 được quan sát ở 123.166522 s, event 1 ở 200.391919 s;
  lịch nguyên gốc vẫn là 120/200 s. Cả ba run về trạm.
- Đã đọc lại ba run qua CLI inspect_run.py và kiểm tra ảnh S01.
- Bằng chứng: results/tables/step3_verification_20261028T093137_283276Z.json.

### Việc cần trước khi so sánh hiệu quả và làm web

- Các artifact là dữ liệu phát triển; chưa phải bộ benchmark 30 seed.
- Chưa xử lý chi phí quét trong đường về, heuristic năng lượng và khác biệt fitness
  đã ghi ở phần lịch sử. Cần gắn phiên bản và giữ dữ liệu cũ khi sửa tiếp.
- Tích hợp baseline trên cùng môi trường, ngân sách và điều kiện kết thúc;
  báo cáo coverage/thất bại cùng distance, không chọn đường ngắn do bỏ dở.
- Chưa có database; dashboard có thể đọc JSON/CSV schema này ở bước sau.
- data/scenarios_output đang bị .gitignore bỏ qua; sao lưu dữ liệu và source riêng.


## Protocol budget-safe-baselines-v2 — bộ chạy và thống kê

### Tiên quyết được chốt

- Chi phí cạnh năng lượng là bay+quét, chuẩn hóa bằng một bước thẳng+quét không gió;
  path_cost.total dùng đúng hàm chi phí cạnh của A*/Dijkstra, energy_wh gồm quét.
- Energy-aware A* dùng h=0 để không đánh giá quá cao cận dưới khi có gió thuận.
  Hình học giữ octile heuristic. Test đối chiếu gió/risk/vật cản qua chín tổ hợp.
- move_to trừ tổng năng lượng nguyên hành động một lần; tránh lỗi pin sát biên do
  hai phép trừ/kiểm tra độc lập. Đồng hồ vẫn cập nhật sau pha bay và pha quét.
- return_cost_wh theo số hop vẫn là cận diagonal/headwind nhưng đã có scan;
  bộ thực thi chung dùng đường về cụ thể, không chỉ đếm hop.

### Bộ thực thi chung và giới hạn bảo đảm

- integration/mission_controller.py là nơi phối hợp env/UAV/planning và thu dữ liệu.
- Home paths tìm một lần bằng Dijkstra hình học trên bản đồ tĩnh; mọi target nối A*.
- Trước từng bước tìm kiếm: tính năng lượng bước đó + đường về từ vị trí kế tiếp
  + reserve_ratio*capacity. Nếu vượt ngân sách, dừng tìm kiếm rồi thực thi đường về.
- Gió constant tính đúng hướng từng cạnh; ramp/sine lấy wind_max trong envelope
  đã công bố và coi mỗi cạnh là ngược gió để có dự trữ bảo thủ.
- Envelope là giả định kịch bản, không phải bảo đảm trước gió vượt biên/motor fault.
  Từ chối faults và loại event obstacle/no_fly chưa triển khai, không tạo kết quả giả.
- Nếu time_budget_s được đặt, xét cả thời gian bước tới và về; mặc định null, chưa giới hạn.
- M1 cố định một thứ tự ngẫu nhiên; M2 quét ô trống theo hàng xen chiều;
  M3 chọn/sắp waypoint bằng GA một lần. Bỏ target đã quét, cùng quy tắc dừng và dự trữ.
- M3 còn thiếu coverage khi hết waypoint được ghi plan_exhausted; không tự thêm
  vòng GA/re-plan để thay baseline tĩnh. GA tuân thủ 4/8 hướng trong fitness và đường cuối.
- Greedy giữ selector ưu tiên gần/trọng số, nhưng dùng chung connector và dự trữ v2;
  dữ liệu v1 cũ không phải đối chứng trực tiếp khi giao thức thực thi đã đổi.
- Planning chạy theo đồng hồ CPU riêng, chưa tiêu tốn thời gian bay/pin trong mô phỏng;
  planning_latency_s đo lập plan và routing, không phải độ trễ end-to-end hệ UAV thật.

### Tương thích và thống kê

- Metadata giữ artifact schema v1, thêm protocol, study_group, pair_key, planner_signature,
  profile, planner_config, planning_clock_policy và return_cost_policy.
- study_group băm source/protocol, scenario, tham số vật lý và sinh môi trường, time budget;
  không gộp dữ liệu source hoặc giao thức khác. pair_key thêm snapshot và seed môi trường/phát hiện.
- planner_signature tách cấu hình GA/fitness và policy; tránh gộp nhiều siêu tham số thành một method.
- So sánh mean/std theo nhóm/scenario/variant, std mẫu ddof=1; n<2 để trống.
  Báo n_runs/n_finalized/n_environment_seeds, error/running và tỷ lệ về/hoàn thành/đạt mục tiêu.
- Coverage mục tiêu là tỷ lệ ô trống đã quét, không phải weighted coverage;
  distance_at_target_m lấy ở hàng đầu đạt mục tiêu. Chưa đạt để null, không thay bằng 0.
- Trung bình distance_at_target chỉ trên n_target_reached; luôn công bố mẫu số và tỷ lệ đạt,
  không dùng trung bình có điều kiện để che các lần thất bại.
- Ghép cặp chỉ đúng một run/variant/pair_key với cùng study/protocol; nhóm trùng/thiếu
  hoặc chưa đạt metric được đếm rõ. Delta candidate-baseline âm là giảm số đo, chưa tự kết luận tốt hơn.
- Dashboard chỉ đọc CSV/JSON, xem cả dữ liệu cũ bằng nhóm legacy riêng, không chạy simulator.
  Web có cảnh báo smoke và chưa đủ repetitions; n seed lặp không được coi là n môi trường độc lập.

### Kiểm chứng và bằng chứng

- 132 test pass, bao gồm kiểm tra pin sát biên, gió constant/ramp, geometry M3,
  common reserve, từ chối fault chưa hỗ trợ, đọc archive/statistics và AppTest giao diện.
- Sáu run smoke M1/M2/M3 x seed 42/43 đều về với dự trữ; có hai cặp M1/M2 đủ điều kiện
  coverage 90%. M3 đạt 85.555556% và 68.965517%, không được ghi là thắng vì đường ngắn.
- M2/S03 bản đồ mặc định: 4175.979797 m, coverage 30.250896%, returned_early,
  pin cuối 17.713083 Wh; cả hai sự kiện được ghi sau mốc 120/200 giây.
- Bằng chứng cuối: results/tables/baseline_final_verification_20261028T110134_518189Z.json;
  CSV thống kê/cặp cùng timestamp. Các artifact kiểm chứng trước đó giữ nguyên phiên bản.
- Streamlit đã cài, AppTest pass và health/page HTTP 200 ở localhost:8501.
  Chưa kiểm chứng UAV thật, chưa chạy batch research 30 seed hoặc tuyên bố tối ưu toàn cục.

### Hướng cải thiện tiếp theo

- Sửa bài toán chọn waypoint/coverage có ngân sách và kiểm chứng độ nhạy GA;
  chọn trọng số dựa trên nghiên cứu, không chỉnh số liệu để buộc GA thắng.
- Kiểm tra mean/tail risk, bonus P1 và normalization đã ghi ở các phần lịch sử.
- Đo latency cấu hình research trước khi thêm cache routing snapshot; không tái dùng
  đường cũ khi map/risk/tham số thay đổi.
- Tích hợp faults, re-plan và Risk AI với đối chứng bằng luật; tách hiệu quả AI khỏi re-plan.


## Fitness và waypoint v3 — thiết kế đã triển khai

Nguồn định nghĩa hiện hành là AGENTS.md mục 2.1/14 và docs/research_protocol.md;
những phần v1/v2 phía trên là lịch sử, không phải trạng thái fitness hiện tại.

- score_components() dùng trọng số YAML, D/(D+D_ref), T/(T+T_ref), năng lượng khả dụng,
  mean risk và weighted coverage; bỏ bonus P1 và clipping D/T cũ.
- FitnessEvaluator mô phỏng phần tour có ngân sách theo quy tắc controller; footprint
  được biểu diễn bằng bitmask để chấm nhiều chromosome, không dùng nạn nhân ẩn.
- GA dùng toàn bộ đầu/cuối các đoạn trống từng hàng, một warm start theo hàng và
  các hoán vị ngẫu nhiên. Đây không phải phân rã Boustrophedon đầy đủ, không bảo đảm
  coverage toàn bản đồ trong ngân sách. OX/PMX và repair phải giữ cùng tập gene.
- Crossover/copy/repair cùng dùng cache đoạn trong một plan; snapshot key băm grid/risk,
  geometry và risk_weight. Thay grid/risk làm mất hiệu lực; không cache dự báo môi trường động.
- Bộ thực thi thêm objective_components cho mọi method; M3 predicted_components được
  so với thực thi S01. Test bao gồm pin nhỏ/lớn, công thức tay, cache invalidation,
  không rò nạn nhân và lịch sử best fitness không tăng.
- run_research.py ghi manifest trước chạy, tách pilot/evaluation, process pool có thư mục
  case riêng, checkpoint từng kết quả, không thử lại hay thay seed lỗi. Các CSV đọc offline.
- study_group còn tách profile, runtime, fitness_definition và workers_effective;
  không trộn pilot tuần tự với evaluation đồng thời hay dữ liệu protocol cũ.



## Kết quả evaluation đã hoàn tất — 28/10/2026

Đây là kết quả sau đăng ký; không thay cấu hình theo số đo evaluation.

- Pilot: data/scenarios_output/research_pilot_20261028T120921_382558Z_910c559a/.
- Evaluation: data/scenarios_output/research_evaluation_20261028T121751_438748Z_e8e09d86/.
- 90/90 run, mỗi method 30 seed độc lập; source_unchanged=true, Python/read errors=0.
- 30 cặp hợp lệ cho weighted coverage/coverage/fitness ở mỗi so sánh M3-M1/M2.
- Thống kê dưới dùng mean ± std mẫu, ddof=1; tỷ lệ coverage biểu diễn %.
- M1: weighted coverage 57.3814 ± 5.3405%; coverage thường 57.2079 ± 4.5371%; D 5589.095 ± 34.540 m; E 63.886253 ± 0.086263 Wh; fitness 0.454268 ± 0.024111; latency 0.0653 ± 0.0087 s.
- M2: weighted coverage 34.6307 ± 6.1031%; coverage thường 34.4984 ± 2.5487%; D 5407.899 ± 17.768 m; E 63.889346 ± 0.072115 Wh; fitness 0.555094 ± 0.027616; latency 0.0525 ± 0.0077 s.
- M3: weighted coverage 72.9118 ± 2.0306%; coverage thường 70.3802 ± 2.0529%; D 5533.480 ± 27.548 m; E 63.897053 ± 0.065211 Wh; fitness 0.383931 ± 0.009214; latency 57.9359 ± 10.8942 s.
- Weighted coverage delta ghép cặp M3-M1 = +15.5304 ± 6.0767 điểm phần trăm;
  M3-M2 = +38.2810 ± 6.4386 điểm phần trăm. Chưa thực hiện kiểm định giả thuyết.
- Tất cả returned_early do dự trữ; return_rate=100%, completion_rate=0%.
  Mỗi method 0/30 đạt coverage thường 90%; distance_at_target không có dữ liệu,
  không gán bằng 0 và không suy ra giảm quãng đường tại cùng mốc 90%.
- Kiểm toán 45.064 hàng: pin không âm, hai đồng hồ bằng nhau; pin cuối thấp nhất
  16.0025192638 Wh (dự trữ 16 Wh). M3 predicted/actual D,T,E,C,R,F sai lệch bằng 0.
- Mỗi seed có đúng ba method, cùng environment snapshot bỏ run_id và cùng pair_key.
- M3 có 152–195 waypoint; chạy 31–145 thế hệ; F đầu trừ F cuối trung bình 0.0271167.
  Đây chưa là ablation đánh giá GA với cùng một chính sách waypoint.
- Tỷ lệ bước tìm kiếm không tăng coverage (trung bình theo run): M1 27.2833%,
  M2 35.1304%, M3 15.7893%. Dấu hiệu quét lặp của baseline M2 cần nghiên cứu thêm.

### Giới hạn và đợt tiếp theo

Kết quả ủng hộ cấu hình M3 kết hợp row_endpoints + GA trong S01, chưa tách đóng góp
GA khỏi chọn waypoint/warm start. M2 quét hàng là baseline đơn giản, không đại diện
mọi thuật toán coverage. Cần thêm row_endpoints không GA, random cùng pool và một
coverage baseline tốt hơn trong cohort mới. Không sửa đợt đã hoàn tất.

D/T/E tương quan trong vật lý tĩnh; risk S01 bằng 0. Trọng số chưa tối ưu từ dữ liệu
thực. 4 process làm latency phụ thuộc tải; planning hiện offline, không tiêu tốn pin
hoặc đồng hồ bay. Chưa khảo sát dynamic risk, AI, SITL hoặc UAV thật. Chưa tách
variance planner khỏi map bằng nhiều planner seed trên cùng map.


Kiểm tra web sau evaluation: Streamlit AppTest đọc 90 run, ba nhóm method với 30 seed
mỗi nhóm, ghép 30 cặp M3-M1 cho weighted coverage, không exception. HTTP health
http://127.0.0.1:8501/_stcore/health trả 200; bằng chứng trong archive_audit.json.


## Protocol v4: cùng waypoint và kiểm chứng động

Thiết kế/tiên quyết đăng ký tại AGENTS.md mục 15, kết quả và hướng dẫn replay ở
[dynamic_validation.md](dynamic_validation.md). Hai policy row_order/row_random
cùng pool với M3, ghi pool/hash/order; M1/M2 không đổi định nghĩa.

Risk geometry v2: chỉ free cells, đĩa tròn nhất quán với on_path; Weather chặn
profile/period/giá trị không hợp lệ; reset giữ scenario và xóa trạng thái activation.
Đồng hồ môi trường không lùi. Vật lý bay vẫn theo action boundary và gió đầu hành động.
Metadata thêm risk_geometry_version, planner_observation_policy, quy ước góc FROM;
summary ghi sai lệch initial snapshot prediction, không dùng như dự đoán AI.

Replay dùng snapshot+telemetry, dựng footprint/risk theo từng hàng, không khởi tạo
UAV hoặc chạy lại nhiệm vụ. Archive v3 cũ vẫn giữ lỗi tô risk trên vật cản khi replay
để tái hiện số đo lịch sử; không thay raw data. Đây là công cụ ground truth cho phân tích.

160 test pass. Validation 12/12 run, 2.032 hàng đối chiếu công thức gió/risk/coverage,
chi phí hành động và clocks. AppTest tua S03 trước/sau event không exception.
S02 bộc lộ mismatch giữa fitness snapshot và dự trữ envelope; S03 risk thực tăng
nhưng baseline không phản ứng. Không tuyên bố đã có dynamic optimizer/AI.


## Ablation S01 đã hoàn tất

Cohort `data/scenarios_output/research_evaluation_20261028T134206_906703Z_11285e9d/`.
Seed 1100..1129, cùng waypoint pool, GA 80x150, map 40x40, workers=4: **90/90 run**.
Không lỗi Python/đọc archive, source không đổi. 30 seed/policy và 30 cặp hợp lệ mỗi đối chứng.
Các số dưới là mean ± std mẫu (ddof=1):

- row_order: weighted coverage 34.5791 ± 6.5161%; coverage thường 34.7848 ± 2.8421%; D=5401.579 ± 16.746 m; E=63.889641 ± 0.074320 Wh; F=0.555271 ± 0.029323; latency=0.0466 ± 0.0065 s.
- row_random: weighted coverage 58.1169 ± 4.5183%; coverage thường 56.9190 ± 4.1176%; D=5565.747 ± 26.597 m; E=63.903541 ± 0.065466 Wh; F=0.450795 ± 0.020321; latency=0.0614 ± 0.0130 s.
- m3: weighted coverage 73.3640 ± 2.4223%; coverage thường 70.7405 ± 2.9436%; D=5527.246 ± 23.566 m; E=63.917329 ± 0.063963 Wh; F=0.381883 ± 0.010956; latency=81.5863 ± 14.4659 s.

- Weighted coverage M3-row_random: +15.2471 ± 5.1285 điểm phần trăm (30 cặp).
- M3-row_order: +38.7848 ± 7.2855 điểm phần trăm (30 cặp).
- Mọi run returned_early, về với dự trữ; 0/30 mỗi policy đạt coverage thường 90%.
  Chưa thể kết luận giảm đường để đạt cùng mốc coverage 90%.
- Fitness tốt nhất quần thể đầu trung bình 0.4101778, cuối 0.3818829;
  cải thiện ghép theo run 0.0282949 ± 0.0143484, cả 30/30 đều cải thiện.
  Đối chứng này cho thấy phần tiến hóa sau khởi tạo có cải thiện F; chưa tách riêng
  tác dụng selection/crossover/mutation hay cân bằng ngân sách tính toán với random.
- Quét hàng hiện đơn giản, không phải coverage baseline tối ưu. Cùng pool giúp loại
  khác biệt số/vị trí waypoint khỏi so sánh; không biến kết quả thành chứng minh tối ưu toàn cục.
- Latency M3 81.59 ± 14.47 s dưới tải batch; không so trực tiếp với số 57.94 s của
  source/cohort trước. CPU latency vẫn chưa tính vào thời gian/pin bay; chưa online realtime.

Kiểm toán 45.344 hàng: pin không âm, đồng hồ bằng nhau, cùng môi trường/pair_key/pool,
đường từng bước hợp lệ; M3 prediction error=0 ở S01. Pin cuối thấp nhất 16.001996 Wh.
Source SHA và nội dung code trong source_snapshot.zip khớp manifest.
Streamlit AppTest: 90 history rows, mỗi method 30 seed, 30 cặp M3-row_random, không exception.
HTTP health localhost:8501 trả 200.

Bằng chứng: report.json, statistics.csv, các paired CSV, archive_audit.json,
source_snapshot.zip. Hình so sánh: comparison.png; không sửa raw data cũ.


## V5 — ngân sách chung, giới hạn gió và luật

Thiết kế/tiên quyết/bằng chứng ở [dynamic_planning.md](dynamic_planning.md), AGENTS mục16.
WindBudget/budget_reason thuần dùng chung controller/evaluator. Rollout gió biến thiên
headwind-envelope là planning estimate, không point forecast; hậu kiểm formula v3 giữ nguyên.
Continuation giữ pos/pin/time/energy/coverage; GA đầu offline, A* sửa đoạn online.
Hover delay1s có tiêu hao, cập nhật event/clock, không scan; CPU ghi riêng. Current risk map
quan sát hoàn hảo là giả định, không đọc trước hazard. Return có risk-budget fallback.
Flight limits chỉ bật ở profile mới4m/s giả định dưới cruise5m/s; not_launched không fake fitness.

174 test pass. Đợt đầu phát hiện tie đường về giữ làm chẩn đoán; research cuối120run có
đối chứng âm toàn telemetry. Luật S03 giảm mean risk nhưng mất5.26pp coverage, F tăng0.01625;
không chỉnh weights để gọi là thắng. GA validation n=2, chưa M4/faults/SITL hay bay thật.
AppTest thật trên trace/risk pairs/replay/preflight pass; HTTP200 sau restart server.


## AI shadow v1 — 30/10/2026

Hợp đồng đầu vào/nhãn, observation-device latency/noise/dropout, grouped split,
đánh giá và giới hạn điều khiển tại [risk_learning.md](risk_learning.md).
AI shadow không sửa mission_controller, trigger hoặc archive telemetry.
Mô hình chưa đủ Critical recall để bật M4. Benchmark GA động giữ protocol v5.


### Kết quả cuối30/10

GA dynamic30seed/scenario xong120/120; risk giảm kèm coverage giảm, không thắng đa mục tiêu.
RF shadow trênGA mới bỏ sót17/17Critical nên chưa M4. Map seed1328 suy biến9ô do
prune thành phần không nối base; giữ trong primary, quality gate là việc kế tiếp.
Bằng chứng, artifact, device sensitivity và transfer ở docs/risk_learning.md.


## Bước4 — greedy development collection,31/10/2026

Giữ method greedy và physical policy hiện có. Pure archive audit trong experiments/metrics.py,
plot_battery và inspect --export-dir dựng2PNG/audit không importUAV/controller. CSVschema1
không đổi; summary reason phân biệt thiếu energy return, không coi quét đủ là completed
nếu chưa về trạm.4demo nhỏ và187testpass; chi tiết docs/greedy_collection.md.


## Bước5 — Selector và bộ chạy chung,31/10/2026

Cùng controller choM1/M2/M3/greedy; YAMLconfig và CLIoverride không tạo physics riêng.
M2=lawnmowerorder allfreecells, skipscanned +A*, M1shuffleinitialremaining,
M3GA waypoint strategy cấu hình, greedygiữBFSpriority. CSVschema1 vàmetrics giữ nguyên,
JSONthêm policy/waypoints. 8S01demo/201tests pass. M3finitepool có thể plan_exhausted
trước100% dù cònpin: phải returned_early. Xem docs/shared_runner.md.


### Rà soát bước5: identity và provenance batch

Planner identity gồm đầy đủ path_planning của mọi method; thay risk_weight không
bị aggregate chung variant. Effective experiments.methods/seeds/scenarios phản ánh
thực thi; configured_batch giữ các selector khai báo trước override. Scenario hiệu lực
lưu mapping và batch CLI đọc mapping/đường dẫn, hỗ trợ replay config không có file
scenario gốc. CSV/schema1 và dữ liệu cũ giữ nguyên.6regression fail trước/pass sau,
207testpass; bằng chứng và giới hạn legacy tại docs/shared_runner.md.


## Bước6 — Web archive cơ bản,31/10/2026

app.py chỉ4chức năng:history/filter,detail,2run delta/overlay,CSV. ResearchUI trước
được giữ tại research_app.py. Overlay kiểm tra grid/base/cellsize, dùng successmoves
và phân biệtreturn; missing/partial không gán0. Runerror vẫn liệt kê/lýdo. RAMcache
có refresh; không import UAV/controller/SAREnvironment, không ghi artifacts.220tests
pass, AppTest/thựcdata/CSV/hash/health200; chi tiết docs/dashboard_v1.md.


## Bước7 — One-factor before/after

Đổi đúngsearchpolicy greedy→m2, A* và physics chung; hai versionJSON cùngsourceZIP.
Namespace plannerseed riêng nhưng deterministicpolicies ghi RNGunused. World/state/config
control được kiểm tra trước pairedconclusion; failed/partial không bị thay thế.30cặp
S01 và bootstraptheomap cho thấy đường ngắn hơn kèm coverage kém/energy gần như nhau;
không promote M2.11focused/230fulltests pass; đầy đủ tại docs/before_after.md.


## Step8 — current-state internal-fault rule protocol v6,31/10/2026

InternalFaults now applies battery/motor/GPS schedules at atomic action boundaries.
The observed factor is shared by the actual UAV EnergyModel and WindBudget checks;
capacity/clock/position/scanned are preserved. Rule return is priced from current
position and Wh, including hover and return scans. S04 return can re-plan even if
fault first appears during the return phase. All physics methods share the fault
application and motor/GPS navigation refusal; baseline methods do not get the rule
battery-return policy. No planner reads the future fault schedule.

Motor failure/GPS below configured quality stops navigation with failed status;
no fictional emergency recovery/landing is modeled. Base is the sole landing site.
Risk remains soft. Two candidate return paths are budget-checked, not a global
energy-optimal reachability proof. Energy-only return can spend reserve and must
report returned_with_reserve=false, reserve_feasible=false and shortfall.

Schema-v1 telemetry remains byte-compatible. decision_trace.json is atomically
flushed per observed event/decision; summary keeps attempts and accepted replans.
Success is recorded only after plotting/scoring; Python failures/interruption keep
recording_outcome and partial state. Trace route is planned; telemetry is executed.
The legacy cpu_latency_s field is Python perf_counter wall time, distinct from
configured mission hover delay and from hardware/control-loop latency.

Final8run validation,1306rows and web proof are in
 data/scenarios_output/rule_faults_validation_20261031_v6_final/.
Complete assumptions/tests/results/commands: docs/rule_replanning.md.
No new AI model, M4, real UAV or 30-seed fault effectiveness claim.


## Connected-quality-v2 và paired faults — 01/11/2026

Opt-in generator uses the unchanged legacy candidate algorithm followed by a
preregistered reachable-area acceptance gate. Defaults/old configs still select
legacy-connected-v1. Candidate retries consume the same RNG stream; no environment
seed is replaced. Gate>=.5totalcells,32candidate/10000placement bounds; exhaustion
raises and remains an attempted error. Store version/gate/raw/retained counts and
candidate decisions in environment.map_generation, version in metadata; CSV unchanged.
This is a conditional map distribution, not an algorithmic improvement inferred
from comparing across generator versions. Paired arms use the same accepted world,
initial state and waypoint order; only row rules differ. No new planning/physics/ML.

265tests/pilot8/evaluation120,60validpairs,36,069rows audit and offline web proof.
S03 risk/coverage tradeoff and S04 conservative early return are retained rather
than tuning thresholds on seen seeds. All final quantities/CI and limitations in
 docs/fault_benchmark.md; raw cohorts remain immutable. AI/M4/hardware unchanged.


## Observed-route environmental AI v2 —02/11/2026

Optional RouteObservation records current known plans and delayed/noisy virtual
broadcast map/UAV packets; current/past only. Legacy oracle policy unchanged unless
risk_observation configured. Common packet/fallback goes to observed rule and ML,
while internal faults/reserve/navigation remain hard rules. Missing/stale rows skip
ML inference; warmup/hover consume Wh. Planning features are not future flown routes.
Strict v6/quality-v2 source registry, development-only legacy local replay, explicit
FEATURES_V2 allowlist, per-source hashes including observations. Environmental15s
sampled executed-policy target excludes internal-fault severity/counterfactual risk.
Four disjoint mission-seed splits with family-heldout test; calibrated DT/RF/XGB.
Selection persisted on validation before test, no automatic control promotion.
273tests/420newmissions/236198rows and independent full-label/causality/provenance audit.
XGB better predictiveF1/falsealarms than same-packet rule but more Critical row misses;
95%recallgate fails, M4 and mission-benefit claims remain false. Testpolicy positive
support highly uneven, new-model GA transfer unverified. Details/docs/risk_learning_v2.md.


## Giao diện trình bày kết quả cho người xem — 02/11/2026

Dashboard mới tách lớp hiển thị dashboard/presentation.py khỏi bộ đọc archive.
Bốn mục: tổng quan, khám phá chuyến bay, đối chiếu chiến lược, đánh giá AI.
Tên cột/chiến lược/bối cảnh/trạng thái chuyển sang tiếng Việt; ẩn đường dẫn,
run_id, seed, JSON, stack trace, bảng thô và công cụ sao chép cấu hình biểu đồ.
Dữ liệu thiếu vẫn là chưa có; trạng thái lỗi và từng phần vẫn được trình bày.

Bộ lọc giới hạn một cohort. Không lấy trung bình gộp khác protocol để chọn thắng.
Đối chiếu ưu tiên khóa study/pair/scenario/protocol; kiểm tra hình học trước overlay.
Đường và vùng quét dựng ngoại tuyến từ các hành động thành công, gồm cả đường về;
ảnh cũ có nhãn kỹ thuật không được dùng trong giao diện mới. Thanh thời gian chỉ
thay đổi khung bản đồ; đồ thị và chỉ số cuối giữ toàn bộ chuyến. D/T/E dùng đơn vị
thật; bao phủ đổi sang % đúng một lần; chênh lệch bao phủ là điểm phần trăm.

Trang AI chỉ đọc report/manifest observed-v2, không nạp model hoặc chạy dự đoán.
Hiển thị mô hình đã chọn trên validation, Critical misses, false alarms và gate;
không lựa chọn lại theo test và không biến dự báo tốt hơn thành lợi ích điều khiển.
AppTest dùng archive tạm, chặn import simulator trong subprocess và so hash artifact.
Thay đổi này không sửa thuật toán, dữ liệu nghiên cứu hay các mô hình đã lưu.


## Nhánh tìm nạn nhân có kiểm soát —05/11/2026

Opt-in search_study/protocolvictim-belief-search-s01-v1 chỉ nhậnS01gió0; phương pháp
m2 vàbelief_search dùng cùng vật lý/cảm biến/deadline900s. BeliefSearch nhậnmap,
priority/configcôngkhai và quan sát; không nhậnGTnạnnhân. Negativeevidence cập nhật
Bernoulliđộclập, mục tiêu điểmđến xếp theo gain/Whđườngnối hìnhhọc được định giá.
Cho phépquétlại có phí và giữ kiểmtra điểmđến+đườngvề+dựtrữ. Không đổi GA/fitnessv3.

Sensor opt-in keyed(seed,targetID,position,visit) tách khỏiluồngRNGmôi trường;
scan_events.jsonl ghi footprint/pháthiệnmới/chi phídựđoán-thựcthi/reserve/risk.
Summarygiữhashsidecar vàmetricpháthiện/censor. Evaluatorđược dùngGTsauquan sát.
Legacy RNG/CSVschema1 vàmọidatasetcũ giữ nguyên; kết quả4pilot+60evaluation cóZIP.

Năng lượng chưa được tối ưu dưới gió/turn-state. Mô hình cảm biến giảđịnhP_D=.85,
khôngFP/chekhuất/ảnhthật; priorBernoullikhôngđiềukiệnhóa count/minseparation.
CPUclock tách actionclock; deadline900s khôngphảicamkếtSARthật. Metadata ghi các
hợp đồng này. Thiếtkế, test, sốliệu/giớihạn:docs/victim_search.md.


## Căn cứ đề bài21–26, cậpnhật07/11/2026

Đềcho phép mặtphẳng2D;P1cómục tiêu,P2cóthểcó,P3khôngcó. CấuhìnhP3=.2và
searchallfreehiệnlàgaphợpđồng,khôngphảitiêuchíđãđápứng. Cầnprotocolmới/tạo
cohortmới;khôngsửanhãn/nạnnhâncũ. P3 vẫn được phép bay qua nếu an toàn, không biến thành vật cản.
RiskAIphảibáocáophạmvitarget:futureenvironmentalexposurehiệncókhácfulloperational
riskđềyêucầu;operatorrecommendationskhácautonomousM4. Ảnhthật/3Dđịahìnhlàmởrộng.
Đốichiếuvàthứtựlàm:docs/requirements_alignment.md. Chưatriểnkhaithayđổitrongmục này.


## Thiết kế đúng yêu cầu 21–26 (07/11/2026)

Hợp đồng và lệnh chạy: [assignment_implementation.md](assignment_implementation.md).
Profile assignment-p1p2-v1 giữ nguyên các profile lịch sử. Target mask P1/P2
được dùng chung cho coverage, baseline và GA; P3 chỉ là nhãn ưu tiên, không là vật cản.
Bộ sinh bảo đảm mục tiêu ẩn theo thành phần P1 và báo lỗi nếu đặt không đủ.
Operational-current-state-v1 là nhãn vận hành hiện tại riêng; không thay nhãn
AI v2 dự báo môi trường. Panel hỗ trợ người điều khiển, không điều khiển M4.
Áp suất/độ cao là mô phỏng tham chiếu; các ngưỡng không được chứng nhận cho UAV thật.


## Tên bộ thực nghiệm trên giao diện

Tên hiển thị dùng mã nghiên cứu ổn định và mục tiêu/giai đoạn, khai báo trong
configs/experiment_labels.yaml. Ví dụ SAR-P12-EVAL cho đối chứng tìm kiếm P1/P2,
GA-ABLATION cho phân tích đóng góp GA trên cùng tập waypoint, FAULT-VALID cho
kiểm chứng hồi quy ứng phó sự cố. EVAL: đánh giá; PILOT: tiền khảo sát; VALID:
kiểm chứng; DEV: phát triển; INT: tích hợp. Không hiển thị ngày tháng trong tên bộ.
Các đợt khác nhau có hậu tố phân biệt; không dùng thứ tự sắp xếp để đổi mã nghiên cứu.
Ngày giờ, mã run và tên thư mục lưu trữ vẫn giữ trong dữ liệu gốc để truy xuất nguồn.
Tên mục tiêu nghiên cứu không có nghĩa kết quả đã đạt hoặc mô hình đã an toàn.


## Lớp báo cáo và bằng chứng bảo vệ

Báo cáo hiện hành đọc frozen SAR-P12-EVAL và operational-current-state-v1 qua
scripts/build_research_report.py. Script kiểm tra cặp thế giới, mean từ summary,
Critical misses từ predictions, mission split và hash input trước/sau. Xuất
báo cáo, hai CSV, sáu PNG và evidence_manifest trong docs/report, không sửa
artifact nghiên cứu. Lời dẫn12phút và runbookdemo ở docs/slides; dùng cặp seed
đầu6100 để giải thích, không dùng làm bằng chứng thay30cặp. Tách rõ mức AI,
ngưỡng và cảnh báo tổng hợp; giữ kết quả âm tính, không đổi model theo test.
Không sửa module di chuyển/planner/controller hoặc mở search holdout.

## English Word research report

The current English DOCX follows the retained university template and reads frozen
search and operational AI evidence. English plots are exported separately from
DOCX authoring. Native editable equations, numbered captions and refreshed fields
provide navigable report content. Original template parts and datasets remain
unchanged. See docs/report/README.md and word_report_validation.json for delivery
and verification; QA renders are internal under results/report_word_qa.
## Quy tắc dừng tìm kiếm trong corpus SAR

Vòng điều khiển dựa vào độ phủ P1/P2 quan sát được, đường quét đã lập, ngân
sách quay về và sự cố. Tọa độ nạn nhân thật giúp bộ mô phỏng tạo phát hiện.
Tổng số thật chỉ dùng trong báo cáo sau chuyến bay. Tách trạng thái phủ đủ và
về trạm khỏi mốc phát hiện đủ để so sánh quỹ đạo ở cả hai tiêu chí.

