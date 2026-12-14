# Trợ lý Ads Thái – Hướng dẫn

Web chạy trên máy tính của anh, dùng để điều phối công việc mã tái:
**tạo mã → phiếu việc cho Muse → web tự dựng video → AI viết content → anh duyệt → danh sách lên camp.**

---

## 1. Cài đặt (làm 1 lần)

1. Giải nén thư mục `ads-tool` ra một chỗ cố định, ví dụ `D:\ads-tool`.
2. Bấm đúp **`cai_dat.bat`**. File này tự cài Python, FFmpeg và các thư viện cần thiết.
   - Nếu máy vừa được cài Python hoặc FFmpeg lần đầu: tắt cửa sổ rồi chạy `cai_dat.bat` thêm 1 lần nữa.
3. Bấm đúp **`chay_web.bat`**. Trình duyệt sẽ tự mở trang `http://127.0.0.1:5000`.

Lúc đầu web lưu dữ liệu vào thư mục `du_lieu_thu` trên máy, để anh dùng thử. Muốn dùng Drive thì làm mục 2.

## 2. Kết nối Google Drive (khoảng 10 phút, làm 1 lần)

1. Vào https://console.cloud.google.com, đăng nhập đúng tài khoản Google dùng cho công việc.
2. Bấm chọn project ở góc trên, chọn **New Project**, đặt tên `ads-tool`, rồi bấm **Create**.
3. Vào menu **APIs & Services → Library**, tìm **Google Drive API** rồi bấm **Enable**.
4. Vào **APIs & Services → OAuth consent screen** (Google Auth Platform):
   - Chọn **External**, điền tên app `ads-tool` và email của anh.
   - Trong mục **Audience / Test users**, thêm chính email của anh.
5. Vào **APIs & Services → Credentials → Create credentials → OAuth client ID**:
   - Application type: **Desktop app**, rồi bấm **Create**.
   - Bấm **Download JSON**, đổi tên file thành **`credentials.json`** và chép vào thư mục `ads-tool`.
6. Mở web, vào **Cài đặt**, chọn Nơi lưu trữ là **Google Drive**, rồi bấm **Lưu**.
   - Trình duyệt sẽ mở trang Google. Chọn tài khoản rồi bấm **Cho phép**.
   - Nếu Google báo "app chưa được xác minh": bấm **Nâng cao → Đi tới ads-tool**. Đây là app của chính anh nên không sao.

Sau bước này, trên Drive sẽ có thư mục `ADS-AO-THAI` với đầy đủ thư mục con.
**Lưu ý:** Muse cũng cần được kết nối vào đúng tài khoản Google này.

> Không gửi `credentials.json` và `token.json` cho ai. Hai file này cho phép truy cập Drive của anh.

## 3. AI viết content (tùy chọn)

1. Lấy API key ở https://platform.claude.com, mục **API Keys**.
2. Dán key vào trang **Cài đặt** của web.

Phí tính theo lượt dùng, mỗi mã chỉ tốn khoảng vài trăm đồng. Không có key thì web vẫn dựng video bình thường, anh gõ content tay.

## 4. Dùng hằng ngày

1. **Kho phôi & prompt** (chuẩn bị 1 lần, cập nhật dần):
   - Thêm ảnh phôi và nhạc nền.
   - Sửa prompt thay phôi và prompt video cho đúng prompt anh hay dùng.
   - Dán vài content đã ra đơn tốt.
2. **+ Mã tái**:
   - Nhập mã và các màu. **Màu đầu tiên là màu chính.**
   - Tải ảnh áo từng màu, ghi thông tin sản phẩm, chọn phôi.
   - Bấm **Tạo**.
3. Tạo xong các mã trong ngày thì **chép câu lệnh ở trang Tổng quan, dán vào Muse**. Muse sẽ đọc phiếu việc trên Drive, tạo ảnh và video, rồi lưu vào `03_Video_tho`.
   - Muse cần đặt tên video đúng mẫu `<Màu không dấu>__<số>.mp4`, ví dụ `Hong__1.mp4`, `Xanh_duong__1.mp4`. Phiếu việc đã ghi rõ yêu cầu này.
4. Web tự kiểm tra Drive mỗi 5 phút. Khi Muse làm xong (phiếu đổi tên thành `XONG_...`, hoặc màu nào cũng đã có video), web tự làm tiếp:
   - Dựng video: màu chính, các màu phụ ở cuối, nhãn tên màu tiếng Thái, badge "มี N สี", icon, chuyển cảnh, nhạc hoặc tiếng gốc.
   - Lưu video vào `04_Video_final`.
   - Viết content tiếng Thái.
   - Muốn dựng ngay thì bấm **Kiểm tra Drive & dựng ngay**.
5. Vào từng mã để duyệt:
   - Xem video, tích các video đạt, sửa content nếu cần.
   - Bấm **Lưu duyệt**. Mã sẽ được ghi vào file `_Danh_sach_len_camp.csv` trên Drive.

## 5. Cấu trúc thư mục trên Drive

```
ADS-AO-THAI/
  _Kho_Phoi/          phôi người mẫu, bối cảnh
  _Kho_Nhac/          nhạc nền
  _Kho_Prompt/        prompt thay phôi, prompt video, content mẫu
  _Viec_cho_Muse/     phiếu việc (Muse làm xong thì đổi tên thành XONG_...)
  _Danh_sach_len_camp.csv
  TAI/<MÃ>/
     01_Anh_goc/  02_Anh_thay_phoi/  03_Video_tho/  04_Video_final/
     content.txt  ma.json
```

## 6. Gặp lỗi

- **"FFmpeg lỗi" hoặc không dựng được:** mở cmd, gõ `ffmpeg -version`. Nếu báo không tìm thấy thì chạy lại `cai_dat.bat`, hoặc ghi đường dẫn đầy đủ tới `ffmpeg.exe` trong trang **Cài đặt**.
- **Video bị bỏ qua:** tên file không đúng mẫu `<Màu>__<số>.mp4`. Trang chi tiết mã sẽ báo file nào sai tên.
- Các lỗi khác hiện trong **Nhật ký** ở trang Tổng quan và trong cửa sổ đen của `chay_web.bat`.
