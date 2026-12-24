# Nhật ký phiên bản

Mục của mỗi phiên bản hiện trong hộp thoại cập nhật của app và trên trang Releases.

## 1.0.2

- Bài gọi bằng \input (Main không có gói subfiles) giờ biên dịch được bằng F5. Tệp có \documentclass{subfiles} vẫn dùng \subfile như cũ.
- Đang mở chính tệp Main thì F5 biên dịch cả tài liệu.
- Tệp có \documentclass riêng thì biên dịch theo chính nó, không dùng Main đang chọn.
- Đầu trang, chân trang hiện đủ ngay lần biên dịch đầu.
- Ctrl+bấm lên chữ nằm trên logo chìm không còn mở tệp vẽ logo.

## 1.0.1

- Biên dịch hỏng thì báo lỗi, không hiện lại PDF cũ như thành công.
- Thiếu TeX Live thì báo rõ, không treo ở "Đang biên dịch".
- Tệp chưa lưu: bấm F5 thì hỏi chỗ lưu rồi biên dịch.
- Ctrl+bấm trên PDF nhảy đúng dòng ở mọi trang và mức phóng, kể cả tệp không có Main.
- Dòng lỗi được đánh dấu đúng tệp, đúng dòng.
- Macro TeXstudio có hộp nhập không còn làm app tắt.
- Mở rồi lưu tệp không phải UTF-8 không còn hỏng chữ.
- Xem trước TikZ chạy được khi chưa chọn Tikzset.tex, không cần pdftoppm và không làm đơ app.

## 1.0.0

- Bản phát hành đầu tiên có bộ cài, không cần cài Python.
- App tự báo khi có bản mới, tải về và mở lại.
- Đóng app khi còn tab chưa lưu thì hỏi lưu trước.
- Sửa lỗi Ctrl+N không tạo được tab mới.
- Biên dịch không còn nháy cửa sổ đen.
