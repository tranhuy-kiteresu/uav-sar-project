# Bước6 — Web thống kê cơ bản,31/10/2026

## Hoàn thành

Web cơ bản tại dashboard/app.py có đúng bốn chức năng: liệt kê/lọc, chi tiết,
so hai run cụ thể với overlay, và tải CSV. Có3tab vì nút CSV nằm ngay trong mỗi
màn hình. Chỉ đọc metadata/environment/telemetry/summary/trajectory đã lưu.
Có thể đóng mô phỏng trước khi mở web; app không import UAV/controller/SAREnvironment,
không có nút chạy batch, tài khoản, cloud hoặc database server.

Giao diện nghiên cứu/AI trước đây được giữ nguyên byte ở dashboard/research_app.py
(đã đối chiếu source snapshot cũ), không bị xóa dữ liệu hoặc thay mô hình. Bản cơ
bản không tự load model, chạy train hoặc đọc bảng shadow riêng.

## Mở web

Tại project root:

```powershell
python -B -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501
```

Mở http://127.0.0.1:8501/. Thư mục mặc định data/scenarios_output, quét cả các thư
mục con. Có thể chọn riêng một cohort bằng ô Thư mục dữ liệu để tải nhanh hơn.
Catalog được cache trong RAM; bấm Đọc lại dữ liệu sau khi có file mới/sửa file trên đĩa.
Không ghi index/database vào dataset. Đây là local127.0.0.1, không deploy cloud.

Nếu muốn dùng lại giao diện nghiên cứu cũ, chạy entrypoint riêng khi cần:

```powershell
python -B -m streamlit run dashboard/research_app.py --server.address 127.0.0.1 --server.port 8502
```

## 1. Lịch sử và bộ lọc

Mặc định gồm mọi nhóm điều kiện, mọi method/status; không ẩn run lỗi chỉ vì khác
study_group. Lọc scenario, method, status, seed và tìm run_id/lý do. Seed không có
thông tin được ghi Không rõ và tuân theo bộ lọc, không giả seed0. Không chọn seed
nào sẽ không hiển thị run đó. Các bản sao cùng run_id được báo và chỉ hiển thị một bản.

Bảng có method/seed/status/reason/is_finalized và distance/energy/battery/coverage.
Các run error/failed/interrupted/running vẫn thấy; unknown/missing không gán0.
Archive JSON/CSV hỏng hoặc sai schema được thông báo riêng trong Lỗi đọc archive,
không biến thành mission thành công và không ngăn xem archive còn đọc được.
Tải lịch sử CSV có đúng các hàng/cột bảng đang lọc, mã hóaUTF-8 BOM.

## 2. Chi tiết một run

Chọn lần chạy hiển thị status/reason, đường bay, pin theo thời gian và ordinary/
weighted coverage. Đơn vị: thời giangiây, pinWh, coverage ratio0..1. Có cả chặng về.
Ảnh gốc được dùng nếu có; thiếu ảnh thì dựng từ environment/telemetry. Nếu dữ liệu
cũ thiếu geometry/config, báo rõ không dựng được ảnh nhưng vẫn cho xem bảng/CSV.
Run chưa có telemetry báo chưa ghi được; không vẽ đường bay bịa hoặc pin0.

Run lỗi/chưa chốt có cảnh báo dữ liệu từng phần, giữ lý do đã lưu. TelemetryCSV
được tải nguyên byte từ run đang chọn. Metadata/summary gốc có trong expander.
Web không thay status, phát hiện lại nạn nhân hay thực thi thêm hành động.

## 3. Hai run cụ thể A/B

Chọn2run_id khác nhau trong bộ lọc, kể cả cùng method hoặc run lỗi. Bảng có
A/B và delta=B-A cho distance, time, energy, battery, ordinary/weighted coverage,
victims_found. Nếu một bên thiếu giá trị thì ô/delta để trống; partial dùng số cuối
đã ghi, không coi là kết quả nhiệm vụ hoàn tất. Không có phần trăm cải thiện bịa khi
mẫu số0. Nếu thiếu/khác pair_key hoặc study_group, chỉ so mô tả và hiển thị cảnh báo.

Chỉ overlay khi grid/base_station/cell_size_m giống nhau và hợp lệ. Khác bản đồ,
trạm hoặc kích thước ô sẽ được báo, không chồng hai hệ tọa độ khác nhau. So sánh số
vẫn cho xem với cảnh báo điều kiện. Overlay là các move_scan thành công thật, không
là planned path. A xanh, B cam; search nét liền, return nét đứt; chú giải ngoài map
để không che base. Bản đồ nền chỉ thể hiện geometry, không giả risk hai run cùng thời điểm.

CSV chênh lệch chính là bảng đang xem; CSV telemetry hai run chứa đúng A/B và cột
selection để phân biệt, giữ run_id/step nguồn. Không gộp toàn bộ cohort vào export này.
Quãng đường ngắn hơn khi coverage thấp hơn chưa đủ chứng minh tốt hơn.

## File thay đổi

- dashboard/app.py: bản cơ bản, cache RAM, các bộ lọc, detail, selectors A/B và4CSV downloads.
- dashboard/research_app.py: bản giao diện nghiên cứu cũ giữ nguyên.
- experiments/compare.py: compare_two_runs xử lý số cuối/partial/missing và delta B-A.
- visualization/replay.py: overlay_incompatibility và plot_run_overlay; LineCollection
  dùng từng đoạn ghi thành công, phân biệt search/return. Không cần UAV sống.
- tests/test_dashboard.py:9UItest, gồm bộ lọc, error, CSV, refresh và import blocker.
- tests/test_run_comparison.py:6test delta/segment/return/geometry và legacy thiếu trường.

Không thay schema1, RunStore hoặc bất kỳ artifact nguồn nào để làm web.

## Bằng chứng kiểm chứng

```powershell
python -B -m pytest tests/test_dashboard.py tests/test_run_comparison.py tests/test_compare.py -q -p no:cacheprovider
python -B -m pytest tests -q -p no:cacheprovider
```

19test tập trung pass; toàn bộ220test pass (101.20s). Sau chỉnh vị trí legend,
6test overlay/delta chạy lại pass. Test mở UI trong tiến trình mới, chặn import
UAV/controller/SAREnvironment và vẫn xem được cả thành công/lỗi; hash toàn bộ
artifact đầu vào trước/sau bằng nhau. Tests kiểm tra dữ liệu thật đưa vào hai
biểu đồ pin/coverage, không phụ thuộc tên phần tử nội bộ của Streamlit.

Kiểm chứng trên8run S01 thật của bước5, lọc seed42 +M2/M3, chọn A=M2/B=M3:
0AppTestexception, đúng2run trong lịch sửCSV, đúng run đang chọn trong telemetryCSV,
đúng2run A/B trong paired telemetryCSV, bảngdelta đúng7chỉ số. Source hashes không đổi.
Ảnh overlay_m2_m3_seed42.png đã xem trực quan. HTTP health200 sau khởi động web.

Bằng chứng/4CSV/ảnh tại:
results/dashboard_v1_verification_20261031T034931_197730Z/.
verification.json ghi code hashes, phép kiểm chứng và test counts.

Kho614archive thật hiện không có error/failed/interrupted. Vì vậy run lỗi hiển thị
được kiểm chứng bằng fixture lưu rõ profileui_fixture và reason UI-only/not a
physical mission trong tests và thư mục ui_fixtures của bằng chứng. Fixture này nằm
ngoài data/scenarios_output, không trộn vào dữ liệu nghiên cứu. Có thể nhập đường dẫn
ui_fixtures đó trên web để xem giao diện trạng thái lỗi; không phải lỗi UAV thật.

Giới hạn: overlay2D theo ô lưới và biên hành động; không mô phỏng bay liên tục hoặc
khẳng định an toàn thực. Cache chỉ cập nhật khi bấm Đọc lại; chưa có auto-running.
Cảnh báo use_container_width từ thư viện cài hiện tại còn xuất hiện trong terminal,
không làm các chức năng thất bại; giữ tương thích với requirements hiện có.
