# Đăng ký nghiên cứu M3: fitness và chọn waypoint

Đăng ký ngày 28/10/2026, trước khi chạy evaluation.

## Câu hỏi

Với cùng pin và mô hình UAV, GA sắp waypoint đầu-cuối đoạn quét có cải thiện
weighted coverage và chi phí nhiệm vụ so với Random/M2 hay không?
Không giả định trước M3 tốt hơn.

## Thiết kế đã chốt

- S01, map 40x40 và các tham số vật lý mặc định.
- Trọng số D/T/E/R/C = 0.20/0.10/0.10/0.15/0.45; là ưu tiên thiết kế SAR.
- D/(D+5000m), T/(T+1200s), E/(capacity*(1-reserve)), mean spatial risk,
  coverage có trọng số P1/P2/P3. Không thưởng P1 hai lần.
- Chấm phần tour thực thi được với đường về và quy tắc ngân sách chung.
- Row endpoints: đầu/cuối mỗi đoạn ô trống trên từng hàng, bỏ base/trùng.
  GA hoán vị toàn pool, khởi tạo gồm một tour quét hàng và các permutation ngẫu nhiên.
- GA 80 cá thể, tối đa 150 thế hệ, dừng sau 30 thế hệ không cải thiện.
- Pilot 9000/9001 chỉ kiểm tra mô hình và thời gian; evaluation 1000..1029,
  M1/M2/M3 = 90 run, mỗi method một planner seed theo environment seed.
- Chỉ số chính: weighted coverage; báo toàn bộ ordinary coverage, tỷ lệ về,
  distance/time/energy/fitness/latency và mẫu số đạt coverage thường 90%.
- Paired mean/std cho M3-M1 và M3-M2; giữ thất bại, không bỏ/tái chọn seed.
- Chưa tách riêng variance của planner bằng nhiều lần lặp trên mỗi map;
  chưa kiểm chứng gió động, Risk AI, SITL hoặc dữ liệu thực.

## Ý tưởng waypoint được xem xét

1. Random phân tầng theo vùng: dễ giải thích, cần xử lý độ phủ không đồng đều.
2. Greedy theo marginal coverage / chi phí: ưu tiên lợi ích quét mới, thêm heuristic.
3. Row endpoints: cấu trúc quét rõ ràng, thích hợp OX/PMX trên cùng tập waypoint.
   Đây là phương án triển khai đầu tiên, không tuyên bố tối ưu toàn cục.

## Nguồn nền tảng

- Cabreira et al., Survey on Coverage Path Planning with UAVs (2019):
  https://www.mdpi.com/2504-446x/3/1/4
- Choset & Pignon, Boustrophedon Decomposition (1997):
  https://publications.ri.cmu.edu/coverage-path-planning-the-boustrophedon-decomposition
  Row endpoints ở đây không phải triển khai phân rã Boustrophedon đầy đủ.
- Marler & Arora, Survey of multi-objective optimization methods (2004):
  https://paulino.princeton.edu/courses/cee307/2016/resources/papers/2004%20-%20Marler%2C%20Arora%20-%20Survey%20of%20multi-objective%20optimization%20methods%20for%20engineering.pdf

## Bằng chứng

Manifest cấu hình/source và seed được ghi trước evaluation bởi run_research.py.
Sau đó lưu từng run, CSV thống kê và bảng ghép cặp, không sửa artifact cũ.


## Nguồn lực đăng ký trước evaluation

Pilot 9000/9001 không lỗi; M3 mất 56.04/44.08 s lập kế hoạch.
Evaluation dùng 4 tiến trình (máy có 16 CPU logic), giữ nguyên mọi tham số GA/map.
Mỗi case độc lập, thư mục riêng; cấu hình ghi workers_effective.
Không dùng latency dưới tải đồng thời để tuyên bố tốc độ CPU cô lập.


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


## Đợt tiếp theo: ablation v4 và validation động

Đợt v3 phía trên giữ nguyên. Thiết kế đã đăng ký tại AGENTS.md mục 15.
Đợt v4 dùng seed mới và source khác, không gộp với v3. Xem
[dynamic_validation.md](dynamic_validation.md) cho kết quả động, replay và điều kiện trước M4.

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
