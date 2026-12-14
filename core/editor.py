"""Dựng video tự động bằng FFmpeg (thay cho các bước lặp lại trên CapCut)."""
import json
import os
import subprocess

from .thai import pill

W, H, FPS = 1080, 1920, 30
TRANSITIONS = ["fade", "smoothleft", "circleopen", "slideup", "dissolve", "wiperight", "fadeblack", "radial"]

# Icon + chữ dán góc trên (đổi luân phiên giữa các video)
STICKERS = [
    ("fire.png", "ขายดี"), ("star.png", "ของมันต้องมี"), ("truck.png", "ส่งฟรี"),
    ("sparkles.png", "ใส่สวยมาก"), ("gift.png", "ราคาพิเศษ"),
]


def probe(ffmpeg, path):
    """Trả về (thời lượng, có âm thanh không)."""
    folder, name = os.path.split(ffmpeg)
    ffprobe = os.path.join(folder, name.lower().replace("ffmpeg", "ffprobe")) if folder else "ffprobe"
    out = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration:stream=codec_type",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    return float(j["format"]["duration"]), any(s["codec_type"] == "audio" for s in j.get("streams", []))


def render(spec, out, ffmpeg="ffmpeg"):
    """spec = {
        segments: [{src, start, end, label} | {image, dur, zoom, label}],
        transition, trans_dur, badge, sticker: {icon, text, to},
        audio: {mode: 'goc'|'nhac', src, start, bgm}
    }"""
    segs, td = spec["segments"], spec.get("trans_dur", 0.4)
    trans = spec.get("transition", "fade")
    inputs, filters, durs = [], [], []

    for i, s in enumerate(segs):
        if "image" in s:
            d = s.get("dur", 2.0)
            inputs += ["-loop", "1", "-t", f"{d:.3f}", "-i", s["image"]]
            zoom = (f",scale={W*2}:-2,zoompan=z='min(zoom+0.0015,1.15)':d={int(d*FPS)}"
                    f":x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':s={W}x{H}:fps={FPS}") if s.get("zoom") else ""
        else:
            d = s["end"] - s["start"]
            inputs += ["-ss", f"{s['start']:.3f}", "-t", f"{d:.3f}", "-i", s["src"]]
            zoom = ""
        durs.append(d)
        filters.append(
            f"[{i}:v]split[a{i}][b{i}];"
            f"[a{i}]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2[bg{i}];"
            f"[b{i}]scale={W}:{H}:force_original_aspect_ratio=decrease[fg{i}];"
            f"[bg{i}][fg{i}]overlay=(W-w)/2:(H-h)/2{zoom},fps={FPS},format=yuv420p,setsar=1,settb=AVTB[s{i}]")

    last, offset, starts = "[s0]", 0.0, [0.0]
    for i in range(1, len(segs)):
        offset += durs[i - 1] - td
        starts.append(offset)
        filters.append(f"{last}[s{i}]xfade=transition={trans}:duration={td}:offset={offset:.3f}[x{i}]")
        last = f"[x{i}]"
    total = offset + durs[-1]

    idx = len(segs)

    def overlay(png, x, y, t0, t1):
        nonlocal last, idx
        inputs.extend(["-i", png])
        filters.append(f"{last}[{idx}:v]overlay={x}:{y}:enable='between(t,{t0:.2f},{t1:.2f})'[o{idx}]")
        last = f"[o{idx}]"
        idx += 1

    if spec.get("badge"):
        overlay(pill(spec["badge"], 72), "(W-w)/2", 140, 0, total)
    st = spec.get("sticker")
    if st:
        overlay(pill(st["text"], 56, bg=(255, 170, 0, 240), icon=st.get("icon")), 60, 300, 0, st.get("to", total))
    for i, s in enumerate(segs):
        if s.get("label"):
            overlay(pill(s["label"], 64, bg=(20, 20, 20, 190)), "(W-w)/2", H - 360,
                    starts[i] + td / 2, starts[i] + durs[i] - td / 2)

    a = spec.get("audio") or {}
    amap = []
    if a.get("mode") == "goc" and a.get("src"):
        inputs += ["-stream_loop", "-1", "-ss", f"{a.get('start', 0):.3f}", "-i", a["src"]]
        filters.append(f"[{idx}:a]atrim=0:{total:.2f},afade=t=out:st={max(total-0.6,0):.2f}:d=0.6[aout]")
        amap = ["-map", "[aout]"]
    elif a.get("bgm"):
        inputs += ["-stream_loop", "-1", "-i", a["bgm"]]
        filters.append(f"[{idx}:a]atrim=0:{total:.2f},afade=t=out:st={max(total-0.8,0):.2f}:d=0.8[aout]")
        amap = ["-map", "[aout]"]

    cmd = ([ffmpeg, "-y", "-hide_banner", "-loglevel", "error"] + inputs +
           ["-filter_complex", ";".join(filters), "-map", last] + amap +
           ["-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("FFmpeg lỗi: " + r.stderr[-800:])
    return total
