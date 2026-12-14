"""Viết content quảng cáo tiếng Thái bằng Claude."""
import os

import anthropic

MODEL = "claude-opus-5-5"

SYSTEM = """Bạn là copywriter quảng cáo Facebook cho shop áo nữ bán ở Thái Lan.
Khách hàng chính: phụ nữ Thái 35-55 tuổi, thích áo lịch sự, dễ mặc, che khuyết điểm, mặc đi làm, đi chùa, đi tiệc.
Viết bằng tiếng Thái tự nhiên như người Thái bán hàng online: ngắn gọn, có emoji vừa phải,
có câu mở đầu thu hút, nêu chất vải/kiểu dáng/màu/size, và lời kêu gọi nhắn tin đặt hàng.
Không bịa thông tin không có trong dữ liệu (giá, size, khuyến mãi) — nếu thiếu thì bỏ qua."""


def write_contents(api_key, info, colors, n=5, examples=""):
    """Trả về list n bài content tiếng Thái, mỗi bài một góc tiếp cận khác nhau."""
    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    prompt = (
        f"Thông tin mẫu áo:\n{info}\n\nCác màu: {', '.join(colors)}\n\n"
        + (f"Một số content đã ra đơn tốt (học theo giọng văn, KHÔNG chép lại):\n{examples}\n\n" if examples else "")
        + f"Hãy viết {n} bài content khác nhau (mỗi bài một góc: cảm xúc, chất liệu, dịp mặc, "
        "giải quyết nỗi lo dáng người, khan hiếm...). Mỗi bài 40-90 từ. "
        "Ngăn cách các bài bằng một dòng chỉ có ===. Chỉ trả về các bài content, không giải thích."
    )
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("AI từ chối viết content cho mã này")
    text = "".join(b.text for b in resp.content if b.type == "text")
    return [p.strip() for p in text.split("===") if p.strip()][:n]


def has_key(api_key):
    return bool(api_key or os.environ.get("ANTHROPIC_API_KEY"))
