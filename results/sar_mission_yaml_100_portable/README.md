# 22 YAML nhiệm vụ dùng chung cho bộ bản đồ SAR

Mỗi tệp trong missions/ là một cấu hình độc lập và không có trường map_id. Có thể tái sử dụng cho bất kỳ bản đồ nào trong bộ 1.000 bản đồ. Các cột bản đồ trong index.csv chỉ cho biết những bản đồ đã dùng khi chạy thử. Kết quả thực thi thay đổi theo bản đồ và pin.

## Dashboard

1. Chọn bản đồ trong ô Mã bản đồ SAR.
2. Vào **Nhiệm vụ tự động**, chọn **Mẫu có sẵn** và tìm theo tên tình huống. Mở Xem thông số và tải YAML của mẫu để xem các giá trị cấu hình.
3. Bấm **Chạy nhiệm vụ mô phỏng**. Trong **Đường bay thực tế trong mô phỏng**, quỹ đạo tự phát trong khoảng 10 giây. Có thể tạm dừng, phát lại từ đầu hoặc xem từng bước.
4. Để dùng một bản YAML trên máy, chọn **Tải YAML riêng** và tải một tệp trong missions/. Có thể chọn thêm hồ sơ pin ghi ở cột yaml_pin.

## Các nhóm kịch bản

Mỗi nhóm có 2–3 biến thể. Tất cả mẫu tìm trên toàn bản đồ, dùng trạm hiện tại và để thuật toán tự chọn đường. SAR-0378 là bản đồ chạy thử trong chỉ mục. Kết quả trên bản đồ khác thay đổi theo môi trường và thời điểm phát sinh sự cố.

## Dòng lệnh

    python -B scripts/run_sar_mission.py --map-id SAR-0378 --mission results/sar_mission_yaml_100_portable/missions/099_loi_cam_bien.yaml --battery results/sar_mission_yaml_100_portable/battery/standard.yaml --output results/sar_run_tuy_chon

Dashboard đọc catalog.yaml để hiển thị các mẫu. Cột ten_mau trong index.csv lưu tên mô tả tương ứng. Bộ mẫu dùng trạm của bản đồ và UAV tự lập đường. Nếu tự thêm tọa độ cất cánh hoặc điểm bay, chúng phải hợp lệ trên bản đồ được chọn.

Thư mục legacy giữ các YAML đã rút khỏi danh mục. Dùng các tệp trong missions/ cho các lượt chạy mới.
