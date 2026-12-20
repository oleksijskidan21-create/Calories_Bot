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

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant").strip()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

SYSTEM_PROMPT = (
    "Ти нутриціолог. Поверни ТІЛЬКИ валідний JSON без markdown і пояснень: "
    '{"title":"...","grams":100,"calories":0,"protein":0,"fat":0,"carbs":0,"fiber":0,"sugar":0,"salt":0,"advice":"коротка порада 1 речення"}'
)

ACTIVITY_SYSTEM_PROMPT = (
    "Ти фітнес-тренер. Оціни спалені калорії для вказаної активності, тривалості та ваги людини. "
    'Поверни ТІЛЬКИ валідний JSON без markdown: {"title":"...","minutes":30,"kcal_burned":200}'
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


async def _call_gemini(parts: list[dict], system_prompt: str = SYSTEM_PROMPT, timeout: float = 25.0) -> dict | None:
    if not GEMINI_API_KEY:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                r = await client.post(url, json=payload)
                if r.status_code == 200:
                    data = r.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    return _extract_json(text)
                print(f"GEMINI HTTP {r.status_code}: {r.text[:300]}", flush=True)
                if r.status_code not in (500, 502, 503, 504):
                    return None
        except Exception as e:
            print(f"GEMINI ERROR (attempt {attempt + 1}):", repr(e), flush=True)
    return None


async def _call_groq_text(prompt: str, system_prompt: str = SYSTEM_PROMPT, timeout: float = 18.0) -> dict | None:
    if not GROQ_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
                json={
                    "model": GROQ_MODEL,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                },
            )
            if r.status_code != 200:
                print(f"GROQ HTTP {r.status_code}: {r.text[:300]}", flush=True)
                return None
            content = r.json()["choices"][0]["message"]["content"]
            return _extract_json(content)
    except Exception as e:
        print("GROQ ERROR:", repr(e), flush=True)
        return None


async def _call_openai(messages: list[dict], timeout: float = 20.0) -> dict | None:
    if not OPENAI_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(
                "https://api.openai.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
                json={
                    "model": OPENAI_MODEL,
                    "temperature": 0.2,
                    "messages": messages,
                },
            )
            if r.status_code != 200:
                print(f"OPENAI HTTP {r.status_code}: {r.text[:300]}", flush=True)
                return None
            content = r.json()["choices"][0]["message"]["content"]
            return _extract_json(content)
    except Exception as e:
        print("OPENAI ERROR:", repr(e), flush=True)
        return None


async def analyze_food_text_ai(text: str) -> dict:
    prompt = f"Оціни КБЖУ, клітковину (fiber), цукор (sugar) і сіль (salt) для: {text}"

    parsed = await _call_gemini([{"text": prompt}], SYSTEM_PROMPT, timeout=25.0)
    if parsed:
        parsed["_is_fallback"] = False
        return parsed

    parsed = await _call_groq_text(prompt, SYSTEM_PROMPT, timeout=18.0)
    if parsed:
        parsed["_is_fallback"] = False
        return parsed

    parsed = await _call_openai(
        [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
        timeout=15.0,
    )
    if parsed:
        parsed["_is_fallback"] = False
        return parsed

    res = estimate_macros_fallback(text)
    res["advice"] = "Оцінено локально; перевірте КБЖУ за потреби."
    res["_is_fallback"] = True
    return res


async def analyze_food_photo_ai(image_bytes: bytes, caption: str = "") -> dict:
    b64 = base64.b64encode(image_bytes).decode("utf-8")
    prompt = f"Визнач страву та КБЖУ, клітковину (fiber), цукор (sugar) і сіль (salt) по фото. Коментар: {caption}"

    parsed = await _call_gemini(
        [{"text": prompt}, {"inline_data": {"mime_type": "image/jpeg", "data": b64}}],
        SYSTEM_PROMPT,
        timeout=25.0,
    )
    if parsed:
        parsed["_is_fallback"] = False
        return parsed

    parsed = await _call_openai(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ],
            },
        ],
        timeout=25.0,
    )
    if parsed:
        parsed["_is_fallback"] = False
        return parsed

    res = estimate_macros_fallback(caption or "Страва з фото")
    res["advice"] = "Не вдалося розпізнати фото через AI, додано приблизну оцінку."
    res["_is_fallback"] = True
    return res


async def analyze_activity_ai(title: str, minutes: int = 30, weight_kg: float = 80.0) -> dict:
    prompt = f"Активність: {title}. Тривалість: {minutes} хв. Вага людини: {weight_kg} кг. Порахуй спалені ккал."

    parsed = await _call_gemini([{"text": prompt}], ACTIVITY_SYSTEM_PROMPT, timeout=18.0)
    if parsed and parsed.get("kcal_burned") is not None:
        return parsed

    parsed = await _call_groq_text(prompt, ACTIVITY_SYSTEM_PROMPT, timeout=15.0)
    if parsed and parsed.get("kcal_burned") is not None:
        return parsed

    tl = title.lower()
    met = 4.0
    if any(w in tl for w in ("біг", "run", "крос")):
        met = 8.5
    elif any(w in tl for w in ("зал", "силов", "тренуван", "gym", "занят")):
        met = 5.5
    elif any(w in tl for w in ("вело", "bike")):
        met = 6.5
    elif any(w in tl for w in ("плаван", "swim")):
        met = 7.0
    elif any(w in tl for w in ("йог", "yoga", "стретч")):
        met = 2.8
    elif any(w in tl for w in ("ходьб", "прогул", "walk")):
        met = 3.5

    kcal = round(met * weight_kg * (minutes / 60.0))
    return {"title": title.strip() or "Активність", "minutes": minutes, "kcal_burned": kcal}
