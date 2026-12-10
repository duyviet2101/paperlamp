<p align="center"><img src="docs/images/paperlamp-logo.png" width="160" alt="PaperLamp"></p>

# PaperLamp · Đèn Sách

Đọc bài báo khoa học tiếng Anh song ngữ Anh – Việt, hỏi AI ngay trên trang, ghi chú và lưu lại trong một thư viện trên máy của bạn.

> **Trạng thái:** giai đoạn đầu. Có bản cài cho macOS (Apple Silicon), Windows x64 và Linux x64 ở trang [Releases](https://github.com/duyviet2101/paperlamp/releases) và trên [trang giới thiệu](https://duyviet2101.github.io/paperlamp/); bản Windows và Linux chưa được thử nhiều, gặp lỗi xin [báo ở đây](https://github.com/duyviet2101/paperlamp/issues).

![Bản dịch tiếng Việt bên trái, PDF gốc bên phải](docs/images/vi/reader.jpg)

## Tính năng

- **Dịch cả bài sang tiếng Việt**, giữ công thức, hình, bảng, chú thích và trích dẫn. Câu bị cắt ngang giữa hai trang được kiểm tra và dịch bổ sung.
- **Đối chiếu với PDF gốc**: xem bản dịch, bản gốc hoặc song ngữ; cuộn đến đâu, PDF bám theo và tô sáng đúng đoạn tương ứng.
- **Hỏi AI ngay trên trang**: bôi đen một đoạn để hỏi, hoặc hỏi cả thư viện. Câu trả lời có trích dẫn, bấm vào là mở đúng bài, đúng đoạn; AI tự đọc, tìm trong bài và xem trang PDF gốc khi cần.
- **Dịch nhanh đoạn bôi đen** và phát âm, có thể dùng một mô hình riêng rẻ hơn, kèm thuật ngữ của bài để dịch sát ngữ cảnh.
- **Sơ đồ tư duy, phân tích sâu, so sánh nghiên cứu** do AI tạo, trả lời bằng tiếng Việt.
- **Ghi chú, tô sáng, nhãn dán, viết tay** trên trang; xuất HTML ngoại tuyến để gửi cho người khác.
- **Thư viện của riêng bạn**: nhập PDF, link arXiv/DOI, bài web, hoặc bài được trích dẫn chỉ với một lần bấm. Thư mục theo dõi tự nhập PDF mới; AI gợi ý danh mục. Tiêu đề gốc hiện lớn, tiêu đề dịch là dòng phụ.
- **Giao diện tiếng Việt** (mặc định) hoặc tiếng Anh; nhiều kiểu chữ đủ dấu tiếng Việt (Times New Roman, Georgia, Baskerville…).
- **Tự báo khi có bản mới** trên trang Releases.

![Thư viện: tiêu đề gốc ở trên, tiêu đề dịch bên dưới](docs/images/vi/library.jpg)

## Cài đặt

Tải bản mới nhất ở trang [Releases](https://github.com/duyviet2101/paperlamp/releases/latest):

| Hệ điều hành | Tệp |
|---|---|
| macOS (Apple Silicon: M1 trở lên) | `PaperLamp-<phiên bản>-arm64.dmg` |
| Windows 10/11 (x64) | `PaperLamp-Setup-<phiên bản>.exe` |
| Linux (x64) | `PaperLamp-<phiên bản>.AppImage` |

PaperLamp chưa được ký số (không có chứng chỉ Apple Developer hay chứng chỉ ký mã Windows), nên hệ điều hành sẽ cảnh báo ở lần mở đầu tiên. Ứng dụng mã nguồn mở và được build tự động trên GitHub Actions từ chính mã nguồn trong repo này.

### macOS

1. Mở tệp `.dmg`, kéo **PaperLamp** vào thư mục **Applications**.
2. Mở PaperLamp. Nếu macOS báo không thể mở vì không xác minh được nhà phát triển, chọn một trong hai cách:
   - **Cách 1:** vào **System Settings → Privacy & Security**, kéo xuống phần Security, bấm **Open Anyway** cạnh dòng nhắc đến PaperLamp, rồi xác nhận bằng mật khẩu hoặc Touch ID. (Từ macOS 15, cách cũ "chuột phải → Open" không còn bỏ qua được cảnh báo.)
   - **Cách 2:** mở **Terminal** và chạy lệnh dưới đây, rồi mở lại ứng dụng. Cách này cũng sửa lỗi "PaperLamp is damaged and can't be opened".
     ```bash
     xattr -cr /Applications/PaperLamp.app
     ```

Chỉ cần làm một lần; các lần sau ứng dụng mở bình thường.

### Windows

Chạy `PaperLamp-Setup-<phiên bản>.exe`. Nếu Windows SmartScreen hiện "Windows protected your PC", bấm **More info → Run anyway**. Trình cài đặt có tiếng Việt và cho chọn thư mục cài.

### Linux

```bash
chmod +x PaperLamp-*.AppImage
./PaperLamp-*.AppImage
```

Trên Ubuntu 22.04 trở lên, nếu báo thiếu FUSE thì cài `libfuse2` (Ubuntu 24.04: `libfuse2t64`).

### Lần mở đầu tiên

Vào **Cài đặt → Mô hình** (biểu tượng bánh răng) để nhập API key (OpenAI, Gemini, Claude, DeepSeek… hoặc dịch vụ tương thích OpenAI), hoặc dùng Claude Code / Codex CLI đã đăng nhập sẵn trên máy. Ngôn ngữ dịch mặc định là tiếng Việt.

## Cài từ mã nguồn (macOS)

Cần Python 3.10+ với [uv](https://docs.astral.sh/uv/) và Node.js.

```bash
git clone https://github.com/duyviet2101/paperlamp.git
cd paperlamp
uv venv .venv
scripts/local-update.sh --build
```

Lệnh cuối cài thư viện, chạy test, build và cài ứng dụng vào `/Applications`. Về sau, để lấy code mới nhất từ repo này rồi build lại, chỉ cần chạy:

```bash
scripts/local-update.sh
```

Chạy thử bản web không cần build:

```bash
uv pip install --python .venv/bin/python -e .
.venv/bin/python -m easyread serve
```

Muốn sửa code hoặc gửi pull request: xem [CONTRIBUTING.md](CONTRIBUTING.md).

## Dữ liệu và quyền riêng tư

Thư viện, bản dịch, ghi chú và cấu hình (kể cả API key) nằm trong `~/PaperLamp` trên máy bạn. Nội dung bài báo chỉ được gửi tới dịch vụ AI do bạn tự cấu hình.

## Đóng góp

Hoan nghênh báo lỗi, góp ý bản dịch, ý tưởng tính năng và pull request:

- **Báo lỗi / góp ý:** mở [Issue trên repo PaperLamp](https://github.com/duyviet2101/paperlamp/issues/new/choose), có sẵn mẫu gợi ý cần ghi gì.
- **Gửi code:** đọc [CONTRIBUTING.md](CONTRIBUTING.md) rồi mở pull request vào nhánh `main` của [duyviet2101/paperlamp](https://github.com/duyviet2101/paperlamp).
- **Dịch giao diện chưa sát:** sửa trực tiếp `easyread/web/i18n/vi.json` và gửi pull request.

## Giấy phép và ghi công

PaperLamp dùng [giấy phép MIT](LICENSE). Mã nguồn kế thừa từ hai dự án mã nguồn mở, cảm ơn các tác giả:

- [PaperRead](https://github.com/YuriyLin/PaperRead) – YuriyLin
- [EasyRead](https://github.com/Edwardxlai/easyread) – LiangXiLin

Sticker dùng giấy phép riêng: Lucide (ISC), một phần Feather (MIT), Mega Doodles Pack (CC BY-SA 4.0); xem [data/stickers/README.md](data/stickers/README.md) và [license-manifest.json](data/stickers/license-manifest.json).
