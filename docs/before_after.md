# Bước7 — Greedy trước và M2 sau: đăng ký trước thực nghiệm

Đăng ký31/10/2026, trước pilot/evaluation. Câu hỏi: thay duy nhất chính sách chọn
điểm greedy bằng quét hàngzigzag+A* có tăng weightedcoverage trong ngân sách
pin/thời gian hiện có không? Không giả định M2 thắng.

- Before=greedy; after=m2; source code chung, lưu2version JSON trước chạy.
- S01,40x40,8victim,80Wh,reserve20%=16Wh; cùng vật lý/defaultconfig/fitnessv3.
- Evaluation1500..1529 (30cặp/60run),4workers; pilot9500/9501 tách biệt,4run tuần tự.
- Algorithm seed=environment seed+100000, nhưng2policy xác định không dùng RNG:
  planner=null, planner_requested ghi namespace riêng, planner_rng_used=false.
- Primary weightedcoverage; báo ordinarycoverage,totaldistance/time/energy gồmreturn,
  status/completion/return và safe_return(atbase+pin>=reserve), tất cả case đăng ký.
- Paired delta=after-before, mean±sampleSD, bootstrappercentile95% theo30map pairs,
  2000resamples/seed20261031. Không bootstrap hàng telemetry có tương quan.
- Hash world snapshots/initialstate và so config bỏ đúng experiments.method để
  kiểm tra chỉ1factor. Event schedule/victims/priority giống nhau, không lọt victimtruth
  vào policy. Không đổi generator/fitness/GA hoặc tune theo kết quả.
- Nếu freefraction<.5, chỉ đánh dấu diagnostic và giữ trong primary; không thay seed.
- Distance tại90% chỉ báo khi cảhai đạt, kèm mẫu số; không gọi đường ngắn do phủ ít là thắng.
- Chưa suy ra hiệu quả trong gió/hazard/faults hoặc UAV thật; thời gian tính toán
  được đo dưới4workers, không tính như delay bay và không dùng để chứng nhận realtime.

Cấu hình: configs/experiments_before_after.yaml. Chạy:

```powershell
python -B scripts/run_research.py --config configs/experiments_before_after.yaml --mode pilot
python -B scripts/run_research.py --config configs/experiments_before_after.yaml --mode evaluation
```

Kết quả sẽ được bổ sung sau khi cohort hoàn tất và audit; không sửa giả thuyết sau khi xem số.


## Kết quả cuối — thiết kế hợp lệ, không chọn M2 chỉ vì đường ngắn

Pilot4/4: data/scenarios_output/research_pilot_20261031T040458_658103Z_36319526/.
Evaluation60/60: data/scenarios_output/research_evaluation_20261031T040657_906588Z_f27871e1/.
Không tune giữa pilot/evaluation. 0Pythonerror/0readerror, source_unchanged=true.
Có30world hash khác nhau; mỗi cặp cùng grid/priority/victim/weather/event và initialstate.
Mapfreecells1388..1408 trên1600ô; không seed nào bị cờ<.5, không bỏ hoặc thay seed.

Before_version vàafter_version JSON cùngsource SHA/ZIP. Chỉ config.experiments.method
khácgreedy/m2; không lấy greedy10x10 của bước4 để so với M240x40. Cảhai chạy mới
cùng40x40. Cảhai đều dùng A* nối điểm: factor thực sự đổi là chính sách chọn goal,
không phải thêm A* vào một phương pháp chưa có A*.

Mean±sampleSD (n30 mỗi policy), gồm đầy đủ chặng về:

- Totaldistance: greedy5791.26±14.14m; M25410.71±20.64m.
  Paired delta M2-greedy=-380.56±25.27m, giảm khoảng6.57% theo tỷ số mean.
  Bootstrap95% cho mean delta[-389.74,-371.66]m.
- Ordinarycoverage:54.86±1.72% ->34.22±2.62%; paired delta-20.64±2.91 điểmphầntrăm,
  CI[-21.62,-19.58] điểmphầntrăm.
- Weightedcoverage(primary):59.27±4.07% ->34.98±7.18%; delta-24.29±7.46 điểmphầntrăm,
  CI[-26.98,-21.68] điểmphầntrăm. Không nhầm với phần trăm tương đối.
- Energy:63.89785±.07919Wh ->63.90794±.06311Wh; delta+.01009±.11853Wh,
  CI[-.03142,.05149]Wh. Không có bằng chứng tiết kiệm năng lượng đáng kể ở đây.
- Missiontime:1591.29±2.00s ->1603.27±1.95s; delta+11.99±3.35s,
  CI[10.81,13.14]s. Đường ngắn hơn không đồng nghĩa thời gian giảm do mỗi move kèm quét.
- Vềbase cònreserve:30/30 mỗi policy, quan sát100% trong mô hình; minpin16.00904Wh
  >=16Wh. Không suy ra xác suất an toàn100% cho UAV thật.
- Cả60run đều returned_early/return_reserve_triggered, completed0/30 mỗi policy;
  không bên nào đạt ordinarycoverage90%. Distance_at_target và delta tại90% null,
  n_pairs0, không gán0m hoặc so như đã hoàn thành toàn nhiệm vụ.
- Fitness(mean nhỏ hơn tốt hơn):.44746 ->.55359; paired delta+.10613,
  CI[.09430,.11822]. Weights vẫn là lựa chọn thiết kế, không điều chỉnh cho M2 thắng.

Planning wall latency dưới4worker:greedy5.848±.335s, M2.060±.025s. Đây là lợi ích
chi phí tính toán mô tả trong đợt này, không phải giảm tổng thời gian bay hay số đo
CPU cô lập. Không quy đổi nó thành hoverenergy vì initialplanning hiệnoffline.

## Vì sao ngắn hơn nhưng không tốt hơn cho nhiệm vụ này

Chẩn đoán **hậu nghiệm**, không là endpoint đã đăng ký hoặc thí nghiệm độc lập:

- Searchmove_scan không thêm ô mới:greedy trung bình6.73%, M237.71%.
- Tổng move_scan cảreturn:433.03 ->521.13 bước, tăng88.10lần quét trung bình.
- Năng lượng bay48.26054 ->45.08923Wh (giảm3.17130Wh), nhưng năng lượng quét
  15.63731 ->18.81870Wh (tăng3.18139Wh), gần triệt tiêu phần tiết kiệm bay.
- CoverageP1 trung bình81.70% ->38.61%; greedy dùng priority trong chọn goal,
  M2 quét thứ tự hàng. Ordinarycoverage cũng giảm nên không chỉ là do trọng số P1.

M2 hiện có nhiều quét chồng lặp trên đường thực thi. Kết quả này không tự tách
được tác động của bỏ hàng đãcovered, chọn hướng hàng hay ưu tiên vùng; muốn sửa
phải đăng ký một thay đổi riêng trên cohort development/evaluation mới, không tune
trên1500..1529 rồi gọi lại là test độc lập.

**Kết luận:** trong S01/40x40/80Wh/reserve20%/scanradius1 hiện có, chuyển từ greedy
sang M2 giảm distance và thời gian tính toán, nhưng coverage giảm mạnh, energy gần
không đổi và không tăng return/completion. Không chọn M2 làm policy SAR tốt hơn.
Giữ greedy làm mốc; đây không là chứng minh greedy tối ưu toàn cục hoặc thắng trong
môi trường động, mô hình sensor khác hoặc ngân sách khác.

## Tái lập và bằng chứng

File tạo/sửa:
- configs/experiments_before_after.yaml: toàn bộ thiết kế,seed,bootstrap và cờdiagnostic.
- experiments/controlled.py: validate1factor/world/state/source, pairedbootstrap,
  giữerrors/attempts và safe_return. Đầu vào là dữ liệu đã lưu, không tạo UAV.
- run_scenarios.run_case: thêm optionalplanner_seed, default cũ vẫn theo seedmôi trường.
- mission_controller: metadata seeds.planner_requested, planner_rng_used; seeds.planner
  vẫnnull với greedy/M2 xác định, không giả vờ có RNG. M1/M3 vẫn nhận plannerseed thực.
- scripts/run_research.py: pilot_methods,planner_seed_offset, hai version JSON và
  controlled_report/pairs, paired rawdistance/time. Config cũ giữ defaults trước đây.
- tests/test_controlled_experiment.py:10test mới, gồm extra-factor/world mismatch,
  failure không thayseed, seed namespace/process Windows và snapshotbefore/after.

```powershell
python -B -m pytest tests/test_controlled_experiment.py tests/test_research_runner.py -q -p no:cacheprovider
python -B -m pytest tests -q -p no:cacheprovider
```

11focusedtests pass; toàn bộ230test pass (104.28s). Audit độc lập28.805hàng:
nhân P*t theo wind0, neighbor/cornercut, circlefootprint/weightedcoverage, pin/time,
summary và fitness công thức; sai số lớn nhấtenergy6.4e-13Wh, coverage0.
Before/after config chỉ khácmethod; source ZIP/hash khớp. Script audit và dựng hình
được lưu ngay trong cohort, có thể chạy lại sau khi đóng mô phỏng:

```powershell
python -B data/scenarios_output/research_evaluation_20261031T040657_906588Z_f27871e1/run_archive_audit.py
python -B data/scenarios_output/research_evaluation_20261031T040657_906588Z_f27871e1/plot_before_after.py
```

Các file chính: manifest.json, source_snapshot.zip, before_version.json,
after_version.json, progress.json, statistics.csv, report.json, controlled_report.json,
controlled_pairs.csv, pairedCSV từngmetric, archive_audit.json và verification.json.
Ảnh before_after_tradeoff.png và seed1500_overlay.png đã xem trực quan.
posthoc_scan_diagnostics.* được ghi rõ phân tích mô tả hậu nghiệm, không đổi primary.

## Xem trên web

Mở web bước6, nhập thư mục cohort/runs nêu trên rồi Đọc lại dữ liệu. AppTest đã
xác nhận thấy60run, lọc seed1500 thấy đúng2run, RunA=greedy/RunB=m2,0exception.
Cặp1500 được chọn để minh họa trước khi xem kết quả, không chọn trường hợp thắng.
A=20261031T040701_129326Z_c3a343b89f514370a9654b309e0568c4;
B=20261031T040701_144863Z_c3c2254e7fc3489e969d1dbbbcd36e60.
Web chỉ đọc, không chạy lại thí nghiệm hoặc sửa artifact nguồn.

Không sửa dữ liệu các cohort cũ; không thêm AI/M4/UAV thật hoặc khẳng định kết quả
S01 áp dụng cho hazard/gió động. Backup ngoài thiết bị vẫn cần đích lưu.
