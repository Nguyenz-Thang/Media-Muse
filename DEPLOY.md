# Đưa web lên tên miền riêng

Có 2 cách. **Làm bước 0 trước dù chọn cách nào.**

| | Cách A: Cloudflare Tunnel (chạy trên máy anh) | Cách B: Thuê VPS |
|---|---|---|
| Chi phí | Miễn phí | VPS khoảng 5–10 USD/tháng |
| Khi tắt máy tính | Web tắt theo | Chạy 24/24 |
| Đăng nhập Google Drive | Như bình thường | Đăng nhập trên máy rồi tải `token.json` lên |
| Điều kiện | Tên miền quản lý DNS ở Cloudflare | Trỏ bản ghi A của tên miền về IP VPS |

Nên làm **Cách A** trước cho nhanh. Khi muốn web chạy cả lúc tắt máy thì chuyển sang **Cách B**.

---

## Bước 0: Đặt mật khẩu (bắt buộc)

Web chứa API key OpenAI và quyền vào Google Drive của anh. Không có mật khẩu thì ai biết địa chỉ cũng vào được.

1. Mở web trên máy như mọi ngày, vào **Cài đặt**.
2. Ở mục **Mật khẩu đăng nhập web**, nhập mật khẩu 2 lần (ít nhất 8 ký tự, nên dài và khó đoán), rồi bấm **Lưu cài đặt**.
3. Từ giờ mở web sẽ hiện trang đăng nhập. Một trình duyệt đăng nhập 1 lần dùng được 30 ngày. Sai 5 lần thì bị khóa 10 phút.
4. **Quên mật khẩu:** trên máy đang chạy web, bấm đúp `dat_mat_khau.bat`, gõ mật khẩu mới 2 lần (chữ không hiện khi gõ), rồi tắt và chạy lại `chay_web.bat`. Cài đặt, key và Drive giữ nguyên.

---

## Cách A: Cloudflare Tunnel, web vẫn chạy trên máy anh

Cloudflare tạo một đường hầm từ máy anh ra tên miền, có HTTPS sẵn. Không cần mở cổng router, không cần IP tĩnh.

**Điều kiện:** tên miền phải dùng DNS của Cloudflare. Nếu đang ở nhà cung cấp khác (Mắt Bão, PA, Tenten, GoDaddy...):
vào dash.cloudflare.com → **Add a domain** → nhập tên miền → gói **Free** → Cloudflare đưa 2 nameserver
→ vào trang quản lý tên miền ở nhà cung cấp cũ, đổi nameserver sang 2 cái đó (chờ vài phút đến vài giờ).

**Các bước:**

1. Vào dash.cloudflare.com → **Zero Trust** → **Networks** → **Tunnels** → **Create a tunnel** → chọn **Cloudflared** → đặt tên, ví dụ `ads-tool`.
2. Chọn **Windows**. Cloudflare hiện một lệnh dạng `cloudflared.exe service install eyJ...`.
   - Tải và cài `cloudflared` theo link trên trang đó (hoặc mở CMD gõ `winget install Cloudflare.cloudflared`).
   - Mở **CMD bằng quyền Administrator**, dán lệnh `cloudflared service install eyJ...` rồi Enter. Tunnel sẽ tự chạy cùng Windows.
3. Bấm **Next**, sang mục **Public Hostname**:
   - Subdomain: `ads` (hoặc tên anh thích), Domain: chọn tên miền của anh
   - Service: Type **HTTP**, URL **localhost:5000**
   - Bấm **Save**.
4. Chạy web như thường (`chay_web.bat`), mở `https://ads.tenmiencuaanh.com`, đăng nhập bằng mật khẩu ở Bước 0.

**Bảo vệ thêm (nên làm):** trong Zero Trust → **Access** → **Applications** → **Add an application** → **Self-hosted**, nhập tên miền trên,
tạo Policy **Allow** với **Emails** = email của anh (và người trong team). Từ đó ai vào web cũng phải nhập mã Cloudflare gửi về email trước, rồi mới tới trang mật khẩu của web.

Lưu ý: máy tắt hoặc tắt `chay_web.bat` thì web trên tên miền cũng tắt.

---

## Cách B: Thuê VPS, chạy 24/24

### B1. Thuê VPS và trỏ tên miền
- Thuê VPS **Ubuntu 22.04 hoặc 24.04**, tối thiểu **2 CPU, 4 GB RAM** (dựng video bằng FFmpeg khá nặng). Ví dụ: Vultr, DigitalOcean, Hetzner, hoặc nhà cung cấp Việt Nam.
- Vào trang quản lý DNS của tên miền, tạo bản ghi:
  - Loại **A**, tên `ads`, giá trị = **IP của VPS**. Nếu DNS ở Cloudflare thì để **DNS only** (đám mây xám).

### B2. Cài Docker và chạy web
SSH vào VPS rồi chạy lần lượt:

```bash
curl -fsSL https://get.docker.com | sh
git clone https://github.com/Nguyenz-Thang/Media-Muse.git
cd Media-Muse
cp .env.example .env
nano .env        # sửa TEN_MIEN=ads.tenmiencuaanh.com và WEB_PASSWORD=mật-khẩu-dài
docker compose up -d --build
```

Đợi 1–2 phút rồi mở `https://ads.tenmiencuaanh.com`. Caddy tự xin chứng chỉ HTTPS. Đăng nhập bằng `WEB_PASSWORD`.

Nếu repo để chế độ Private, lúc `git clone` GitHub sẽ hỏi tài khoản. Dùng Personal Access Token thay cho mật khẩu.

### B3. Kết nối Google Drive trên server
Server không có trình duyệt nên không đăng nhập Google trực tiếp được. Làm như sau:

1. Trên **máy tính**, chạy web và chọn Google Drive trong Cài đặt như hướng dẫn trong HUONG_DAN.md, đăng nhập Google cho xong.
   Trong thư mục tool trên máy sẽ có 2 file `credentials.json` và `token.json`.
2. Trong Google Cloud, mục **OAuth consent screen**, nhớ bấm **Publish app**. Nếu không, token hết hạn sau 7 ngày và server mất kết nối Drive.
3. Mở web trên tên miền → **Cài đặt** → tải 2 file đó lên → chọn Nơi lưu trữ **Google Drive** → **Lưu cài đặt**.
4. Nhập lại API key OpenAI trong Cài đặt (server có cài đặt riêng, không lấy từ máy tính).

Không gửi 2 file này hay API key cho ai, và không đưa chúng lên GitHub.

### Cập nhật khi có code mới
```bash
cd Media-Muse && git pull && docker compose up -d --build
```
Dữ liệu (cài đặt, token, cache) nằm trong thư mục `Media-Muse/data` nên cập nhật không mất gì.

### Xem log khi có lỗi
```bash
docker compose logs -f web
```

---

## Ghi chú kỹ thuật
- Biến môi trường app đọc được:
  - `HOST`, `PORT`: địa chỉ lắng nghe.
  - `DATA_DIR`: nơi lưu config, token, cache.
  - `WEB_PASSWORD`: mật khẩu, ghi đè mật khẩu đặt trong Cài đặt.
  - `SERVER=1`: chạy bằng waitress, không mở trình duyệt, không đăng nhập Google tương tác.
  - `COOKIE_SECURE=1`: cookie chỉ gửi qua HTTPS.
- Nếu `HOST` khác `127.0.0.1` mà chưa có mật khẩu, web từ chối chạy.
- Chỉ chạy **1 bản** web cho mỗi thư mục Drive. Hai bản cùng chạy (máy tính và VPS) sẽ cùng dựng một mã. Khi chuyển lên VPS thì tắt bản trên máy tính.
