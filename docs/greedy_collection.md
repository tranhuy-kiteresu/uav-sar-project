# Bước 4 — Thu dữ liệu greedy và đối chứng offline, 31/10/2026

## Phạm vi và kết quả

Đã hoàn thành theo tiêu chí người dùng: từ artifact dựng lại được đường bay và đồ
thị pin, không cần đối tượng UAV đang chạy. Method luôn là `greedy`, không gắn nhãn
M2. Tái sử dụng bộ ghi schema v1/controller hiện có; không thay chính sách chọn goal,
fitness, vật lý hay map generator. Không sửa các cohort nghiên cứu trước.

Cohort kiểm tra nhỏ:
`data/scenarios_output/greedy_development_20261031T021411_092353Z_4854cde3/`.
Có manifest, source_snapshot.zip, progress.json, report.json, verification.json.
Đúng4run: S01 seed42, S01 seed43, lặp lại seed42 và seed42 với time budget20s.
Map dùng profile smoke10x10, tham số thực lưu trong metadata; chưa là benchmark.

- S01/42: completed, coverage100%, distance925.685m, energy10.458490Wh,
  battery69.541510Wh. Return riêng130.710678m,1.486478Wh,37.142136s.
- S01/43: completed, coverage100%, distance842.253967m, energy9.402116Wh,
  battery70.597884Wh. Return riêng14.142136m,0.153962Wh,3.828427s.
- S01/42 repeat: run_id/thư mục khác, toàn bộ telemetry giống khi bỏ run_id.
- S01/42 early: returned_early, reason return_time_budget_triggered,
  coverage13.333%, totaldistance48.284271m, energy.546813Wh;
  return riêng20m,.238889Wh,6s. Tổng thời gian13.656854s <=20s.

Cả4 audit consistent=true, source_artifacts_unchanged=true; predictionAI vẫn trống.
Mỗi run có5artifact chính, ảnh xuất lại ở offline/<run_id>/trajectory.png và battery.png;
audit.json cạnh ảnh tách distance/energy/time theo phase, gồm return.
Đã xem ảnh trajectory/battery của seed42 để kiểm tra hiển thị.

## File tạo/sửa

- experiments/metrics.py: `audit_saved_run(saved)` chỉ dùng dữ liệu đã lưu và thư viện
  chuẩn; đối chiếu số cuối với summary, đồng hồ/pin, vị trí/status và increment từng phase.
- visualization/replay.py: thêm `plot_battery(saved)`, dùng t/battery trong telemetry;
  reuse plot_replay dựng đường bay/coverage từ snapshot và telemetry.
- scripts/inspect_run.py: thêm `--export-dir` xuất ảnh +audit; từ chối thư mục đã tồn
  tại, hash4artifact trước/sau. Mặc định inspect vẫn đọc JSON như trước.
- integration/mission_controller.py: phân biệt thiếu năng lượng ở bước bị từ chối,
  `search_insufficient_energy` hoặc `return_insufficient_energy`; CSV action_rejected
  vẫn giữ. Run không về được base vẫn failed dù đã quét đủ.
- configs/experiments_greedy_early.yaml: time budget20s dành kiểm tra về sớm.
- tests/test_greedy_recording.py:5test mới, đối chiếu return/summary/plot, chạy exporter
  trong subprocess chặn import UAV/controller, chống ghi đè output, no-path, pin0 và lỗiPython.

Thiếu đường tới goal có thể returned_early/target_unreachable nếu UAV vẫn về base;
không tự gán failed nếu đã về an toàn. Không có đường về là failed/return_path_missing.
Pin không đủ cho bước kế tiếp không đồng nghĩa pin âm hoặc nhất thiết bằng0;
trong đường đi bình thường reserve guard ưu tiên về sớm. Pin0 chỉ được tiêm trong test.
Python exception sau khi mở RunStore giữ error/partial/last_telemetry và raise lại.
Không hứa ảnh hoàn chỉnh cho run lỗi; không coi partial/running là completed.

## Chạy demo và đọc lại

Từ project root, tạo run mới (không đụng các run cũ):

```powershell
python -B scripts/run_demo.py --method greedy --seed 42 --config configs/experiments_smoke.yaml --scenario configs/scenarios/s01_static_clear.yaml
python -B scripts/run_demo.py --method greedy --seed 43 --config configs/experiments_smoke.yaml --scenario configs/scenarios/s01_static_clear.yaml
python -B scripts/run_demo.py --method greedy --seed 42 --config configs/experiments_smoke.yaml --config configs/experiments_greedy_early.yaml
```

Đọc lại run đã có mà không chạy mô phỏng:

```powershell
$run = "data/scenarios_output/greedy_development_20261031T021411_092353Z_4854cde3/runs/s01_seed42/20261031T021413_496681Z_2993a08277bb4e858fcb43fd4e8e6263"
python -B scripts/inspect_run.py "$run"
python -B scripts/inspect_run.py "$run" --export-dir "results/figures/greedy_offline_seed42"
```

Export directory phải chưa tồn tại; dùng tên mới nếu chạy lại. Các ảnh dựng lại là
telemetry offline, không copy trajectory.png gốc. Hàm không gọi UAV.move_to/follow_path,
không sinh map mới hoặc phát hiện lại nạn nhân. Đường tìm kiếm xanh, đường về xanh lá;
đồ thị pin lấy đủ cả chặng tìm kiếm và về, có vạch reserve cấu hình.

## Kiểm chứng

```powershell
python -B -m pytest tests/test_greedy_recording.py tests/test_run_demo.py tests/test_run_store.py tests/test_replay.py -q -p no:cacheprovider
python -B -m pytest tests -q -p no:cacheprovider
```

20 test tập trung pass. Test thiếu pin về đã fail với reason chung trước fix và pass
sau sửa. Toàn bộ187test pass (53.16s). Chặn import simulator trong exporter vẫn xuất
được2PNG/audit, source hashes không đổi, summary sửa sai1m bị audit phát hiện.
Các lỗi path/energy/Python dùng test injection, chưa phải triển khai S04-S06.
Bước4 không kết luận greedy tối ưu, AI tốt hơn hay kiểm chứng UAV thật.
