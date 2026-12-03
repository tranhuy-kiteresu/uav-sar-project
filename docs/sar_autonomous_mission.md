# Nhiệm vụ tự động UAV SAR

## Phạm vi áp dụng

Bật tự động hóa trong mô phỏng một UAV để thử điều kiện cất cánh, tìm kiếm, quay về và sự cố. Điều kiện preflight và ngân sách được kiểm tra bởi bộ thực thi. XGBoost hiện có đánh giá trạng thái quan sát. Bộ khuyến nghị kết hợp mức rủi ro đó với thời gian, pin dự trữ, tầm nhìn và tiến độ. Kết quả dùng để nghiên cứu. Việc mở rộng sang UAV thật cần cảm biến và ngưỡng đã hiệu chuẩn, xác minh cơ chế dự phòng và thử nghiệm độc lập.

## Dữ liệu vào

| Tệp | Nội dung |
| --- | --- |
| configs/sar_mission.yaml | Mã nhiệm vụ, hình chữ nhật tìm kiếm theo x/y, ô cất cánh tùy chọn, độ cao, tốc độ, thời hạn, dự trữ, giới hạn gió/GPS/liên lạc, chế độ tìm kiếm và lịch sự cố |
| data/maps/sar_battery_sample.yaml | Mã pin, dung lượng thiết kế, tỷ lệ pin còn lại, nhiệt độ, số chu kỳ, tuổi thọ theo chu kỳ thiết kế và sức khỏe pin |
| configs/sar_failure_catalog.yaml | Mã, nguyên nhân, mức ảnh hưởng, hành động và khả năng tiếp tục |
| Bản đồ SAR | Raster địa hình, vật cản, phân vùng, môi trường; tọa độ nạn nhân chỉ dùng chấm vùng quét |

Bốn số trong search_area_xyxy là x nhỏ nhất, y nhỏ nhất, x lớn nhất và y lớn nhất, tính theo ô và bao cả biên. launch_xy nhận cặp tọa độ ô hoặc null để dùng trạm trên bản đồ. Có thể điền waypoints_xy bằng danh sách tọa độ ô theo thứ tự muốn ghé. Khi để trống, chương trình tự chọn mục tiêu quét. Đường bay cụ thể được xuất trong các mốc của báo cáo. Pin dùng để lập ngân sách bằng dung lượng thiết kế nhân sức khỏe pin và tỷ lệ còn lại. Số chu kỳ và tuổi thọ thiết kế là dữ liệu hồ sơ. Nhiệt độ pin là trạng thái đầu vào, có thể thay đổi bởi sự cố giả lập.

Độ khó do công thức trọng số trong mã nguồn đánh giá từ diện tích, độ dốc, môi trường, vật cản, năng lượng và số UAV. Chế độ auto chọn theo kết quả này. Kế hoạch cho biết thời gian, năng lượng, độ phủ và tỷ lệ ô mục tiêu có thể điều hướng. Các số này là ước tính theo mô hình, chưa phải xác suất hoàn thành. Điều phối nhiều UAV nằm ngoài phạm vi một UAV của phiên bản này.

## Vòng đời và xử lý sự cố

UAV chưa biết trước số nạn nhân. Cảm biến mô phỏng dùng vị trí thật để tạo phát
hiện. Sau khi kết thúc, bộ chấm dùng tổng số thật để tính các mốc phát hiện.
UAV kết thúc tìm kiếm khi đã quét đủ mọi ô P1/P2 trống, hết đường quét theo kế
hoạch, chạm giới hạn thời gian hoặc pin dành cho tìm kiếm, hay gặp sự cố.
`completed` yêu cầu đủ độ phủ P1/P2 và về trạm không có sự cố. Mốc phát hiện đủ
(`all_detected_s`) là một kết quả chấm riêng.

1. Nạp dữ liệu, xác minh hình học và ngưỡng. Kiểm tra pin, trạng thái cảm biến, GPS, liên lạc và gió tại trạm.
2. Lập đường tìm kiếm P1/P2 từ vùng người dùng chọn, xác định ô đi được theo địa hình và môi trường, giữ ngân sách quay về sau mỗi bước.
3. Mô phỏng cất cánh và di chuyển. Ghi trạng thái và khuyến nghị từng mốc. Một nạn nhân được tính sau khi cảm biến mô phỏng phát hiện. Trong vùng quét, xác suất cơ sở giảm theo tầm nhìn của UAV và độ che khuất của ô nạn nhân. Seed và vị trí quét bảo đảm có thể tái lập.
4. Khi cạn dư pin, hết thời gian, suy giảm liên lạc, lỗi cảm biến, quá nhiệt hoặc xuất hiện ô cấm, ngừng tìm kiếm và thử lập đường về hợp lệ. Khi thiếu GPS, lỗi động cơ, va chạm hoặc không còn đường về hợp lệ, kết thúc mô phỏng tại vị trí hiện tại. Gió vượt ngưỡng được kích hoạt như bất thường có phạm vi chưa biết, nên runtime không xác nhận hành lang quay về.
5. Nếu đã về trạm, ghi sự kiện hạ cánh mô phỏng. Luôn ghi trạng thái cuối và xuất báo cáo.

Sự cố theo lịch được áp dụng tại biên bước bay kế tiếp trong lưới. Bản ghi chứa mốc mô phỏng, mã, mức độ, mô tả, xử lý và kết quả. Nếu chưa phát hiện trong thời hạn cấu hình, log và khuyến nghị xem lại chiến lược. Runtime tiếp tục trong ngân sách. Lỗi vị trí, động cơ hoặc đường về nêu trên không được báo là hạ cánh thành công.

## Chạy

Mở dashboard bằng python -m streamlit run dashboard/app.py. Chọn bản đồ, mở Nhiệm vụ tự động rồi bấm Chạy nhiệm vụ mô phỏng. Chọn Mẫu có sẵn để lọc nhóm kịch bản, tìm theo mã nhiệm vụ và chạy cùng hồ sơ pin đi kèm. Danh mục mẫu được cấu hình bằng mission_catalog trong configs/experiments.yaml. Có thể chuyển sang Thiết lập nhanh hoặc Tải YAML riêng nếu muốn tự nhập. Dashboard chạy trên bản đồ đang chọn, kể cả khi tệp YAML cũ còn trường map_id. Dùng thanh trượt để xem một mốc, lọc log theo mã hoặc mức độ và tải JSON/JSONL.

Chạy dòng lệnh với thư mục kết quả mới:

    python -B scripts/run_sar_mission.py --map-id SAR-0003 --mission configs/sar_mission.yaml --battery data/maps/sar_battery_sample.yaml --output results/sar_mission_run

Ví dụ điền lịch sự cố vào cấu hình nhiệm vụ:

    faults:
      - {at_s: 45, code: LINK_LOSS}
      - {at_s: 80, code: NO_FLY, cell_xy: [20, 17]}

## Checklist trước khi huấn luyện

- Kiểm tra đầy đủ cột và giá trị, đúng miền vật lý giả định, đúng mã băm dữ liệu đăng ký.
- Kiểm tra khóa nhiệm vụ/bước không trùng. Kiểm tra các quan sát giống nhau và nguyên nhân lặp.
- Tách tập theo nhiệm vụ. Đếm mẫu bình thường và bất thường, mức hiếm và nhóm kịch bản theo từng tập.
- Đối chiếu nhãn với quy tắc tạo nhãn. Kiểm tra nhãn và tình huống thực tế từ nguồn độc lập trước khi đánh giá khả năng vận hành thật.
- Tách các sự cố runtime được chèn theo lịch khỏi dữ liệu dùng để kiểm tra XGBoost hiện tại.

    python -B scripts/check_sar_training_data.py --dataset data/risk_dataset/processed/operational_v1/rerun_20261129/dataset.csv --output results/tables/sar_training_check.json


## Điều kiện vận hành và thử nghiệm đối chứng

Mở Nhiệm vụ tự động và chọn kịch bản thử nhanh hoặc chỉnh từng thông số. Có thể chọn toàn bộ bản đồ hoặc một phân khu. Hệ số gió nền và gió giật chỉ áp dụng trong bộ nhớ của lượt chạy. Nhiệt động cơ dùng mô hình tích nhiệt bậc nhất phụ thuộc gió, nhiễu động, tốc độ và hệ số tải nhiệt. Khi chạm ngưỡng nhiệt, runtime thử quay về, còn vượt thêm 8 °C thì dừng mô phỏng. Chỉ số ổn định là chỉ số mô phỏng kết hợp gió và nhiễu động. Nếu đường về hợp lệ, log ghi quay về, còn nếu ô đang đứng không còn đáp ứng giới hạn thì mô phỏng dừng tại đó. Các hệ số chưa được hiệu chuẩn cho thiết bị thật.

Tổng quan hiển thị thời gian tìm, quay về và các mốc phát hiện đầu, cuối và đủ số mục tiêu. Không có phát hiện thì các mốc tương ứng là rỗng trong JSON. Nhật ký nằm ngay dưới Tổng quan. Phần Gợi ý sau mô phỏng kết hợp kết quả nhiệm vụ, nguyên nhân trong log và cảnh báo từ máy học. Nút Thử phương án đề xuất chạy lại cùng bản đồ và seed với các thay đổi được liệt kê, để người dùng so số liệu thực thi.

Tạo lại bộ ca thử bằng lệnh:

    python -B scripts/run_sar_condition_study.py --output results/sar_condition_study

Mặc định chọn bốn bản đồ mỗi mức khó. Mỗi bản đồ có ca gốc, ca toàn bản đồ thuận lợi (pin thiết kế 120 Wh, tốc độ 8 m/s, giới hạn 1800 giây), ca tìm một phần tư bản đồ, và năm ca bất lợi. Dùng cột search_area_xyxy và targets để phân biệt phạm vi. Tập dữ liệu được thiết kế để kiểm thử sức chịu tải của runtime, nên tần suất từng kết quả không đại diện cho UAV ngoài thực địa.

Benchmark ghép cặp mục 24 dùng giao thức `paired-corpus-defense-v2`:

    python -B scripts/run_sar_paired_benchmark.py --output results/sar_defense_paired_unknown_count --workers 4

Dùng đường dẫn đầu ra mới khi chạy lại. CSV ghi thời gian phát hiện 4/8, 8/8,
tìm kiếm và quay về, cùng độ phủ và trạng thái. Mốc chưa đạt để trống.
Thư mục `sar_defense_paired_20261203` lưu kết quả giao thức v1 với quy tắc dừng cũ.
