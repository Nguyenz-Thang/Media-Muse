"""Tên màu Việt -> Thái, tên file không dấu, và vẽ nhãn chữ Thái thành ảnh PNG."""
import hashlib
import os
import platform
import re
import unicodedata

from PIL import Image, ImageDraw, ImageFont, features

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")

COLORS_TH = {
    "trang": "สีขาว", "den": "สีดำ", "hong": "สีชมพู", "hong phan": "สีชมพูอ่อน",
    "do": "สีแดง", "do do": "สีแดงเลือดหมู", "xanh duong": "สีฟ้า", "xanh da troi": "สีฟ้า",
    "xanh navy": "สีกรมท่า", "navy": "สีกรมท่า", "xanh than": "สีกรมท่า", "xanh la": "สีเขียว",
    "xanh reu": "สีเขียวขี้ม้า", "xanh mint": "สีเขียวมิ้นท์", "vang": "สีเหลือง", "kem": "สีครีม",
    "be": "สีเบจ", "nau": "สีน้ำตาล", "tim": "สีม่วง", "xam": "สีเทา", "cam": "สีส้ม",
    "ghi": "สีเทา", "bac": "สีเงิน", "vang dong": "สีทอง",
}


def slug(text):
    """'Xanh dương' -> 'Xanh_duong' (dùng làm tên file)."""
    t = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_")


def code_slug(text):
    """Mã sản phẩm: bỏ dấu, giữ chữ, số, gạch ngang. 'la-553 ' -> 'LA-553'."""
    t = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Za-z0-9-]+", "_", t.strip()).strip("-_").upper()


def color_th(vi):
    """Tên màu tiếng Việt -> tiếng Thái. Nếu anh gõ sẵn tiếng Thái thì giữ nguyên."""
    if re.search("[\u0E00-\u0E7F]", vi):
        return vi.strip()
    key = slug(vi).replace("_", " ").lower()
    return COLORS_TH.get(key, vi)


def _font(size):
    cands = [
        os.path.join(ASSETS, "font.ttf"),
        r"C:\Windows\Fonts\LeelaUIb.ttf", r"C:\Windows\Fonts\LeelawUI.ttf", r"C:\Windows\Fonts\tahomabd.ttf",
        "/System/Library/Fonts/Supplemental/Thonburi.ttc", "/System/Library/Fonts/Thonburi.ttc",
        "/usr/share/fonts/truetype/tlwg/Kinnari-Bold.ttf", "/usr/share/fonts/truetype/tlwg/Garuda-Bold.ttf",
        "/usr/share/fonts/opentype/tlwg/Kinnari-Bold.otf", "/usr/share/fonts/opentype/tlwg/Garuda-Bold.otf",
    ]
    for c in cands:
        if os.path.exists(c):
            kw = {"layout_engine": ImageFont.Layout.RAQM} if features.check("raqm") else {}
            return ImageFont.truetype(c, size, **kw)
    raise RuntimeError("Không tìm thấy font tiếng Thái. Hãy chép 1 file font .ttf vào assets/font.ttf")


def pill(text, size=64, fg=(255, 255, 255), bg=(220, 40, 90, 235), icon=None):
    """Nhãn bo tròn có chữ (và icon PNG tuỳ chọn). Có bộ nhớ đệm trong assets/labels."""
    key = hashlib.md5(f"{text}|{size}|{fg}|{bg}|{icon}".encode()).hexdigest()[:16]
    out = os.path.join(ASSETS, "labels", key + ".png")
    if os.path.exists(out):
        return out
    font = _font(size)
    tb = font.getbbox(text)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    em = None
    if icon:
        em = Image.open(os.path.join(ASSETS, "icons", icon)).convert("RGBA")
        em = em.resize((int(size * 1.15), int(size * 1.15)))
    pad_x, pad_y = int(size * .6), int(size * .35)
    ew = em.width + int(size * .25) if em else 0
    img = Image.new("RGBA", (tw + ew + 2 * pad_x, th + 2 * pad_y + int(size * .25)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, img.width - 1, img.height - 1], radius=img.height // 2, fill=bg)
    if em:
        img.alpha_composite(em, (pad_x, (img.height - em.height) // 2))
    d.text((pad_x + ew - tb[0], pad_y - tb[1] + int(size * .1)), text, font=font, fill=fg)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.save(out)
    return out


def is_windows():
    return platform.system() == "Windows"
