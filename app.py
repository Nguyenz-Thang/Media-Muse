"""Web điều phối công việc chạy ads áo nữ Thái Lan. Chạy: python app.py rồi mở http://127.0.0.1:5000"""
import collections
import datetime as dt
import json
import os
import queue
import threading
import time
import webbrowser

from flask import Flask, abort, flash, redirect, render_template, request, send_file, url_for

from core import ai
from core import design as ds
from core import pipeline as pl
from core.store import make_store
from core.thai import color_th

BASE = os.path.dirname(os.path.abspath(__file__))
CFG_FILE = os.path.join(BASE, "config.json")
CACHE = os.path.join(BASE, "cache")
DEFAULT_CFG = {"storage": "local", "drive_root": "ADS-AO-THAI", "local_root": "du_lieu_thu",
               "ai_provider": "openai", "openai_api_key": "", "openai_model": ai.OPENAI_MODEL,
               "anthropic_api_key": "", "ffmpeg": "ffmpeg", "auto": True, "auto_minutes": 5}

app = Flask(__name__)
app.secret_key = "ads-tool-local"
app.jinja_env.globals.update(STATUS=pl.STATUS, STATUS_TK=ds.STATUS_TK, LOAI_TEN=pl.LOAI_TEN)

LOG = collections.deque(maxlen=200)


@app.context_processor
def _chung():
    """Thông tin hiện ở thanh menu bên trái của mọi trang."""
    st = STATE.get("store")
    return {"he_thong": {"kho": ("Google Drive" if st and st.kind == "drive" else "Thư mục trên máy"),
                         "goc": st.root_name if st else "", "busy": STATE.get("busy"),
                         "auto": (STATE.get("cfg") or {}).get("auto"),
                         "ai": ai.has_key(STATE.get("cfg") or {}), "last": STATE.get("last_check")}}
JOBS = queue.Queue()
STATE = {"store": None, "cfg": None, "busy": None, "last_check": None}


def log(msg):
    LOG.appendleft(f"{dt.datetime.now():%H:%M:%S}  {msg}")
    print(msg, flush=True)


def load_cfg():
    cfg = dict(DEFAULT_CFG)
    if os.path.exists(CFG_FILE):
        cfg.update(json.load(open(CFG_FILE, encoding="utf-8")))
    return cfg


def store():
    if STATE["store"] is None:
        STATE["store"] = make_store(STATE["cfg"], BASE)
        pl.init_structure(STATE["store"])
    return STATE["store"]


# ---------- hàng đợi việc nền (dựng video lần lượt từng mã) ----------
def worker():
    while True:
        kind, arg = JOBS.get()
        STATE["busy"] = arg or "kiểm tra Drive"
        try:
            if kind == "check":
                STATE["last_check"] = dt.datetime.now().strftime("%H:%M")
                ds.check_all(store(), log)
                n = pl.check_all(store(), STATE["cfg"], CACHE, log)
                if arg:  # bấm tay thì báo kết quả
                    log(f"Kiểm tra xong, dựng {n} mã")
            elif kind == "process":
                pl.process_ma(store(), STATE["cfg"], arg, CACHE, log, force=True)
        except Exception as e:  # noqa: BLE001
            log(f"LỖI: {e}")
        finally:
            STATE["busy"] = None


def auto_loop():
    while True:
        cfg = STATE["cfg"]
        time.sleep(max(1, int(cfg.get("auto_minutes", 5))) * 60)
        if cfg.get("auto") and JOBS.empty() and not STATE["busy"]:
            JOBS.put(("check", None))


# ---------- trang ----------
@app.route("/")
def index():
    idx = pl.load_index(store())
    rows = sorted(idx.values(), key=lambda r: r.get("created") or "", reverse=True)
    dem = collections.Counter(r.get("status") for r in rows)
    return render_template("index.html", rows=rows, dem=dem, n_dot=len(ds.load_index(store())), log=list(LOG)[:40], state=STATE,
                           muse_cmd=pl.muse_command(store()), store=store())


@app.route("/kiem-tra", methods=["POST"])
def kiem_tra():
    JOBS.put(("check", "tay"))
    flash("Đã đưa vào hàng đợi: kiểm tra Drive và dựng các mã Muse đã làm xong")
    return redirect(url_for("index"))


@app.route("/tai/moi", methods=["GET", "POST"])
def tai_moi():
    phoi = [f["name"] for f in store().list([pl.KHO_PHOI], folders=False) if f["name"].lower().endswith(pl.IMG_EXT)]
    if request.method == "POST":
        f = request.form
        colors = [c.strip() for c in f.get("colors", "").split(",") if c.strip()]
        if not f.get("code") or not colors:
            flash("Cần nhập mã và ít nhất 1 màu")
            return redirect(url_for("tai_moi"))
        images = {}
        for i, c in enumerate(colors):
            up = request.files.get(f"img_{i}")
            if up and up.filename:
                images[c] = (up.filename, up.read())
        try:
            ma = pl.create_ma(store(), f["code"], colors, int(f.get("n_video") or 5), f.get("info", ""),
                              request.form.getlist("phoi"), images, f.get("audio", "auto"))
        except ValueError as e:
            flash(str(e))
            return redirect(url_for("tai_moi"))
        log(f"[{ma['code']}] Đã tạo mã và phiếu việc cho Muse")
        flash(f"Đã tạo mã {ma['code']}. Giờ mở Muse và gửi câu lệnh ở trang này.")
        return redirect(url_for("ma_view", code=ma["code"]))
    return render_template("tai_moi.html", phoi=phoi)


@app.route("/api/mau-thai")
def mau_thai():
    return {"th": [color_th(c.strip()) for c in request.args.get("q", "").split(",") if c.strip()]}


@app.route("/ma/<code>")
def ma_view(code):
    s = store()
    ma = pl.load_ma(s, code)
    if not ma:
        abort(404)
    by, unknown = pl.scan(s, ma)
    ticket = s.read_text([pl.VIEC, ma.get("ticket", "")]) or s.read_text([pl.VIEC, "XONG_" + ma.get("ticket", "")])
    return render_template("ma.html", ma=ma, by=by, unknown=unknown, ticket=ticket,
                           done=pl.ticket_done(s, ma), muse_cmd=pl.muse_command(s),
                           link=s.link([pl.TAI, code]), state=STATE)


@app.route("/ma/<code>/dung", methods=["POST"])
def ma_dung(code):
    JOBS.put(("process", code))
    flash(f"Đã đưa mã {code} vào hàng đợi dựng video (dựng lại từ đầu)")
    return redirect(url_for("ma_view", code=code))


@app.route("/ma/<code>/duyet", methods=["POST"])
def ma_duyet(code):
    contents = [c.strip() for c in request.form.getlist("content") if c.strip()]
    ma = pl.approve(store(), code, request.form.getlist("ok"), contents)
    flash(f"Đã lưu: duyệt {len(ma['approved'])} video" + (" và ghi vào danh sách lên camp" if ma["approved"] else ""))
    return redirect(url_for("ma_view", code=code))


@app.route("/media/<path:p>")
def media(p):
    """Xem ảnh/video trên Drive ngay trong web (tải về bộ nhớ đệm trước)."""
    parts = p.split("/")
    if ".." in parts:
        abort(400)
    local = os.path.join(CACHE, "_xem", *parts)
    if not os.path.exists(local) or request.args.get("moi"):
        os.makedirs(os.path.dirname(local), exist_ok=True)
        try:
            store().download(parts, local)
        except FileNotFoundError:
            abort(404)
        except Exception as e:  # noqa: BLE001
            log(f"Không tải được {'/'.join(parts)} từ Drive: {e}")
            abort(502)
    return send_file(local, conditional=True, max_age=0)


@app.route("/kho", methods=["GET", "POST"])
def kho():
    s = store()
    if request.method == "POST":
        for key, folder in (("phoi", pl.KHO_PHOI), ("nhac", pl.KHO_NHAC)):
            for up in request.files.getlist(key):
                if up and up.filename:
                    s.upload_bytes(up.read(), [folder], os.path.basename(up.filename))
        for name in pl.DEFAULT_PROMPTS:
            if name in request.form:
                s.write_text([pl.KHO_PROMPT, name], request.form[name])
        flash("Đã lưu kho")
        return redirect(url_for("kho"))
    phoi = [f["name"] for f in s.list([pl.KHO_PHOI], folders=False) if f["name"].lower().endswith(pl.IMG_EXT)]
    nhac = [f["name"] for f in s.list([pl.KHO_NHAC], folders=False) if f["name"].lower().endswith(pl.AUDIO_EXT)]
    prompts = {n: s.read_text([pl.KHO_PROMPT, n], "") for n in pl.DEFAULT_PROMPTS}
    return render_template("kho.html", phoi=phoi, nhac=nhac, prompts=prompts)


@app.route("/cai-dat", methods=["GET", "POST"])
def cai_dat():
    cfg = STATE["cfg"]
    if request.method == "POST":
        f = request.form
        old_storage = (cfg["storage"], cfg["drive_root"])
        cfg.update({"storage": f.get("storage", "local"), "drive_root": f.get("drive_root") or "ADS-AO-THAI",
                    "ffmpeg": f.get("ffmpeg") or "ffmpeg", "auto": f.get("auto") == "on",
                    "auto_minutes": int(f.get("auto_minutes") or 5)})
        cfg["ai_provider"] = f.get("ai_provider") or "openai"
        cfg["openai_model"] = f.get("openai_model", "").strip() or ai.OPENAI_MODEL
        for k in ("openai_api_key", "anthropic_api_key"):
            v = f.get(k, "").strip()
            if v and not v.startswith("••"):
                cfg[k] = v
        json.dump(cfg, open(CFG_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        if (cfg["storage"], cfg["drive_root"]) != old_storage:
            STATE["store"] = None
            try:
                store()
                flash("Đã kết nối nơi lưu trữ mới")
            except Exception as e:  # noqa: BLE001
                cfg["storage"] = "local"
                STATE["store"] = None
                flash(f"Không kết nối được Google Drive: {e}")
                return redirect(url_for("cai_dat"))
        flash("Đã lưu cài đặt")
        return redirect(url_for("cai_dat"))
    mask = lambda k: ("••••" + cfg[k][-4:]) if cfg.get(k) else ""  # noqa: E731
    return render_template("cai_dat.html", cfg=cfg, masked=mask("anthropic_api_key"), masked_oa=mask("openai_api_key"),
                           has_cred=os.path.exists(os.path.join(BASE, "credentials.json")))


# ---------- thiết kế mã test ----------
@app.route("/test")
def test_home():
    s = store()
    dots = sorted(ds.load_index(s).values(), key=lambda r: r.get("created") or "", reverse=True)
    mas = sorted([r for r in pl.load_index(s).values() if r.get("loai") == pl.TEST],
                 key=lambda r: r.get("created") or "", reverse=True)
    return render_template("test.html", dots=dots, mas=mas, muse_cmd=pl.muse_command(s))


@app.route("/test/thu-vien", methods=["GET", "POST"])
def thu_vien():
    s = store()
    if request.method == "POST":
        s.write_text([pl.KHO_PROMPT, ds.THU_VIEN], request.form.get("lib", ""))
        flash("Đã lưu thư viện chi tiết")
        return redirect(url_for("thu_vien"))
    text = ds.lib_text(s)
    return render_template("thu_vien.html", text=text, lib=ds.parse_lib(text))


@app.route("/test/dot/moi", methods=["GET", "POST"])
def dot_moi():
    s = store()
    text = ds.lib_text(s)
    lib = ds.parse_lib(text)
    has_ai = ai.has_key(STATE["cfg"])
    if request.method == "GET":
        return render_template("dot_moi.html", lib=lib, has_ai=has_ai, keep=ds.GIU_NGUYEN)
    f = request.form
    up = request.files.get("goc")
    if not up or not up.filename:
        flash("Cần tải lên ảnh áo mẫu gốc")
        return redirect(url_for("dot_moi"))
    img = (up.filename, up.read())
    n = max(1, min(40, int(f.get("n") or 12)))
    variants = []
    # 1) Ý tưởng anh tự gõ: mỗi dòng "tên: mô tả"
    for line in f.get("tu_y", "").splitlines():
        if line.strip():
            ten, _, mo_ta = line.partition(":")
            variants.append({"ten": ten.strip()[:60], "mo_ta": (mo_ta or ten).strip(), "nguon": "Anh"})
    con_lai = max(0, n - len(variants))
    nguon = f.get("nguon", "thu_vien")
    n_ai = con_lai if nguon == "ai" else (con_lai // 2 if nguon == "ca_hai" else 0)
    if n_ai and has_ai:
        try:
            mt = up.mimetype if up.mimetype in ("image/jpeg", "image/png", "image/webp", "image/gif") else "image/jpeg"
            for it in ai.suggest_designs(STATE["cfg"], img[1], mt, n_ai, text, f.get("extra", "")):
                variants.append({"ten": it["ten"], "mo_ta": it["mo_ta"], "nguon": "AI"})
        except Exception as e:  # noqa: BLE001
            flash(f"AI chưa gợi ý được ({e}), máy sẽ kết hợp từ thư viện thay thế")
    chosen = {g: f.getlist("ct_" + str(i)) for i, g in enumerate(lib)}
    for v in ds.combos(lib, chosen, n - len(variants), int(f.get("per") or 2)):
        v["nguon"] = "Thư viện"
        variants.append(v)
    if not variants:
        flash("Chưa có biến thể nào: hãy tích ít nhất 1 chi tiết, gõ ý tưởng, hoặc dùng AI gợi ý")
        return redirect(url_for("dot_moi"))
    dot = ds.create_dot(s, f.get("ten", "").strip(), img, f.getlist("keep"), variants,
                        f.get("extra", "").strip(), f.get("info", "").strip(), f.get("color", "").strip())
    log(f"[{dot['id']}] Tạo đợt thiết kế {len(variants)} mẫu, phiếu việc đã gửi vào {pl.VIEC}")
    flash(f"Đã tạo đợt thiết kế {len(variants)} mẫu. Giờ gửi câu lệnh cho Muse.")
    return redirect(url_for("dot_view", dot_id=dot["id"]))


@app.route("/test/dot/<dot_id>")
def dot_view(dot_id):
    s = store()
    dot = ds.load_dot(s, dot_id)
    if not dot:
        abort(404)
    ds.refresh(s, dot)
    res = ds.results(s, dot)
    todo = [r["file"] for r in res if r["file"] not in dot.get("chosen", {})]
    codes = dict(zip(todo, ds.suggest_codes(s, len(todo))))
    phoi = [f["name"] for f in s.list([pl.KHO_PHOI], folders=False) if f["name"].lower().endswith(pl.IMG_EXT)]
    ticket = s.read_text([pl.VIEC, dot["ticket"]]) or s.read_text([pl.VIEC, "XONG_" + dot["ticket"]])
    returned = {r["file"] for r in res}
    missing = [v for v in dot["variants"] if v["file"] not in returned]
    return render_template("dot.html", dot=dot, res=res, codes=codes, phoi=phoi, ticket=ticket,
                           missing=missing, muse_cmd=pl.muse_command(s))


@app.route("/test/dot/<dot_id>/ra-ma", methods=["POST"])
def dot_ra_ma(dot_id):
    s = store()
    dot = ds.load_dot(s, dot_id)
    f = request.form
    picks = [(fn, f.get("code_" + fn, "").strip(), f.get("color_" + fn, "").strip()) for fn in f.getlist("pick")]
    picks = [p for p in picks if p[1]]
    if not picks:
        flash("Chưa chọn mẫu nào (tích ô ở góc ảnh và điền mã)")
        return redirect(url_for("dot_view", dot_id=dot_id))
    phoi = f.getlist("phoi") if f.get("cach") == "phoi" else []
    made, errors = ds.ra_ma(s, dot, picks, phoi, int(f.get("n_video") or 1), f.get("audio", "auto"))
    for e in errors:
        flash("Không ra được mã – " + e)
    if not made:
        return redirect(url_for("dot_view", dot_id=dot_id))
    log(f"[{dot_id}] Ra {len(made)} mã test: {', '.join(made)}")
    flash(f"Đã ra {len(made)} mã test: {', '.join(made)}. Gửi câu lệnh cho Muse để tạo video.")
    return redirect(url_for("test_home"))


def find_ffmpeg(cfg_value):
    """Tìm ffmpeg kể cả khi vừa cài bằng winget mà PATH chưa cập nhật."""
    import glob
    import shutil
    if cfg_value and cfg_value != "ffmpeg":
        return cfg_value
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    la = os.environ.get("LOCALAPPDATA", "")
    cands = [os.path.join(la, "Microsoft", "WinGet", "Links", "ffmpeg.exe")]
    cands += glob.glob(os.path.join(la, "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "ffmpeg-*", "bin", "ffmpeg.exe"))
    for c in cands:
        if c and os.path.exists(c):
            return c
    log("CẢNH BÁO: không tìm thấy FFmpeg. Web vẫn chạy nhưng chưa dựng được video (xem HUONG_DAN.md mục Gặp lỗi)")
    return "ffmpeg"


def main():
    STATE["cfg"] = load_cfg()
    STATE["cfg"]["ffmpeg"] = find_ffmpeg(STATE["cfg"].get("ffmpeg"))
    os.makedirs(CACHE, exist_ok=True)
    import shutil
    shutil.rmtree(os.path.join(CACHE, "_xem"), ignore_errors=True)  # xóa ảnh xem trước cũ (có thể bị lỗi)
    store()
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=auto_loop, daemon=True).start()
    port = int(os.environ.get("PORT", 5000))
    if not os.environ.get("NO_BROWSER"):
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
