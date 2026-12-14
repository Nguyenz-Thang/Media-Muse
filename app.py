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

from core import pipeline as pl
from core.store import make_store
from core.thai import color_th

BASE = os.path.dirname(os.path.abspath(__file__))
CFG_FILE = os.path.join(BASE, "config.json")
CACHE = os.path.join(BASE, "cache")
DEFAULT_CFG = {"storage": "local", "drive_root": "ADS-AO-THAI", "local_root": "du_lieu_thu",
               "anthropic_api_key": "", "ffmpeg": "ffmpeg", "auto": True, "auto_minutes": 5}

app = Flask(__name__)
app.secret_key = "ads-tool-local"
app.jinja_env.globals.update(STATUS=pl.STATUS)

LOG = collections.deque(maxlen=200)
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
    return render_template("index.html", rows=rows, log=list(LOG)[:40], state=STATE,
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
    if not os.path.exists(local):
        os.makedirs(os.path.dirname(local), exist_ok=True)
        if not store().exists(parts):
            abort(404)
        store().download(parts, local)
    return send_file(local, conditional=True)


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
        if f.get("anthropic_api_key", "").strip() and not f["anthropic_api_key"].startswith("••"):
            cfg["anthropic_api_key"] = f["anthropic_api_key"].strip()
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
    masked = ("••••" + cfg["anthropic_api_key"][-4:]) if cfg.get("anthropic_api_key") else ""
    return render_template("cai_dat.html", cfg=cfg, masked=masked,
                           has_cred=os.path.exists(os.path.join(BASE, "credentials.json")))


def main():
    STATE["cfg"] = load_cfg()
    os.makedirs(CACHE, exist_ok=True)
    store()
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=auto_loop, daemon=True).start()
    port = int(os.environ.get("PORT", 5000))
    if not os.environ.get("NO_BROWSER"):
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
