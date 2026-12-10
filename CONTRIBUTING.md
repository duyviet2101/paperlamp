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

Trình duyệt sẽ mở `http://127.0.0.1:8765`. Gói Python và lệnh CLI có tên `easyread` (tên nội bộ, giữ để tương thích dữ liệu).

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

Chuỗi gốc trong code là tiếng Trung (kế thừa từ mã nguồn ban đầu), luôn bọc qua hàm dịch: frontend `PR.t("已匯入 {n} 篇", { n })`, backend `tr("已匯入 {n} 篇", n=n)`. Bản dịch nằm ở:

- Tiếng Việt: `easyread/web/i18n/vi.json`
- Tiếng Anh: `easyread/web/i18n/en.json` (thiếu thì test sẽ báo)

`python scripts/i18n_check.py` liệt kê chuỗi chưa bọc `PR.t` / `tr` hoặc thiếu bản dịch. Chuỗi không cần dịch (ví dụ prompt cho mô hình) thì thêm chú thích `i18n-ok` cuối dòng. Góp ý câu chữ tiếng Việt chưa tự nhiên cũng rất được hoan nghênh.

## Báo lỗi

Mở [Issue](https://github.com/duyviet2101/paperlamp/issues/new/choose), có mẫu gợi ý cần ghi gì; điền thiếu cũng không sao.
