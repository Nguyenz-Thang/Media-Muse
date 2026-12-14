"""Quy trình công việc: tạo mã -> phiếu việc cho Muse -> dựng video -> content -> duyệt."""
import datetime as dt
import json
import os
import random
import threading

from . import ai, editor
from .thai import code_slug, color_th, slug

TAI, TEST, THIET_KE = "TAI", "TEST", "THIET_KE"
LOAI_TEN = {"TAI": "mã tái", "TEST": "mã test"}
KHO_PHOI, KHO_PROMPT, KHO_NHAC, VIEC = "_Kho_Phoi", "_Kho_Prompt", "_Kho_Nhac", "_Viec_cho_Muse"
GOC, PHOI, THO, FINAL = "01_Anh_goc", "02_Anh_thay_phoi", "03_Video_tho", "04_Video_final"
INDEX = "_index.json"
LEN_CAMP = "_Danh_sach_len_camp.csv"
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".webm")
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")
AUDIO_EXT = (".mp3", ".m4a", ".wav", ".aac")

STATUS = {
    "cho_muse": "Chờ Muse làm",
    "dang_dung": "Đang dựng",
    "cho_duyet": "Chờ duyệt",
    "da_duyet": "Đã duyệt – chờ lên camp",
    "loi": "Lỗi",
}

DEFAULT_PROMPTS = {
    "prompt_thay_phoi.txt": (
        "Thay chiếc áo trong ảnh phôi bằng chiếc áo ở ảnh mẫu. GIỮ NGUYÊN 100% chất vải, họa tiết, "
        "màu sắc, cổ áo, cúc, tay áo của áo mẫu. Giữ nguyên khuôn mặt, dáng người, bối cảnh, ánh sáng của phôi. "
        "Ảnh dọc 9:16, chân thực như ảnh chụp thật."
    ),
    "prompt_video.txt": (
        "Video dọc 9:16, dài 8-10 giây. Người mẫu đứng trong shop thời trang, mỉm cười nhẹ, "
        "chậm rãi xoay người khoe áo, đưa tay chạm vào vải để thấy chất liệu, camera từ từ tiến lại gần "
        "phần cổ và họa tiết. Ánh sáng tự nhiên, chân thực. Có giọng nữ tiếng Thái nói nhẹ nhàng giới thiệu áo, "
        "nhạc nền nhẹ."
    ),
    "content_mau.txt": "(Dán vào đây vài content tiếng Thái đã ra đơn tốt, mỗi bài cách nhau một dòng ===)\n",
}


# ---------- tiện ích ----------
def now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def init_structure(store):
    for p in ([TAI], [TEST], [THIET_KE], [KHO_PHOI], [KHO_PROMPT], [KHO_NHAC], [VIEC]):
        store.ensure(p)
    for name, text in DEFAULT_PROMPTS.items():
        if store.read_text([KHO_PROMPT, name]) is None:
            store.write_text([KHO_PROMPT, name], text)


def load_index(store):
    return json.loads(store.read_text([INDEX], "{}") or "{}")


def base(ma):
    """Thư mục của mã: ["TAI", code] hoặc ["TEST", code]."""
    return [ma.get("loai", TAI), ma["code"]]


def load_ma(store, code):
    loai = (load_index(store).get(code) or {}).get("loai")
    for l in ([loai] if loai else []) + [TAI, TEST]:
        t = store.read_text([l, code, "ma.json"])
        if t:
            return json.loads(t)
    return None


_LOCK = threading.Lock()


def save_ma(store, ma):
    with _LOCK:
        _save_ma(store, ma)


def _save_ma(store, ma):
    ma["updated"] = now()
    store.write_text(base(ma) + ["ma.json"], json.dumps(ma, ensure_ascii=False, indent=2))
    idx = load_index(store)
    idx[ma["code"]] = {k: ma.get(k) for k in ("code", "loai", "status", "created", "updated", "n_video",
                                              "n_tho", "n_final", "error")}
    idx[ma["code"]]["colors"] = [c["vi"] for c in ma["colors"]]
    store.write_text([INDEX], json.dumps(idx, ensure_ascii=False, indent=2))


def color_of(filename, colors):
    """'Xanh_duong__2.mp4' -> màu 'Xanh dương' (so khớp theo tên không dấu)."""
    head = os.path.splitext(filename)[0].split("__")[0].lower()
    for c in colors:
        if slug(c["vi"]).lower() == head:
            return c
    return None


# ---------- tạo mã & phiếu việc ----------
def create_ma(store, code, colors, n_video, info, phoi, images, audio="auto", loai=TAI, extra=None):
    """colors: list tên màu (màu đầu tiên = màu chính). images: {tên màu: (tên file, bytes)}."""
    code = code_slug(code)
    if not code:
        raise ValueError("Mã không hợp lệ")
    if load_ma(store, code):
        raise ValueError(f"Mã {code} đã có rồi")
    for sub in (GOC, PHOI, THO, FINAL):
        store.ensure([loai, code, sub])
    cols = []
    for i, vi in enumerate(colors):
        c = {"vi": vi, "th": color_th(vi), "slug": slug(vi), "main": i == 0, "image": None}
        if vi in images:
            fname, data = images[vi]
            ext = os.path.splitext(fname)[1].lower() or ".jpg"
            c["image"] = c["slug"] + ext
            store.upload_bytes(data, [loai, code, GOC], c["image"])
        cols.append(c)
    ma = {"code": code, "loai": loai, "colors": cols, "n_video": int(n_video), "info": info,
          "phoi": phoi, "audio": audio, "status": "cho_muse", "created": now(),
          "n_tho": 0, "n_final": 0, "finals": [], "approved": [], "contents": []}
    ma.update(extra or {})
    ma["ticket"] = write_ticket(store, ma)
    save_ma(store, ma)
    return ma


def write_ticket(store, ma):
    root = store.root_name
    main = next(c for c in ma["colors"] if c["main"])
    others = [c for c in ma["colors"] if not c["main"]]
    p_phoi = store.read_text([KHO_PROMPT, "prompt_thay_phoi.txt"], DEFAULT_PROMPTS["prompt_thay_phoi.txt"])
    p_video = store.read_text([KHO_PROMPT, "prompt_video.txt"], DEFAULT_PROMPTS["prompt_video.txt"])
    # Mỗi video final dùng 1 clip màu chính khác nhau (nếu đủ), màu phụ chỉ cần 1 clip
    n_main = ma["n_video"] if not others else min(ma["n_video"], max(2, -(-ma["n_video"] // 2)))
    base = f"{root}/{ma['loai']}/{ma['code']}"
    lines = [
        f"PHIẾU VIỆC – MÃ {ma['code']} ({LOAI_TEN[ma['loai']]}) – tạo lúc {ma['created']}",
        "",
        f"Thư mục làm việc: {base}",
        "",
        "BƯỚC 1 – Ảnh áo các màu nằm trong thư mục " + f"{base}/{GOC}:",
    ]
    for c in ma["colors"]:
        lines.append(f"   - {c['image'] or '(chưa có ảnh)'}  → màu {c['vi']}" + ("  (MÀU CHÍNH)" if c["main"] else ""))
    if ma["phoi"]:
        lines += ["", f"BƯỚC 2 – Thay áo vào các phôi trong thư mục {root}/{KHO_PHOI}: " + ", ".join(ma["phoi"]),
                  f"   Với mỗi màu × mỗi phôi, thay áo theo yêu cầu: {p_phoi}",
                  f"   Lưu ảnh vào {base}/{PHOI}, đặt tên: <Màu>__<tên phôi>.jpg (ví dụ {main['slug']}__phoi1.jpg)"]
    else:
        lines += ["", "BƯỚC 2 – Không cần thay phôi, dùng luôn ảnh ở bước 1."]
    lines += [
        "",
        "BƯỚC 3 – Tạo video từ các ảnh trên với prompt sau:",
        f"   {p_video}",
        f"   Số lượng: màu chính ({main['vi']}) {n_main} video, mỗi màu còn lại 1 video.",
        f"   Lưu video vào {base}/{THO}, đặt tên ĐÚNG mẫu <Màu>__<số>.mp4, ví dụ:",
        "   " + ", ".join(f"{main['slug']}__{i+1}.mp4" for i in range(n_main))
        + "".join(f", {c['slug']}__1.mp4" for c in others),
        "",
        f"BƯỚC 4 – Làm xong thì đổi tên phiếu này, thêm chữ XONG_ vào đầu tên file.",
    ]
    name = f"{ma['code']}_{dt.datetime.now().strftime('%Y%m%d-%H%M')}.txt"
    store.write_text([VIEC, name], "\n".join(lines))
    return name


def muse_command(store):
    return ("Đọc tất cả phiếu việc (file .txt chưa có chữ XONG_ ở đầu tên) trong thư mục "
            f"{store.root_name}/{VIEC} trên Google Drive và làm lần lượt theo đúng hướng dẫn trong từng phiếu. "
            "Lưu kết quả đúng thư mục, đúng tên file như phiếu yêu cầu.")


def ticket_done(store, ma):
    names = {f["name"] for f in store.list([VIEC], folders=False)}
    return ("XONG_" + ma.get("ticket", "")) in names


# ---------- dựng video ----------
def scan(store, ma):
    vids = [f for f in store.list(base(ma) + [THO], folders=False) if f["name"].lower().endswith(VIDEO_EXT)]
    by = {c["slug"]: [] for c in ma["colors"]}
    unknown = []
    for f in vids:
        c = color_of(f["name"], ma["colors"])
        (by[c["slug"]] if c else unknown).append(f["name"])
    return by, unknown


def ready(store, ma):
    """Đủ điều kiện tự dựng: phiếu đã XONG, hoặc màu nào cũng có ít nhất 1 video."""
    by, _ = scan(store, ma)
    return ticket_done(store, ma) or all(by.values())


def process_ma(store, cfg, code, cache_dir, log, force=False):
    ma = load_ma(store, code)
    ff = cfg.get("ffmpeg") or "ffmpeg"
    by, unknown = scan(store, ma)
    ma["n_tho"] = sum(len(v) for v in by.values()) + len(unknown)
    for u in unknown:
        log(f"[{code}] Bỏ qua {u}: tên file không khớp màu nào (cần dạng <Màu>__<số>.mp4)")
    main = next(c for c in ma["colors"] if c["main"])
    if not by[main["slug"]]:
        if unknown:  # tên file không theo mẫu -> coi như màu chính
            by[main["slug"]] = unknown
        else:
            log(f"[{code}] Chưa có video màu chính, chưa dựng được")
            save_ma(store, ma)
            return False
    if ma.get("finals") and not force:
        return False

    ma["status"], ma["error"] = "dang_dung", None
    save_ma(store, ma)
    try:
        work = os.path.join(cache_dir, code)
        os.makedirs(work, exist_ok=True)

        def get(sub, name):
            dest = os.path.join(work, name)
            if not os.path.exists(dest):
                store.download(base(ma) + [sub, name], dest)
            return dest

        clips = {}
        for s, names in by.items():
            clips[s] = []
            for n in names:
                p = get(THO, n)
                d, has_a = editor.probe(ff, p)
                clips[s].append({"path": p, "dur": d, "audio": has_a})
        hook = get(GOC, main["image"]) if main.get("image") and store.exists(base(ma) + [GOC, main["image"]]) else None

        music = [f["name"] for f in store.list([KHO_NHAC], folders=False) if f["name"].lower().endswith(AUDIO_EXT)]
        mdir = os.path.join(cache_dir, "_nhac")
        os.makedirs(mdir, exist_ok=True)

        others = [c for c in ma["colors"] if not c["main"] and clips.get(c["slug"])]
        n_colors = 1 + len(others)
        finals = []
        for v in range(ma["n_video"]):
            mc = clips[main["slug"]][v % len(clips[main["slug"]])]
            segs = []
            if hook and v % 2 == 1:
                segs.append({"image": hook, "dur": 1.6, "zoom": True})
            segs.append({"src": mc["path"], "start": 0, "end": min(mc["dur"], 7.5),
                         "label": main["th"] if n_colors > 1 else None})
            order = others[v % len(others):] + others[:v % len(others)] if others else []
            for c in order:
                oc = clips[c["slug"]][v % len(clips[c["slug"]])]
                st = max(0.0, oc["dur"] / 2 - 0.9)
                segs.append({"src": oc["path"], "start": st, "end": min(oc["dur"], st + 1.8), "label": c["th"]})
            icon, text = editor.STICKERS[v % len(editor.STICKERS)]
            mode = ma.get("audio", "auto")
            if mode == "auto":
                mode = "goc" if mc["audio"] else "nhac"
            audio = {}
            if mode == "goc" and mc["audio"]:
                audio = {"mode": "goc", "src": mc["path"]}
            elif music:
                mname = random.choice(music)
                mp = os.path.join(mdir, mname)
                if not os.path.exists(mp):
                    store.download([KHO_NHAC, mname], mp)
                audio = {"mode": "nhac", "bgm": mp}
            spec = {"segments": segs, "transition": editor.TRANSITIONS[v % len(editor.TRANSITIONS)],
                    "trans_dur": 0.4, "badge": f"มี {n_colors} สี" if n_colors > 1 else None,
                    "sticker": {"icon": icon, "text": text, "to": 4} if ma.get("loai", TAI) == TAI else None,
                    "audio": audio}
            out = os.path.join(work, f"{code}_v{v+1}.mp4")
            log(f"[{code}] Đang dựng video {v+1}/{ma['n_video']}...")
            editor.render(spec, out, ff)
            store.upload(out, base(ma) + [FINAL])
            finals.append(os.path.basename(out))
        ma["finals"] = finals
        ma["n_final"] = len(finals)

        if ai.has_key(cfg.get("anthropic_api_key")) and (force or not ma.get("contents")):
            log(f"[{code}] Đang viết content tiếng Thái...")
            ex = store.read_text([KHO_PROMPT, "content_mau.txt"], "")
            ex = "" if ex.startswith("(Dán vào đây") else ex
            try:
                ma["contents"] = ai.write_contents(cfg.get("anthropic_api_key"), ma["info"],
                                                   [c["th"] for c in ma["colors"]], ma["n_video"], ex)
                save_content(store, ma)
            except Exception as e:  # noqa: BLE001 – video vẫn dùng được, chỉ thiếu content
                log(f"[{code}] Không viết được content: {e}")
        ma["status"] = "cho_duyet"
        log(f"[{code}] Xong: {len(finals)} video đã lên Drive, chờ anh duyệt")
        return True
    except Exception as e:  # noqa: BLE001 – ghi lỗi để hiện trên web
        ma["status"], ma["error"] = "loi", str(e)[:500]
        log(f"[{code}] LỖI: {e}")
        return False
    finally:
        save_ma(store, ma)


def save_content(store, ma):
    txt = "\n\n".join(f"--- Content {i+1} ---\n{c}" for i, c in enumerate(ma["contents"]))
    store.write_text(base(ma) + ["content.txt"], txt)


def check_all(store, cfg, cache_dir, log):
    """Quét các mã đang chờ Muse; mã nào đủ video thì tự dựng."""
    n = 0
    for code, s in load_index(store).items():
        if s.get("status") == "cho_muse":
            ma = load_ma(store, code)
            if ma and ready(store, ma):
                log(f"[{code}] Muse đã làm xong, bắt đầu dựng")
                n += process_ma(store, cfg, code, cache_dir, log)
    return n


# ---------- duyệt ----------
def approve(store, code, files, contents):
    ma = load_ma(store, code)
    ma["approved"] = files
    if contents:
        ma["contents"] = contents
        save_content(store, ma)
    ma["status"] = "da_duyet" if files else "cho_duyet"
    save_ma(store, ma)
    if files:
        link = store.link(base(ma) + [FINAL])
        old = store.read_text([LEN_CAMP], "") or "ngay,ma,loai,so_video,link_folder,video,content_1\n"
        rows = [r for r in old.splitlines() if not r.split(",")[1:2] == [code]]
        first = (ma["contents"][0] if ma["contents"] else "").replace('"', "'").replace("\n", " ")
        rows.append(f'{now()},{code},{ma["loai"]},{len(files)},{link},{"|".join(files)},"{first}"')
        store.write_text([LEN_CAMP], "\n".join(rows) + "\n")
    return ma
