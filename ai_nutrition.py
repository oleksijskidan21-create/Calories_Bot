import base64
import json
import os
import re
import httpx
try:
    from database import estimate_macros_fallback
except ImportError:
    def estimate_macros_fallback(text: str) -> dict:
        return {
            "title": text.strip() or "Страва",
            "grams": 100,
            "calories": 120,
            "protein": 5.0,
            "fat": 4.0,
            "carbs": 15.0,
            "fiber": 1.0,
            "sugar": 2.0,
            "salt": 0.3,
            "advice": "Додано з базовою оцінкою (AI недоступний).",
        }

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

SYSTEM_PROMPT = (
    "Ти нутриціолог. Поверни ТІЛЬКИ валідний JSON без markdown: "
    '{"title":"...","grams":100,"calories":0,"protein":0,"fat":0,"carbs":0,"sugar":0,"sodium":0,"calcium":0,"magnesium":0,"advice":"коротка порада 1 речення"}'
)


def _extract_json(raw: str) -> dict | None:
    if not raw:
        return None
    cleaned = re.sub(r"```(?:json)?|```", "", raw, flags=re.IGNORECASE).strip()
    m = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    try:
        return json.loads(m.group(0) if m else cleaned)
    except Exception:
        return None


async def analyze_food_text_ai(text: str) -> dict:
    if not OPENAI_API_KEY:
        res = estimate_macros_fallback(text)
        res["advice"] = "Додайте овочі або білок для балансу раціону."
        return res
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
                json={
                    "model": OPENAI_MODEL,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": f"Оціни КБЖУ: {text}"},
                    ],
                },
            )
            content = r.json()["choices"][0]["message"]["content"]
            parsed = _extract_json(content)
            if parsed:
                return parsed
    except Exception:
        pass
    res = estimate_macros_fallback(text)
    res["advice"] = "Оцінено локально; перевірте КБЖУ за потреби."
    return res


async def analyze_food_photo_ai(image_bytes: bytes, caption: str = "") -> dict:
    if not OPENAI_API_KEY:
        res = estimate_macros_fallback(caption or "Страва з фото")
        res["advice"] = "Для точного розпізнавання фото додайте OPENAI_API_KEY у змінні середовища."
        return res
    b64 = base64.b64encode(image_bytes).decode("utf-8")
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            r = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
                json={
                    "model": OPENAI_MODEL,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": f"Визнач страву та КБЖУ по фото. Коментар: {caption}"},
                                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                            ],
                        },
                    ],
                },
            )
            content = r.json()["choices"][0]["message"]["content"]
            parsed = _extract_json(content)
            if parsed:
                return parsed
    except Exception:
        pass
    res = estimate_macros_fallback(caption or "Страва з фото")
    res["advice"] = "Не вдалося розпізнати фото через AI, додано приблизну оцінку."
    return res
