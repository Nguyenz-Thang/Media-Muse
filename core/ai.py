"""AI viết content tiếng Thái và gợi ý thiết kế. Mặc định dùng OpenAI, có thể chọn Claude trong Cài đặt."""
import base64
import json

OPENAI_MODEL = "gpt-5.4-mini"
CLAUDE_MODEL = "claude-opus-5-5"

CONTENT_SYSTEM = """Bạn là copywriter quảng cáo Facebook cho shop áo nữ bán ở Thái Lan.
Khách hàng chính: phụ nữ Thái 35-55 tuổi, thích áo lịch sự, dễ mặc, che khuyết điểm, mặc đi làm, đi chùa, đi tiệc.
Viết bằng tiếng Thái tự nhiên như người Thái bán hàng online: ngắn gọn, có emoji vừa phải,
có câu mở đầu thu hút, nêu chất vải/kiểu dáng/màu/size, và lời kêu gọi nhắn tin đặt hàng.
Không bịa thông tin không có trong dữ liệu (giá, size, khuyến mãi) — nếu thiếu thì bỏ qua."""

IDEA_SYSTEM = """Bạn là nhà thiết kế áo nữ cho thị trường Thái Lan, khách 35-55 tuổi, thích áo lịch sự, nữ tính,
dễ mặc, che khuyết điểm. Nhiệm vụ: nhìn ảnh áo gốc và đề xuất các biến thể thiết kế MỚI LẠ nhưng dễ bán,
giữ nguyên chất vải và họa tiết của áo gốc, chỉ thay đổi chi tiết (cổ, cúc, tay áo, thêm họa tiết nhỏ, dáng...).
Ưu tiên các chi tiết đang win nếu được cung cấp, nhưng phối theo cách khác nhau. Viết bằng tiếng Việt."""

IDEA_SCHEMA = {
    "type": "object",
    "properties": {"y_tuong": {"type": "array", "items": {
        "type": "object",
        "properties": {"ten": {"type": "string"}, "mo_ta": {"type": "string"}},
        "required": ["ten", "mo_ta"], "additionalProperties": False}}},
    "required": ["y_tuong"], "additionalProperties": False,
}


def provider(cfg):
    return cfg.get("ai_provider") or "openai"


def has_key(cfg):
    import os
    if provider(cfg) == "openai":
        return bool(cfg.get("openai_api_key") or os.environ.get("OPENAI_API_KEY"))
    return bool(cfg.get("anthropic_api_key") or os.environ.get("ANTHROPIC_API_KEY"))


# ---------- gọi từng nhà cung cấp ----------
def _openai(cfg, system, user_content, schema=None):
    from openai import OpenAI
    client = OpenAI(api_key=cfg.get("openai_api_key") or None)
    kw = {}
    if schema:
        kw["text"] = {"format": {"type": "json_schema", "name": "ket_qua", "schema": schema, "strict": True}}
    resp = client.responses.create(model=cfg.get("openai_model") or OPENAI_MODEL, instructions=system,
                                   input=[{"role": "user", "content": user_content}], **kw)
    return resp.output_text


def _claude(cfg, system, user_content, schema=None):
    import anthropic
    client = anthropic.Anthropic(api_key=cfg.get("anthropic_api_key") or None)
    oc = {"effort": "low"}
    if schema:
        oc = {"effort": "medium", "format": {"type": "json_schema", "schema": schema}}
    resp = client.beta.messages.create(model=CLAUDE_MODEL, max_tokens=16000, system=system, output_config=oc,
                                       betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                                       messages=[{"role": "user", "content": user_content}])
    if resp.stop_reason == "refusal":
        raise RuntimeError("AI từ chối yêu cầu này")
    return "".join(b.text for b in resp.content if b.type == "text")


def _ask(cfg, system, text, image=None, schema=None):
    """image = (bytes, media_type) hoặc None."""
    if provider(cfg) == "openai":
        content = [{"type": "input_text", "text": text}]
        if image:
            b64 = base64.standard_b64encode(image[0]).decode()
            content.insert(0, {"type": "input_image", "image_url": f"data:{image[1]};base64,{b64}", "detail": "auto"})
        return _openai(cfg, system, content, schema)
    content = [{"type": "text", "text": text}]
    if image:
        content.insert(0, {"type": "image", "source": {"type": "base64", "media_type": image[1],
                                                       "data": base64.standard_b64encode(image[0]).decode()}})
    return _claude(cfg, system, content, schema)


# ---------- việc cụ thể ----------
def write_contents(cfg, info, colors, n=5, examples=""):
    """Trả về list n bài content tiếng Thái, mỗi bài một góc tiếp cận khác nhau."""
    prompt = (
        f"Thông tin mẫu áo:\n{info}\n\nCác màu: {', '.join(colors)}\n\n"
        + (f"Một số content đã ra đơn tốt (học theo giọng văn, KHÔNG chép lại):\n{examples}\n\n" if examples else "")
        + f"Hãy viết {n} bài content khác nhau (mỗi bài một góc: cảm xúc, chất liệu, dịp mặc, "
        "giải quyết nỗi lo dáng người, khan hiếm...). Mỗi bài 40-90 từ. "
        "Ngăn cách các bài bằng một dòng chỉ có ===. Chỉ trả về các bài content, không giải thích."
    )
    text = _ask(cfg, CONTENT_SYSTEM, prompt)
    return [p.strip() for p in text.split("===") if p.strip()][:n]


def suggest_designs(cfg, image_bytes, media_type, n, library="", extra=""):
    """AI xem ảnh áo gốc, trả về n ý tưởng: [{ten, mo_ta}]."""
    text = (f"Đề xuất đúng {n} biến thể thiết kế khác nhau cho chiếc áo trong ảnh.\n"
            "Mỗi biến thể: 'ten' là tên ngắn (≤6 từ), 'mo_ta' là mô tả cụ thể những gì thay đổi "
            "để AI vẽ ảnh làm theo được (1-2 câu, nói rõ vị trí, kiểu dáng, kích thước chi tiết).")
    if library:
        text += f"\n\nThư viện chi tiết của shop (dòng có ⭐ là chi tiết đang bán tốt):\n{library}"
    if extra:
        text += f"\n\nYêu cầu thêm: {extra}"
    data = json.loads(_ask(cfg, IDEA_SYSTEM, text, (image_bytes, media_type), IDEA_SCHEMA))
    return data["y_tuong"][:n]
