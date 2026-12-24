# A2Tex-Studio

Trình soạn thảo LaTeX cho giáo viên Toán trên Windows: biên dịch nhanh bằng tệp `.fmt`, xem PDF cạnh mã, thư viện hình TikZ, thanh nút tùy biến.

## Cài đặt

1. Cài [TeX Live](https://tug.org/texlive/) 2022 trở lên hoặc [MiKTeX](https://miktex.org/) (cần `pdflatex` và `synctex` trong `PATH`).
2. Vào [Releases](https://github.com/tthuu-pixel/a2tex-studio/releases/latest), tải `A2Tex-Studio-Setup-<phiên bản>.exe` rồi chạy. Không cần quyền quản trị, không cần cài Python.
3. Windows có thể báo "Windows protected your PC" vì bộ cài chưa có chữ ký số. Bấm *More info*, rồi *Run anyway*.

## Cập nhật

Mỗi lần mở, app kiểm tra bản mới. Có bản mới thì góc dưới bên phải hiện nút **Cập nhật**. Bấm vào để tải, tải xong app hỏi lưu bài rồi mở lại. Kiểm tra bằng tay ở menu *Help > Kiểm tra cập nhật*.

Phần lớn bản cập nhật chỉ tải mã của app, khoảng 100 KB. Khi đổi phiên bản Python hoặc PySide6 thì app tải cả bộ cài.

Cài đặt, kho Main, thanh nút và thư viện TikZ nằm ở `%APPDATA%\A2Tex-Studio-Public`. Cập nhật hay gỡ app đều không xóa thư mục này.

## Thiết lập ban đầu

- Kho Main: `Ctrl+M`, chọn *Thêm file Main* hoặc *Quét thư mục*, rồi *Tạo / Cập nhật .fmt*.
- Thanh nút nhanh: bấm *Tùy biến* ở cuối thanh công cụ, có thể nhập từ tệp `.txsprofile` của TeXstudio.
- Thư viện TikZ: `F9`, chọn tệp `Tikzset.tex` hoặc lưu từng đoạn TikZ.

## Chạy từ mã nguồn

```powershell
pip install -r requirements.txt
python main.py
```

Bản này lưu dữ liệu trong `data\` và không tự cập nhật.

## Phát hành bản mới

1. Tăng `__version__` trong `studio/__init__.py`, ví dụ `1.0.1`.
2. Thêm mục `## 1.0.1` vào `NHAT-KY.md`.
3. Đẩy lên `main`. GitHub Actions đóng gói, chạy thử trên Windows rồi đăng lên Releases.

Mỗi lần đẩy, `tests/thu_app.py` chạy app thật với TeX Live trên Windows (tab Actions, mục "Thử app với TeX Live"). Muốn thử trước thì đẩy lên nhánh `kiem-tra`.

Đẩy lên mà không tăng phiên bản thì chỉ đóng gói thử.
