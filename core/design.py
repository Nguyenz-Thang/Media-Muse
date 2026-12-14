"""Thiết kế mã test: thư viện chi tiết -> kết hợp biến thể -> phiếu việc cho Muse -> chọn mẫu -> ra mã."""
import datetime as dt
import json
import os
import random
import threading

from . import pipeline as pl
from .thai import slug

THU_VIEN = "thu_vien_chi_tiet.txt"
INDEX_TK = "_index_thiet_ke.json"
GOC_NAME = "Mau_goc"
KET_QUA = "Ket_qua"

STATUS_TK = {"cho_muse": "Chờ Muse thiết kế", "cho_chon": "Có mẫu – chờ chọn", "da_chon": "Đã chọn ra mã"}

DEFAULT_LIB = """# Thư viện chi tiết thiết kế. Mỗi nhóm bắt đầu bằng "## Tên nhóm".
# Mỗi dòng một chi tiết:  Tên ngắn: mô tả để Muse vẽ
# Thêm ⭐ ở đầu dòng cho chi tiết đang WIN (đồng nghiệp chạy tốt) -> được ưu tiên khi kết hợp.

## Cổ áo
Cổ tim xếp ly: cổ chữ V nông, hai bên có xếp ly nhỏ chạy dọc xuống ngực
Cổ tròn viền ren: cổ tròn có viền ren mảnh cùng màu
Cổ đổ: cổ đổ mềm rủ nhẹ trước ngực
Cổ sen: cổ sen bo tròn bản vừa, viền mảnh
Cổ bẻ: cổ bẻ kiểu sơ mi, đứng form
Cổ thắt nơ: cổ có dây buộc nơ mảnh cùng vải

## Cúc áo
Cúc ngọc trai: hàng cúc ngọc trai trắng nhỏ phía trước
Cúc bọc vải: cúc bọc cùng vải áo
Cúc vàng: cúc kim loại màu vàng nhạt sang trọng
Cúc giả trang trí: 3 cúc trang trí ở nẹp ngực, không mở

## Tay áo
Tay lỡ phồng: tay lỡ hơi phồng ở bắp, bo chun nhẹ ở cửa tay
Tay loe: tay lỡ loe nhẹ ở cửa tay
Tay voan: tay áo bằng voan mỏng xuyên thấu cùng màu
Tay bo cúc: cửa tay có măng sét nhỏ cài 1 cúc
Tay cánh tiên: tay ngắn cánh tiên xếp tầng

## Họa tiết thêm
Thêu hoa nhỏ: thêu hoa nhỏ tinh tế quanh cổ áo
Ren viền gấu: viền ren ở gấu áo
Đính hạt: đính hạt nhỏ lấp lánh nhẹ quanh cổ
Nẹp tương phản: nẹp trước viền màu tương phản nhẹ

## Dáng áo
Dáng suông che bụng: form suông rộng vừa, che bụng
Vạt bầu: gấu áo bo tròn vạt bầu, sau dài hơn trước
Peplum nhẹ: chiết eo nhẹ, có bèo peplum ngắn ở eo
Xẻ tà hai bên: gấu thẳng, xẻ tà nhỏ hai bên hông
"""

GIU_NGUYEN = {
    "vai": "chất vải",
    "hoa_tiet": "họa tiết, hoa văn",
    "mau": "màu sắc",
}

_LOCK = threading.Lock()


def now_id():
    return "TK" + dt.datetime.now().strftime("%y%m%d-%H%M%S")


# ---------- thư viện chi tiết ----------
def lib_text(store):
    t = store.read_text([pl.KHO_PROMPT, THU_VIEN])
    if t is None:
        store.write_text([pl.KHO_PROMPT, THU_VIEN], DEFAULT_LIB)
        t = DEFAULT_LIB
    return t


def parse_lib(text):
    """-> {nhóm: [{ten, mo_ta, win}]}"""
    lib, cur = {}, None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or (line.startswith("#") and not line.startswith("##")):
            continue
        if line.startswith("##"):
            cur = line.lstrip("#").strip()
            lib[cur] = []
            continue
        if cur is None:
            continue
        win = line.startswith("⭐") or line.startswith("*")
        line = line.lstrip("⭐*").strip()
        ten, _, mo_ta = line.partition(":")
        lib[cur].append({"ten": ten.strip(), "mo_ta": (mo_ta or ten).strip(), "win": win})
    return lib


# ---------- kết hợp biến thể ----------
def combos(lib, chosen, n, per_variant=2, seed=None):
    """chosen: {nhóm: [tên chi tiết được phép]}. Mỗi biến thể đổi 1..per_variant nhóm,
    chi tiết ⭐ win được ưu tiên gấp 3, không trùng tổ hợp."""
    rnd = random.Random(seed)
    pools = {g: [it for it in lib.get(g, []) if it["ten"] in names] for g, names in chosen.items()}
    pools = {g: v for g, v in pools.items() if v}
    if not pools:
        return []
    groups = list(pools)
    out, seen, tries = [], set(), 0
    while len(out) < n and tries < n * 50:
        tries += 1
        k = rnd.randint(1, min(per_variant, len(groups)))
        gs = rnd.sample(groups, k)
        pick = []
        for g in gs:
            items = pools[g]
            weights = [3 if it["win"] else 1 for it in items]
            pick.append({"nhom": g, **rnd.choices(items, weights)[0]})
        key = tuple(sorted(p["nhom"] + p["ten"] for p in pick))
        if key in seen:
            continue
        seen.add(key)
        out.append({"thay_doi": pick, "ten": " + ".join(p["ten"] for p in pick)})
    return out


def variant_prompt(v, keep, extra=""):
    giu = ", ".join(GIU_NGUYEN[k] for k in keep if k in GIU_NGUYEN) or "chất vải và họa tiết"
    doi = "; ".join(f"{p['nhom'].lower()}: {p['mo_ta']}" for p in v.get("thay_doi", [])) or v.get("mo_ta", "")
    s = (f"Thiết kế lại chiếc áo trong ảnh mẫu gốc. GIỮ NGUYÊN {giu} của áo gốc. "
         f"CHỈ thay đổi: {doi}. Những phần khác giữ như áo gốc. "
         "Ảnh dọc 9:16, áo mặc trên người mẫu nữ châu Á 40-50 tuổi (không cần rõ mặt) hoặc manocanh, "
         "chụp chính diện, ánh sáng tự nhiên, chân thực như ảnh chụp sản phẩm.")
    return s + (f" Yêu cầu thêm: {extra}" if extra else "")


# ---------- đợt thiết kế ----------
def load_index(store):
    return json.loads(store.read_text([INDEX_TK], "{}") or "{}")


def load_dot(store, dot_id):
    t = store.read_text([pl.THIET_KE, dot_id, "dot.json"])
    return json.loads(t) if t else None


def save_dot(store, dot):
    with _LOCK:
        dot["updated"] = pl.now()
        store.write_text([pl.THIET_KE, dot["id"], "dot.json"], json.dumps(dot, ensure_ascii=False, indent=2))
        idx = load_index(store)
        idx[dot["id"]] = {k: dot.get(k) for k in ("id", "ten", "status", "created", "updated")}
        idx[dot["id"]].update(n_mau=len(dot["variants"]), n_kq=dot.get("n_kq", 0), n_ma=len(dot.get("chosen", {})))
        store.write_text([INDEX_TK], json.dumps(idx, ensure_ascii=False, indent=2))


def create_dot(store, ten, image, keep, variants, extra, info, color):
    """image = (tên file, bytes). variants = list {ten, thay_doi | mo_ta}."""
    dot_id = now_id()
    ext = os.path.splitext(image[0])[1].lower() or ".jpg"
    store.ensure([pl.THIET_KE, dot_id, KET_QUA])
    store.upload_bytes(image[1], [pl.THIET_KE, dot_id], GOC_NAME + ext)
    for i, v in enumerate(variants):
        v["so"] = f"{i+1:02d}"
        v["file"] = f"{dot_id}__{v['so']}.jpg"
        v["prompt"] = variant_prompt(v, keep, extra)
    dot = {"id": dot_id, "ten": ten or dot_id, "goc": GOC_NAME + ext, "keep": keep, "extra": extra,
           "info": info, "color": color or "Mẫu", "variants": variants, "status": "cho_muse",
           "created": pl.now(), "chosen": {}, "n_kq": 0}
    dot["ticket"] = write_ticket(store, dot)
    save_dot(store, dot)
    return dot


def write_ticket(store, dot):
    folder = f"{store.root_name}/{pl.THIET_KE}/{dot['id']}"
    lines = [
        f"PHIẾU VIỆC – THIẾT KẾ MẪU MỚI – đợt {dot['id']} ({dot['ten']}) – tạo lúc {dot['created']}",
        "",
        f"Ảnh mẫu gốc: {folder}/{dot['goc']}",
        f"Tạo {len(dot['variants'])} ảnh thiết kế, MỖI MẪU 1 ẢNH, đều dựa trên ảnh mẫu gốc.",
        f"Lưu tất cả vào thư mục {folder}/{KET_QUA}, đặt tên ĐÚNG như ghi ở từng mẫu.",
        "",
    ]
    for v in dot["variants"]:
        lines += [f"MẪU {v['so']} → lưu tên {v['file']}", f"   {v['prompt']}", ""]
    lines.append("Làm xong tất cả thì đổi tên phiếu này, thêm chữ XONG_ vào đầu tên file.")
    name = f"{dot['id']}_thiet_ke.txt"
    store.write_text([pl.VIEC, name], "\n".join(lines))
    return name


def results(store, dot):
    """Ảnh Muse đã trả về: [{file, variant | None}]"""
    files = [f["name"] for f in store.list([pl.THIET_KE, dot["id"], KET_QUA], folders=False)
             if f["name"].lower().endswith(pl.IMG_EXT)]
    by_file = {os.path.splitext(v["file"])[0]: v for v in dot["variants"]}
    out = [{"file": f, "variant": by_file.get(os.path.splitext(f)[0])} for f in files]
    return sorted(out, key=lambda r: (r["variant"] is None, r["file"]))


def refresh(store, dot):
    """Cập nhật trạng thái theo số ảnh đã có. Trả về True nếu có thay đổi."""
    n = len(results(store, dot))
    st = "da_chon" if dot.get("chosen") else ("cho_chon" if n else "cho_muse")
    if n != dot.get("n_kq") or st != dot["status"]:
        dot["n_kq"], dot["status"] = n, st
        save_dot(store, dot)
        return True
    return False


def check_all(store, log):
    for dot_id, s in load_index(store).items():
        if s.get("status") == "cho_muse":
            dot = load_dot(store, dot_id)
            if dot and refresh(store, dot) and dot["status"] == "cho_chon":
                log(f"[{dot_id}] Muse đã trả {dot['n_kq']} mẫu thiết kế, chờ anh chọn")


def suggest_codes(store, n):
    """Gợi ý n mã test liên tiếp dạng T<ngày tháng>-<số>, không trùng mã đã có."""
    existing = set(pl.load_index(store))
    day = dt.datetime.now().strftime("%d%m")
    out, k = [], 1
    while len(out) < n:
        c = f"T{day}-{k:02d}"
        if c not in existing:
            out.append(c)
        k += 1
    return out


def ra_ma(store, dot, picks, phoi, n_video=1, audio="auto"):
    """picks: [(file ảnh, mã, màu)]. Tạo mỗi ảnh thành 1 mã test + phiếu tạo video cho Muse."""
    made, errors = [], []
    for fname, code, color in picks:
        data_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache", "_tk")
        os.makedirs(data_path, exist_ok=True)
        local = os.path.join(data_path, fname)
        store.download([pl.THIET_KE, dot["id"], KET_QUA, fname], local)
        with open(local, "rb") as f:
            data = f.read()
        v = next((r["variant"] for r in results(store, dot) if r["file"] == fname), None)
        info = dot.get("info", "")
        if v:
            info += "\nĐiểm thiết kế mới: " + "; ".join(p["mo_ta"] for p in v.get("thay_doi", [])) if v.get("thay_doi") \
                else "\nĐiểm thiết kế mới: " + v.get("mo_ta", "")
        col = color or dot.get("color") or "Mẫu"
        try:
            ma = pl.create_ma(store, code, [col], n_video, info.strip(), phoi, {col: (fname, data)}, audio,
                              loai=pl.TEST, extra={"tu_dot": dot["id"], "tu_anh": fname})
        except ValueError as e:
            errors.append(f"{fname}: {e}")
            continue
        dot.setdefault("chosen", {})[fname] = ma["code"]
        made.append(ma["code"])
    if made:
        dot["status"] = "da_chon"
        save_dot(store, dot)
    return made, errors
