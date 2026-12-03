# Bộ tài liệu báo cáo và bảo vệ hiện hành

Bắt đầu chuẩn bị bảo vệ từ [hướng dẫn theo mục 21–26](defense_20261203.md). Tệp này nối nguồn bằng chứng, đối chứng ghép cặp mới và thao tác demo trên dashboard hiện tại.

Mở bản Word ở liên kết bên dưới; tài liệu hỗ trợ đọc theo thứ tự:

1. [research_report.md](research_report.md): báo cáo đầy đủ, kết quả và sáu hình từ artifact đã kiểm chứng.
2. [limitations.md](limitations.md): giới hạn vật lý/cảm biến, thống kê, nhãn AI và phạm vi kết luận.
3. [presentation_script.md](../slides/presentation_script.md):10 phần, lời dẫn 12 phút và câu hỏi phản biện.
4. [demo_runbook.md](../slides/demo_runbook.md): các thao tác, cặp minh họa cố định và phương án ngoại tuyến.

Bản Word hiện hành: [523H0035-523H0013_DACNTT_Research_Report.docx](523H0035-523H0013_DACNTT_Research_Report.docx).
Bản tiếng Anh gồm 30 trang, 9 chương, 18 bảng, 8 hình, 17 công thức và 13 tài liệu tham khảo IEEE.
Mục lục và danh mục hình/bảng đã được cập nhật; toàn bộ trang đã được kiểm tra qua bản render.
Bản mẫu và Word `UAV_SAR_Project_Report.docx` từ giai đoạn trước giữ nguyên.
Xem [word_report_validation.json](word_report_validation.json) để đối chiếu kiểm chứng,
và [references_ieee.json](references_ieee.json) để đọc thông tin nguồn trích dẫn.
Các bản Markdown dưới đây vẫn phục vụ phân tích và chuẩn bị thuyết trình.

Báo cáo có dữ liệu CSVđính kèm và manifesthash nguồn. Các file này là sản phẩm
phân tích từ dữ liệu cố định, không sửa kết quả chạy hoặc huấn luyện lại.
Kết quả AI chưa đạt được giữ đầy đủ: chọn XGB theovalidation,testF1=0,9174,
Critical recall=75,06%,201/806 mẫu Critical thành High,6/74 đợt và 3/54 mission Critical
bị bỏ sót toàn bộ mẫu Critical.74 đợt không phải các sự kiện độc lập.

Để dựng lại phần số liệu và hình tại thư mục gốc:

```powershell
python -B scripts/build_research_report.py
```

Lệnh không mở searchholdout 6200–6229, không mô phỏng và không fitmodel.
Tài liệu giới hạn, lời nói vàrunbookđược biên soạn riêng. Phải diễn tập thật và
backupnguồn/dataset/model sang thiết bị khác trước khi đánh dấu hoàn thành.
