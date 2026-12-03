# Bộ dữ liệu SAR 2D

Mỗi thư mục bản đồ có bốn tệp.

- `scenario.json` chứa metadata quan sát được, trạm, quy ước tọa độ và danh sách vật cản.
- `layers.npz` chứa các lưới 40 × 40. Đọc bằng `numpy.load(path, allow_pickle=False)` và truy cập lưới bằng `[y, x]`.
- `labels.json` chứa tọa độ thật của nạn nhân, quỹ đạo tham chiếu và thời gian tích lũy tại từng điểm.
- `map.png` minh họa vùng ưu tiên, vật cản, trạm, hai chặng bay, mũi tên và chín lớp môi trường.

`manifest.json` liệt kê bản đồ theo tập train/validation/test, mã SHA-256 từng tệp và phép kiểm tra khoảng cách Jaccard trên lưới vật cản. Tái tạo bằng `python -B scripts/generate_sar_corpus.py --output <thu-muc-moi>`, dùng seed và count trong manifest nếu khác mặc định.

## Dùng trong học máy và học tăng cường

Dùng `scenario.json` và những lớp quan sát được phù hợp với thiết kế cảm biến. Giữ `labels.json` cho môi trường chấm điểm hoặc dữ liệu chuyên gia. Ảnh PNG hiển thị nhãn thật. Quỹ đạo tham chiếu được lập với tọa độ nạn nhân đã biết nên các điểm đích của nó tiết lộ nhãn và kết quả không đại diện cho tìm kiếm mù. P1/P2 được sinh để tương quan với sự có mặt của nạn nhân. Tránh đưa độ che khuất, GPS hoặc các trường đầy đủ vào quan sát nếu tác nhân chỉ có cảm biến cục bộ.

## Quy ước mô phỏng

Mỗi ô 10 m. Giá trị visibility, occlusion, turbulence, gps_quality và link_quality là chỉ số 0–1. Độ che khuất ước lượng từ vị trí vật cản và chênh cao cục bộ. Gió và môi trường là trường không gian tĩnh trong mỗi chuyến. Mô hình bay lưới 8 hướng ở độ cao 50 m so với mốc bản đồ, né các cột vật cản và cấm cắt góc. A* dùng chi phí rủi ro theo ô, còn ước tính thời gian và năng lượng dùng thành phần gió theo hướng bay. Thời gian bao gồm dừng quét tại các điểm đích. Cấp khó kiểm soát mật độ vật cản và cường độ môi trường theo dải sinh dữ liệu. Độ khó thực nghiệm còn phụ thuộc thuật toán và mô hình cảm biến.
