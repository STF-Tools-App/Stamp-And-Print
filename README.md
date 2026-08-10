# Tool Chứng Từ - Xóa Phông Ảnh & Đóng Dấu PDF

Tool desktop chạy offline (không cần web), gồm 2 tab:

## Tab 1: Xóa phông ảnh

Xóa nền ảnh, xuất ra PNG nền trong suốt. Có 2 chế độ:

- **Nền trắng** (mặc định, khuyên dùng cho con dấu / chữ ký / scan giấy tờ): xóa theo
  ngưỡng độ sáng, nhanh, không cần internet, không cần cài thêm gì.
- **AI - ảnh bất kỳ**: dùng model AI (`rembg`) để tách chủ thể khỏi nền phức tạp
  (ảnh chụp sản phẩm, chân dung...). Cần cài thêm thư viện + tải model lần đầu (cần internet).

## Tab 2: Đóng dấu vào PDF

Đọc 1 file PDF, cho xem trước từng trang, click vào vị trí muốn đặt con dấu/chữ ký,
rồi lưu ra file PDF mới:

- Nếu ảnh dấu **chưa xóa nền** (còn nền trắng), tool tự động xóa nền trắng trước khi chèn
  (dùng chung logic ngưỡng trắng như tab 1).
- Nếu ảnh dấu **đã có nền trong suốt** sẵn (PNG xuất từ tab 1), tick vào ô
  "Ảnh này đã có nền trong suốt sẵn" để bỏ qua bước xóa nền.
- Nội dung gốc của PDF (chữ, hình...) được giữ nguyên dạng vector, **không bị chuyển
  thành ảnh** — chỉ có ảnh dấu được chèn thêm vào đúng vị trí.
- Có thể đóng nhiều dấu: sau khi lưu, tool tự mở lại file vừa lưu để bạn tiếp tục
  đặt dấu thứ 2, thứ 3... (kể cả ở trang khác) nếu cần.

## 1. Cài đặt

Yêu cầu: Python 3.9+ (tải tại https://python.org, nhớ tick "Add to PATH" lúc cài).

Mở terminal / cmd tại thư mục project, chạy:

```bash
pip install -r requirements.txt
```

Nếu muốn dùng chế độ AI, cài thêm:

```bash
pip install rembg onnxruntime
```

## 2. Chạy tool

```bash
python app.py
```

## 3. Sử dụng - Tab "Xóa phông ảnh"

1. Bấm **"+ Thêm ảnh"** hoặc **"+ Thêm thư mục"** để nạp ảnh vào danh sách bên trái.
2. Bấm vào 1 ảnh trong danh sách để xem trước (ảnh gốc bên trái, kết quả bên phải).
3. Chọn chế độ, chỉnh **Ngưỡng trắng** (mode Nền trắng) nếu viền chưa sạch:
   - Ngưỡng thấp hơn (~150-180): xóa nền mạnh tay hơn, phù hợp nền hơi ố/xám.
   - Ngưỡng cao hơn (~200-230): giữ lại nhiều chi tiết mờ hơn (nét mực nhạt, bút chì).
4. Chọn **Thư mục lưu** (nếu bỏ trống, tool tự tạo thư mục `output_transparent`
   cạnh từng ảnh gốc).
5. Bấm **"▶ Xử lý tất cả"** để chạy hàng loạt.

Cài đặt (thư mục lưu, ngưỡng, chế độ) được tự động nhớ lại cho lần chạy sau.

## 3b. Sử dụng - Tab "Đóng dấu vào PDF"

1. Bấm **"📄 Chọn PDF..."**, chọn file cần đóng dấu. Dùng nút **◀ ▶** để chuyển trang
   nếu PDF nhiều trang.
2. Bấm **"🖼 Chọn ảnh dấu..."**, chọn ảnh con dấu/chữ ký.
   - Nếu ảnh còn nền trắng: để nguyên checkbox, chỉnh **Ngưỡng trắng** nếu cần.
   - Nếu ảnh đã là PNG trong suốt sẵn: tick **"Ảnh này đã có nền trong suốt sẵn"**.
3. **Click trực tiếp lên trang PDF** (khung bên phải) tại vị trí muốn đặt tâm con dấu —
   dấu sẽ hiện ngay lập tức để xem trước.
4. Chỉnh thanh trượt **"Bề rộng dấu (pt)"** để phóng to/thu nhỏ dấu cho vừa.
5. Bấm **"💾 Lưu PDF đã đóng dấu"**. Nếu không chọn nơi lưu, tool tự đặt tên
   `<ten_file_goc>_da_dong_dau.pdf` cạnh file gốc.
6. Muốn đóng thêm dấu thứ 2 (khác trang hoặc khác vị trí): sau khi lưu, tool tự mở lại
   file vừa lưu — cứ tiếp tục click vị trí mới và lưu lại như bình thường.

**Lưu ý:** 1pt = 1/72 inch ≈ 0.35mm. Khung con dấu thật thường ~35-45mm đường kính,
tương đương khoảng 100-130pt.

## 4. Đóng gói thành file .exe (không cần người dùng cài Python)

```bash
pip install pyinstaller
pyinstaller --noconsole --onefile --name "ToolChungTu" app.py
```

File `.exe` sẽ nằm trong thư mục `dist/`. Có thể copy riêng file này cho máy khác dùng
(máy đó không cần cài Python), miễn là **không dùng chế độ AI** — nếu cần chế độ AI,
đóng gói bằng `--onedir` thay vì `--onefile` để tránh treo máy khi giải nén model mỗi lần mở.

## 5. Cấu trúc project

```
BgRemoverTool/
├── app.py           # GUI chính (CustomTkinter, 2 tab)
├── processor.py      # Logic xóa nền ảnh (tách riêng, dùng chung cho cả 2 tab)
├── pdf_stamper.py     # Logic đọc PDF, render preview, chèn ảnh vào PDF
├── requirements.txt
└── README.md
```

## 6. Xử lý sự cố thường gặp

- **Ảnh còn viền trắng mờ quanh nét mực**: giảm "Ngưỡng trắng" xuống (vd 160-170).
- **Ảnh bị mất nét mực nhạt**: tăng "Ngưỡng trắng" lên (vd 210-230), hoặc tắt "Viền mượt".
- **Nền không phải màu trắng thuần** (be, xám, ảnh chụp giấy bị ố): dùng chế độ AI thay vì Nền trắng.
- **Lỗi "No module named rembg"**: chạy `pip install rembg onnxruntime`.
- **Lỗi "No module named pymupdf" / "fitz"**: chạy `pip install PyMuPDF`.
- **Dấu bị lệch vị trí sau khi lưu**: do click chưa đúng chỗ, cứ lưu xong tool tự mở lại
  file — bấm **"✕ Xóa vị trí đã đặt"** rồi click lại vị trí khác, lưu đè lên cùng 1 file
  (nếu muốn thay vị trí dấu vừa đóng, nên làm lại từ file PDF gốc thay vì file đã đóng dấu).
- **PDF bị mật khẩu / khóa chỉnh sửa**: tool hiện chưa hỗ trợ PDF có mật khẩu, cần gỡ
  mật khẩu trước (có thể dùng `qpdf --decrypt`, xem thêm trong docs của thư viện pypdf).
