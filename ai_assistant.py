import base64
import json
import os
import re
import httpx

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
GROQ_TEXT_MODEL = os.getenv("GROQ_TEXT_MODEL", "llama-3.3-70b-versatile").strip()
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct").strip()


def _extract_json(raw: str) -> dict | None:
    if not raw:
        return None
    cleaned = re.sub(r"```(?:json)?|```", "", raw, flags=re.IGNORECASE).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    candidate = match.group(0) if match else cleaned
    try:
        return json.loads(candidate)
    except Exception:
        return None


async def _call_gemini_vision(image_bytes: bytes, mime_type: str = "image/jpeg") -> dict | None:
    if not GEMINI_API_KEY:
        return None
    prompt = (
        "Analyze this meal photo and estimate portion weight and nutrition per 100g. "
        "Return ONLY valid JSON with keys: "
        "name_uk (string), name_en (string), grams (number), "
        "calories_per_100g (number), protein_per_100g (number), fat_per_100g (number), carbs_per_100g (number), "
        "sugar_per_100g (number), salt_per_100g (number), calcium_per_100g (number), magnesium_per_100g (number)."
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": base64.b64encode(image_bytes).decode("utf-8"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {"temperature": 0.2},
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, json=payload)
        if resp.status_code != 200:
            return None
        data = resp.json()
        text = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        return _extract_json(text)


async def _call_groq_vision(image_bytes: bytes, mime_type: str = "image/jpeg") -> dict | None:
    if not GROQ_API_KEY:
        return None
    b64 = base64.b64encode(image_bytes).decode("utf-8")
    prompt = (
        "Analyze this meal photo and estimate portion weight and nutrition per 100g. "
        "Return ONLY valid JSON with keys: "
        "name_uk, name_en, grams, calories_per_100g, protein_per_100g, fat_per_100g, carbs_per_100g, "
        "sugar_per_100g, salt_per_100g, calcium_per_100g, magnesium_per_100g."
    )
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": GROQ_VISION_MODEL,
        "temperature": 0.2,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                ],
            }
        ],
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=payload)
        if resp.status_code != 200:
            return None
        data = resp.json()
        text = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        return _extract_json(text)


async def analyze_food_photo(image_bytes: bytes, mime_type: str = "image/jpeg") -> dict:
    parsed = await _call_gemini_vision(image_bytes, mime_type)
    provider = "Gemini"
    if not parsed:
        parsed = await _call_groq_vision(image_bytes, mime_type)
        provider = "Groq"

    if not parsed:
        return {
            "provider": "fallback",
            "name_uk": "Страва з фото",
            "name_en": "Meal from photo",
            "grams": 200.0,
            "per100": {
                "calories": 140.0,
                "protein": 11.0,
                "fat": 6.0,
                "carbs": 10.0,
                "sugar": 1.5,
                "salt": 0.4,
                "calcium": 25.0,
                "magnesium": 20.0,
            },
        }

    grams = float(parsed.get("grams") or 200.0)
    per100 = {
        "calories": float(parsed.get("calories_per_100g") or 140.0),
        "protein": float(parsed.get("protein_per_100g") or 10.0),
        "fat": float(parsed.get("fat_per_100g") or 5.0),
        "carbs": float(parsed.get("carbs_per_100g") or 12.0),
        "sugar": float(parsed.get("sugar_per_100g") or 1.0),
        "salt": float(parsed.get("salt_per_100g") or 0.3),
        "calcium": float(parsed.get("calcium_per_100g") or 20.0),
        "magnesium": float(parsed.get("magnesium_per_100g") or 18.0),
    }
    return {
        "provider": provider,
        "name_uk": str(parsed.get("name_uk") or "Страва з фото"),
        "name_en": str(parsed.get("name_en") or "Meal from photo"),
        "grams": max(10.0, grams),
        "per100": per100,
    }


async def parse_text_meal(user_text: str) -> dict | None:
    if not GROQ_API_KEY and not GEMINI_API_KEY:
        return None
    prompt = (
        f"Parse this food log text into nutrition per 100g and total grams: '{user_text}'. "
        "Return ONLY valid JSON with keys: name_uk, name_en, grams, calories_per_100g, "
        "protein_per_100g, fat_per_100g, carbs_per_100g, sugar_per_100g, salt_per_100g, calcium_per_100g, magnesium_per_100g."
    )
    if GROQ_API_KEY:
        headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
        payload = {
            "model": GROQ_TEXT_MODEL,
            "temperature": 0.1,
            "messages": [{"role": "user", "content": prompt}],
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=payload)
            if resp.status_code == 200:
                text = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "")
                parsed = _extract_json(text)
                if parsed:
                    return parsed

    if GEMINI_API_KEY:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
        payload = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.1}}
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code == 200:
                text = (
                    resp.json().get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                )
                return _extract_json(text)
    return None
