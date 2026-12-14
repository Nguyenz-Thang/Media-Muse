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


IDEA_SYSTEM = """Bạn là nhà thiết kế áo nữ cho thị trường Thái Lan, khách 35-55 tuổi, thích áo lịch sự, nữ tính,
dễ mặc, che khuyết điểm. Nhiệm vụ: nhìn ảnh áo gốc và đề xuất các biến thể thiết kế MỚI LẠ nhưng dễ bán,
giữ nguyên chất vải và họa tiết của áo gốc, chỉ thay đổi chi tiết (cổ, cúc, tay áo, thêm họa tiết nhỏ, dáng...).
Ưu tiên các chi tiết đang win nếu được cung cấp, nhưng phối theo cách khác nhau. Viết bằng tiếng Việt."""


def suggest_designs(api_key, image_bytes, media_type, n, library="", extra=""):
    """AI xem ảnh áo gốc, trả về n ý tưởng: [{ten, mo_ta}]."""
    import base64
    import json

    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    text = (f"Đề xuất đúng {n} biến thể thiết kế khác nhau cho chiếc áo trong ảnh.\n"
            "Mỗi biến thể: 'ten' là tên ngắn (≤6 từ), 'mo_ta' là mô tả cụ thể những gì thay đổi "
            "để AI vẽ ảnh làm theo được (1-2 câu, nói rõ vị trí, kiểu dáng, kích thước chi tiết).")
    if library:
        text += f"\n\nThư viện chi tiết của shop (dòng có ⭐ là chi tiết đang bán tốt):\n{library}"
    if extra:
        text += f"\n\nYêu cầu thêm: {extra}"
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=IDEA_SYSTEM,
        output_config={
            "effort": "medium",
            "format": {
                "type": "json_schema",
                "schema": {
                    "type": "object",
                    "properties": {"y_tuong": {"type": "array", "items": {
                        "type": "object",
                        "properties": {"ten": {"type": "string"}, "mo_ta": {"type": "string"}},
                        "required": ["ten", "mo_ta"], "additionalProperties": False}}},
                    "required": ["y_tuong"], "additionalProperties": False,
                },
            },
        },
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                         "data": base64.standard_b64encode(image_bytes).decode()}},
            {"type": "text", "text": text},
        ]}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("AI từ chối gợi ý cho ảnh này")
    data = json.loads(next(b.text for b in resp.content if b.type == "text"))
    return data["y_tuong"][:n]
