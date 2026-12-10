# Đóng góp cho PaperLamp

Hoan nghênh mọi Issue và pull request. Vài quy ước dưới đây giúp PR được xem và gộp nhanh hơn.

## Chạy trên máy

Cần Python 3.10+ (và Node.js 22+ nếu sửa bản desktop Electron).

```bash
git clone https://github.com/duyviet2101/paperlamp.git
cd paperlamp
python -m pip install -e .
easyread
```

Trình duyệt sẽ mở `http://127.0.0.1:8765`. Gói Python và lệnh CLI vẫn tên `easyread` để giữ tương thích dữ liệu với PaperRead và EasyRead.

## Chạy test

```bash
python -m unittest discover tests -v
node --test tests/test_*.cjs
python scripts/i18n_check.py
```

## Gửi pull request

- Mở PR vào nhánh `main` của [duyviet2101/paperlamp](https://github.com/duyviet2101/paperlamp).
- Mỗi PR làm một việc, để dễ xem và dễ hoàn tác.
- Ghi rõ đã đổi gì và vì sao; nếu sửa lỗi, ghi cách tái hiện lỗi.
- Có đổi giao diện thì kèm ảnh chụp.
- Sửa lỗi hoặc thêm tính năng thì cố gắng thêm test trong `tests/`.
- Không cần sửa `CHANGELOG.md` và số phiên bản; người duy trì sẽ cập nhật khi phát hành.

## Chữ trên giao diện

Chuỗi gốc trong code là tiếng Trung (giữ như PaperRead để dễ nhận cập nhật), luôn bọc qua hàm dịch: frontend `PR.t("已匯入 {n} 篇", { n })`, backend `tr("已匯入 {n} 篇", n=n)`. Bản dịch nằm ở:

- Tiếng Việt: `easyread/web/i18n/vi.json`
- Tiếng Anh: `easyread/web/i18n/en.json` (thiếu thì test sẽ báo)

`python scripts/i18n_check.py` liệt kê chuỗi chưa bọc `PR.t` / `tr` hoặc thiếu bản dịch. Chuỗi không cần dịch (ví dụ prompt cho mô hình) thì thêm chú thích `i18n-ok` cuối dòng. Góp ý câu chữ tiếng Việt chưa tự nhiên cũng rất được hoan nghênh.

## Lỗi của phần chung

PaperLamp nhận cập nhật từ [PaperRead](https://github.com/YuriyLin/PaperRead) và [EasyRead](https://github.com/Edwardxlai/easyread). Cứ báo lỗi ở đây trước; nếu lỗi nằm ở phần chung, người duy trì sẽ chuyển lên dự án gốc khi phù hợp.

## Báo lỗi

Mở [Issue](https://github.com/duyviet2101/paperlamp/issues/new/choose), có mẫu gợi ý cần ghi gì; điền thiếu cũng không sao.
