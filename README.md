<p align="center"><img src="docs/images/paperlamp-logo.png" width="160" alt="PaperLamp"></p>

# PaperLamp · Đèn Sách

Đọc bài báo khoa học tiếng Anh song ngữ Anh – Việt, hỏi AI ngay trên trang, ghi chú và lưu lại trong một thư viện trên máy của bạn.

PaperLamp là bản tùy biến cho người Việt của [PaperRead](https://github.com/YuriyLin/PaperRead), vốn phát triển từ [EasyRead](https://github.com/Edwardxlai/easyread). Phần lớn tính năng là công sức của hai dự án gốc; PaperLamp bổ sung tiếng Việt và một số tiện ích khi đọc.

> **Trạng thái:** giai đoạn đầu, chưa có bản cài sẵn; hiện chỉ build được từ mã nguồn trên macOS (Apple Silicon).

![Đọc song ngữ cạnh trang PDF gốc](docs/images/readingpage.jpg)

## Khác gì so với PaperRead

- **Giao diện tiếng Việt**. Chọn **Cài đặt → Đọc → Ngôn ngữ giao diện → Tiếng Việt**, hoặc dùng nút ngôn ngữ trên thanh trên cùng.
- **Dịch sang tiếng Việt**: thêm tiếng Việt vào danh sách ngôn ngữ dịch. Sơ đồ tư duy, phân tích sâu, so sánh nghiên cứu và các nội dung AI khác cũng trả lời theo ngôn ngữ của bản dịch.
- **Giao diện tiếng Anh đầy đủ**: bổ sung khoảng 90 chuỗi còn thiếu ở bản gốc.
- **AI tự mở bài báo khi cần**: với API tương thích OpenAI, mô hình có thể tự đọc, tìm trong bài và xem trang PDF gốc khi trả lời.
- **Dịch đoạn bôi đen**: chọn được mô hình riêng (ví dụ mô hình rẻ hơn), kèm tên bài và các thuật ngữ liên quan để dịch sát ngữ cảnh.
- **Thêm kiểu chữ**: Times New Roman, Georgia, Baskerville, đều đủ dấu tiếng Việt.
- **Tài liệu tham khảo kiểu tác giả – năm** hiển thị đúng, có in nghiêng, in đậm và liên kết DOI.
- **Tính năng lấy lại từ EasyRead**: phát âm và dịch đoạn chọn, dịch dạng stream có khôi phục, điều hướng và nhập trích dẫn…
- **Báo khi hai dự án gốc có cập nhật** mỗi lần mở ứng dụng.

Chi tiết: [LOCAL_PATCHES.md](LOCAL_PATCHES.md). Các commit EasyRead đã port: [docs/easyread-sync.md](docs/easyread-sync.md).

## Cài từ mã nguồn (macOS)

Cần Python 3.10+ với [uv](https://docs.astral.sh/uv/) và Node.js.

```bash
git clone https://github.com/duyviet2101/paperlamp.git
cd paperlamp
git remote add upstream https://github.com/YuriyLin/PaperRead.git
git remote add easyread https://github.com/Edwardxlai/easyread.git
git fetch upstream && git fetch easyread
uv venv .venv
scripts/local-update.sh --build
```

Lệnh cuối cài thư viện, chạy test, build và cài ứng dụng vào `/Applications`. Hai remote `upstream` và `easyread` dùng để nhận cập nhật từ dự án gốc và để ứng dụng báo khi có commit mới.

Chạy thử bản web không cần build:

```bash
uv pip install --python .venv/bin/python -e .
.venv/bin/python -m easyread serve
```

Hướng dẫn chung về mô hình AI, Docker và phát triển: [README tiếng Anh của PaperRead](README.en.md), [CONTRIBUTING.md](CONTRIBUTING.md).

## Dữ liệu và quyền riêng tư

Thư viện, bản dịch, ghi chú và cấu hình (kể cả API key) nằm trong `~/PaperLamp` trên máy bạn. Nếu máy đã có thư mục `~/PaperRead` (từ PaperRead), PaperLamp dùng luôn thư mục đó và không di chuyển gì. Nội dung bài báo chỉ được gửi tới dịch vụ AI do bạn tự cấu hình.

## Đóng góp

Hoan nghênh báo lỗi, góp ý bản dịch và pull request. Lỗi thuộc phần chung của PaperRead nên báo ở [repo PaperRead](https://github.com/YuriyLin/PaperRead/issues) để mọi người cùng được sửa.

## Giấy phép và ghi công

Mã nguồn dùng [giấy phép MIT](LICENSE), giữ nguyên bản quyền của các tác giả gốc:

- [EasyRead](https://github.com/Edwardxlai/easyread) – LiangXiLin
- [PaperRead](https://github.com/YuriyLin/PaperRead) – YuriyLin

Sticker dùng giấy phép riêng: Lucide (ISC), một phần Feather (MIT), Mega Doodles Pack (CC BY-SA 4.0); xem [data/stickers/README.md](data/stickers/README.md) và [license-manifest.json](data/stickers/license-manifest.json).

PaperLamp là dự án cộng đồng độc lập, không liên kết và không được bảo trợ bởi tác giả PaperRead hay EasyRead.
