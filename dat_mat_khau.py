"""Đặt lại mật khẩu đăng nhập web khi quên. Chạy: dat_mat_khau.bat (Windows) hoặc python dat_mat_khau.py"""
import getpass
import json
import os

from werkzeug.security import generate_password_hash

data = os.path.abspath(os.environ.get("DATA_DIR") or os.path.dirname(os.path.abspath(__file__)))
cfg_file = os.path.join(data, "config.json")
cfg = json.load(open(cfg_file, encoding="utf-8")) if os.path.exists(cfg_file) else {}

print("Dat lai mat khau dang nhap web (go mat khau se khong hien chu, cu go roi Enter)")
while True:
    pw = getpass.getpass("Mat khau moi (it nhat 8 ky tu): ")
    if len(pw) < 8:
        print("  -> Ngan qua, go lai.")
        continue
    if getpass.getpass("Go lai mat khau moi: ") != pw:
        print("  -> Hai lan khong giong nhau, go lai.")
        continue
    break

cfg["web_password_hash"] = generate_password_hash(pw)
with open(cfg_file, "w", encoding="utf-8") as f:
    json.dump(cfg, f, ensure_ascii=False, indent=2)
print("XONG. Tat cua so chay_web.bat (neu dang mo) roi chay lai de dung mat khau moi.")
if os.environ.get("WEB_PASSWORD"):
    print("Luu y: may nay dang dat bien WEB_PASSWORD, bien do se duoc dung thay cho mat khau vua dat.")
