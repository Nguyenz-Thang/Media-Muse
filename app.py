"""Web điều phối công việc chạy ads áo nữ Thái Lan. Chạy: python app.py rồi mở http://127.0.0.1:5000"""
import collections
import datetime as dt
import json
import os
import queue
import secrets
import threading
import time
import webbrowser

from flask import Flask, abort, flash, redirect, render_template, request, send_file, session, url_for
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

from core import ai
from core import design as ds
from core import pipeline as pl
from core.store import make_store
from core.thai import color_th

BASE = os.path.dirname(os.path.abspath(__file__))
# Nơi để config, key, token Google, cache. Trên server đặt DATA_DIR=/data để không mất khi cập nhật code.
DATA = os.path.abspath(os.environ.get("DATA_DIR") or BASE)
os.makedirs(DATA, exist_ok=True)
CFG_FILE = os.path.join(DATA, "config.json")
CACHE = os.path.join(DATA, "cache")
DEFAULT_CFG = {"storage": "local", "drive_root": "ADS-AO-THAI", "local_root": "du_lieu_thu",
               "ai_provider": "openai", "openai_api_key": "", "openai_model": ai.OPENAI_MODEL,
               "anthropic_api_key": "", "ffmpeg": "ffmpeg", "auto": True, "auto_minutes": 5}



def _secret_key():
    """Khóa ký phiên đăng nhập: tạo ngẫu nhiên 1 lần rồi giữ trong file."""
    f = os.path.join(DATA, ".secret_key")
    if not os.path.exists(f):
        with open(f, "w") as fh:
            fh.write(secrets.token_hex(32))
    return open(f).read().strip()


app = Flask(__name__)
app.secret_key = _secret_key()
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)  # chạy sau Caddy / Cloudflare
app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
                  PERMANENT_SESSION_LIFETIME=dt.timedelta(days=30), MAX_CONTENT_LENGTH=200 * 1024 * 1024)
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


def save_cfg():
    with open(CFG_FILE, "w", encoding="utf-8") as f:
        json.dump(STATE["cfg"], f, ensure_ascii=False, indent=2)


# ---------- đăng nhập (bắt buộc khi đưa lên tên miền) ----------
FAILS = collections.defaultdict(list)  # ip -> các lần sai mật khẩu


def has_password():
    return bool(os.environ.get("WEB_PASSWORD") or (STATE.get("cfg") or {}).get("web_password_hash"))


def check_password(pw):
    env = os.environ.get("WEB_PASSWORD")
    if env:
        return secrets.compare_digest(pw.encode(), env.encode())
    h = (STATE.get("cfg") or {}).get("web_password_hash")
    return bool(h) and check_password_hash(h, pw)


@app.before_request
def _bat_dang_nhap():
    if not has_password() or session.get("ok") or request.endpoint in ("dang_nhap", "static"):
        return None
    return redirect(url_for("dang_nhap", next=request.full_path.rstrip("?") if request.method == "GET" else "/"))


@app.route("/dang-nhap", methods=["GET", "POST"])
def dang_nhap():
    if not has_password():
        return redirect("/")
    err = None
    if request.method == "POST":
        ip, now = request.remote_addr or "?", time.time()
        FAILS[ip] = [t for t in FAILS[ip] if now - t < 600]
        if len(FAILS[ip]) >= 5:
            err = "Sai quá 5 lần. Đợi 10 phút rồi thử lại."
        elif check_password(request.form.get("password", "")):
            FAILS.pop(ip, None)
            session.clear()
            session["ok"] = True
            session.permanent = True
            nxt = request.args.get("next") or "/"
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else "/")
        else:
            FAILS[ip].append(now)
            err = "Sai mật khẩu"
    return render_template("dang_nhap.html", err=err)


@app.route("/dang-xuat")
def dang_xuat():
    session.clear()
    return redirect(url_for("dang_nhap"))


def store():
    if STATE["store"] is None:
        STATE["store"] = make_store(STATE["cfg"], DATA)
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
    w = request.args.get("w", type=int)
    if w and local.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        return send_file(thumb(local, min(max(w, 120), 1200)), conditional=True, max_age=86400)
    return send_file(local, conditional=True, max_age=0)


def thumb(local, w):
    """Ảnh thu nhỏ (JPEG) để trang tải nhanh: ảnh gốc 1-3MB -> khoảng 30-80KB."""
    from PIL import Image, ImageOps
    out = f"{local}.w{w}.jpg"
    if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(local):
        with Image.open(local) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((w, w * 3))
            tmp = f"{out}.{threading.get_ident()}.tmp"
            im.save(tmp, "JPEG", quality=82, optimize=True)
            os.replace(tmp, out)
    return out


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
        for name in ("credentials.json", "token.json"):  # tải file Google lên (dùng khi chạy trên server)
            up = request.files.get(name.split(".")[0])
            if up and up.filename:
                raw = up.read()
                try:
                    json.loads(raw)
                except ValueError:
                    flash(f"File {name} không hợp lệ")
                    return redirect(url_for("cai_dat"))
                with open(os.path.join(DATA, name), "wb") as fh:
                    fh.write(raw)
                STATE["store"] = None
                flash(f"Đã tải lên {name}")
        pw, pw2 = f.get("new_password", ""), f.get("new_password2", "")
        if pw or pw2:
            if pw != pw2:
                flash("Hai ô mật khẩu không giống nhau, chưa đổi mật khẩu")
            elif len(pw) < 8:
                flash("Mật khẩu cần ít nhất 8 ký tự, chưa đổi mật khẩu")
            else:
                cfg["web_password_hash"] = generate_password_hash(pw)
                session["ok"] = True
                flash("Đã đặt mật khẩu đăng nhập web")
        save_cfg()
        if (cfg["storage"], cfg["drive_root"]) != old_storage:
            STATE["store"] = None
            try:
                store()
                flash("Đã kết nối nơi lưu trữ mới")
            except Exception as e:  # noqa: BLE001
                cfg["storage"] = "local"
                STATE["store"] = None
                save_cfg()
                flash(f"Không kết nối được Google Drive: {e}")
                return redirect(url_for("cai_dat"))
        flash("Đã lưu cài đặt")
        return redirect(url_for("cai_dat"))
    mask = lambda k: ("••••" + cfg[k][-4:]) if cfg.get(k) else ""  # noqa: E731
    return render_template("cai_dat.html", cfg=cfg, masked=mask("anthropic_api_key"), masked_oa=mask("openai_api_key"),
                           has_cred=os.path.exists(os.path.join(DATA, "credentials.json")),
                           has_token=os.path.exists(os.path.join(DATA, "token.json")),
                           has_pw=has_password(), pw_env=bool(os.environ.get("WEB_PASSWORD")),
                           server=bool(os.environ.get("SERVER")))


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
    try:
        store()
    except Exception as e:  # noqa: BLE001  (vd. server chưa có token Google) -> tạm dùng thư mục, vào Cài đặt sửa
        log(f"Không kết nối được Google Drive: {e}. Tạm dùng thư mục trên máy.")
        STATE["cfg"]["storage"] = "local"
        STATE["store"] = None
        store()
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=auto_loop, daemon=True).start()
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", 5000))
    if host not in ("127.0.0.1", "localhost") and not has_password():
        raise SystemExit("Đang mở web ra ngoài (HOST=%s) mà chưa có mật khẩu. Đặt biến WEB_PASSWORD rồi chạy lại." % host)
    if not os.environ.get("NO_BROWSER") and not os.environ.get("SERVER"):
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    try:  # waitress: nhóm luồng cố định -> giữ được kết nối Drive, trang nhanh hơn
        from waitress import serve
    except ImportError:
        app.run(host=host, port=port, debug=False, threaded=True)
        return
    log(f"Web chạy tại http://{host}:{port} (dữ liệu: {DATA})")
    serve(app, host=host, port=port, threads=12, channel_timeout=300)


if __name__ == "__main__":
    main()
