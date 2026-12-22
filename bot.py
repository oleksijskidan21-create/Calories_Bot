import asyncio
import base64
import json
import os
from datetime import date, datetime
from typing import Optional
import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand,
    BotCommandScopeDefault,
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    PreCheckoutQuery,
)
from database import (
    init_db,
    ensure_user,
    get_day_summary,
    get_user_metrics,
    get_user_profile,
    add_food_entry,
    add_water,
    bulk_delete_entries,
    set_user_pro,
    save_user_metrics,
    save_user_profile,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

GEMINI_MODELS = list(dict.fromkeys([
    m for m in [
        os.getenv("GEMINI_MODEL", "").strip(),
        "gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-2.0-flash-lite",
        "gemini-1.5-flash",
    ] if m
]))
GROQ_TEXT_MODEL = os.getenv("GROQ_TEXT_MODEL", "openai/gpt-oss-20b").strip()
GROQ_WHISPER_MODEL = os.getenv("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo").strip()
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct").strip()

STICKERS = {
    "welcome": "",
    "age": "",
    "height": "",
    "weight": "",
    "activity": "",
    "done": "",
}

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


class Onboarding(StatesGroup):
    gender = State()
    birth_year = State()
    height = State()
    weight = State()
    activity = State()


def make_color_bar(val: float, goal: float, length: int = 10) -> str:
    if goal <= 0:
        return "⬜" * length
    ratio = val / goal
    filled = int(round(min(1.0, max(0.0, ratio)) * length))
    if ratio > 1.05:
        char = "🟥"
    elif ratio >= 0.75:
        char = "🟩"
    else:
        char = "🟨"
    return (char * filled) + ("⬜" * (length - filled))


def calc_daily_norms(gender: str, age: int, height: float, weight: float, factor: float) -> dict:
    s = 5 if gender == "m" else -161
    bmr = 10 * weight + 6.25 * height - 5 * age + s
    tdee = bmr * factor
    kcal = round(max(1400, tdee - 500))
    protein = round(weight * 1.5)
    fat = round(weight * 0.65)
    carbs = round(max(50, (kcal - protein * 4 - fat * 9) / 4))
    return {"kcal": kcal, "protein": protein, "fat": fat, "carbs": carbs}


def _extract_json(raw: str) -> Optional[dict]:
    if not raw:
        return None
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        return json.loads(text)
    except Exception:
        import re
        m = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


async def transcribe_audio_groq(audio_bytes: bytes, filename: str = "voice.ogg", mime_type: str = "audio/ogg") -> Optional[str]:
    if not GROQ_API_KEY:
        return None
    url = "https://api.groq.com/openai/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}"}
    files = {"file": (filename, audio_bytes, mime_type)}
    data = {"model": GROQ_WHISPER_MODEL, "language": "uk"}
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, headers=headers, files=files, data=data)
            if resp.status_code == 200:
                text = (resp.json().get("text") or "").strip()
                if text:
                    print(f"[groq-whisper] Transcribed: {text}")
                    return text
            print(f"[groq-whisper] Error {resp.status_code}: {resp.text[:250]}")
    except Exception as e:
        print(f"[groq-whisper] Exception: {e}")
    return None


async def parse_food_items_groq(text: str) -> Optional[dict]:
    if not GROQ_API_KEY or not text.strip():
        return None
    prompt = (
        "Ти дієтолог. Розбий повідомлення користувача про їжу на ОКРЕМІ продукти/страви. "
        "Якщо вагу продукту вказано — використовуй саме її. Якщо ні — оціни стандартну порцію. "
        "Поверни ЛИШЕ валідний JSON без markdown у форматі: "
        '{"transcript": "...", "items": [{"title": "Назва", "grams": число, "calories": число, '
        '"protein": число, "carbs": число, "fat": число, "fiber": число, "sugar": число, "salt": число}]}. '
        f"Повідомлення: {text}"
    )
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": GROQ_TEXT_MODEL,
        "temperature": 0.2,
        "messages": [{"role": "user", "content": prompt}],
    }
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=payload)
            if resp.status_code == 200:
                raw = resp.json()["choices"][0]["message"]["content"]
                data = _extract_json(raw)
                if isinstance(data, dict) and isinstance(data.get("items"), list) and data["items"]:
                    return data
            print(f"[groq-text] Error {resp.status_code}: {resp.text[:250]}")
    except Exception as e:
        print(f"[groq-text] Exception: {e}")
    return None


async def analyze_photo_groq(image_bytes: bytes, mime_type: str = "image/jpeg", caption: str = "") -> Optional[dict]:
    if not GROQ_API_KEY:
        return None
    b64 = base64.b64encode(image_bytes).decode("utf-8")
    prompt = (
        "Проаналізуй фото їжі та розбий на ОКРЕМІ продукти/страви. "
        f"Коментар користувача: {caption}. "
        "Поверни ЛИШЕ валідний JSON без markdown: "
        '{"items": [{"title": "Назва", "grams": число, "calories": число, '
        '"protein": число, "carbs": число, "fat": число, "fiber": число, "sugar": число, "salt": число}]}.'
    )
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": GROQ_VISION_MODEL,
        "temperature": 0.2,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
            ],
        }],
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=payload)
            if resp.status_code == 200:
                raw = resp.json()["choices"][0]["message"]["content"]
                data = _extract_json(raw)
                if isinstance(data, dict) and isinstance(data.get("items"), list) and data["items"]:
                    return data
            print(f"[groq-vision] Error {resp.status_code}: {resp.text[:250]}")
    except Exception as e:
        print(f"[groq-vision] Exception: {e}")
    return None


async def parse_food_items_ai(
    text: str = "",
    audio_bytes: Optional[bytes] = None,
    image_bytes: Optional[bytes] = None,
    mime_type: str = "audio/ogg",
    caption: str = "",
) -> tuple[Optional[dict], str]:
    """Повертає (parsed_dict, error_reason). Спочатку Gemini, потім Groq Whisper/Vision/Text."""
    errors = []

    # 1. Спроба через Gemini
    if GEMINI_API_KEY:
        if image_bytes:
            prompt = (
                "Ти дієтолог. Проаналізуй фото їжі та розбий на ОКРЕМІ продукти/страви. "
                f"Коментар: {caption}. "
                "Поверни ЛИШЕ валідний JSON без markdown: "
                '{"items": [{"title": "Назва", "grams": число, "calories": число, '
                '"protein": число, "carbs": число, "fat": число, "fiber": число, "sugar": число, "salt": число}]}.'
            )
            parts = [
                {"text": prompt},
                {"inline_data": {"mime_type": mime_type, "data": base64.b64encode(image_bytes).decode("utf-8")}},
            ]
        else:
            prompt = (
                "Ти дієтолог. Розбий повідомлення користувача про їжу на ОКРЕМІ продукти/страви. "
                "Якщо вагу продукту вказано — використовуй саме її. Якщо ні — оціни стандартну порцію. "
                "Поверни ЛИШЕ валідний JSON без markdown: "
                '{"transcript": "дослівний текст", "items": [{"title": "Назва", "grams": число, "calories": число, '
                '"protein": число, "carbs": число, "fat": число, "fiber": число, "sugar": число, "salt": число}]}.'
            )
            parts = [{"text": prompt}]
            if text:
                parts.append({"text": f"Повідомлення: {text}"})
            if audio_bytes:
                parts.append({"inline_data": {"mime_type": mime_type, "data": base64.b64encode(audio_bytes).decode("utf-8")}})

        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            for model in GEMINI_MODELS:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
                try:
                    resp = await client.post(url, json=payload)
                    if resp.status_code != 200:
                        errors.append(f"Gemini {model}: {resp.status_code}")
                        continue
                    raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                    data = _extract_json(raw_text)
                    if isinstance(data, dict) and isinstance(data.get("items"), list) and data["items"]:
                        return data, ""
                    if isinstance(data, dict) and data.get("title"):
                        return {"transcript": data.get("transcript", text), "items": [data]}, ""
                except Exception as e:
                    errors.append(f"Gemini {model}: {type(e).__name__}")
    else:
        errors.append("GEMINI_API_KEY відсутній")

    # 2. Резерв через Groq (безкоштовний ключ на console.groq.com)
    if GROQ_API_KEY:
        if audio_bytes:
            transcript = await transcribe_audio_groq(audio_bytes, filename="voice.ogg", mime_type=mime_type)
            if transcript:
                data = await parse_food_items_groq(transcript)
                if data:
                    data["transcript"] = transcript
                    return data, ""
            errors.append("Groq Whisper не зміг розпізнати")
        elif image_bytes:
            data = await analyze_photo_groq(image_bytes, mime_type=mime_type, caption=caption)
            if data:
                return data, ""
            errors.append("Groq Vision не зміг розпізнати")
        elif text:
            data = await parse_food_items_groq(text)
            if data:
                return data, ""
            errors.append("Groq Text не зміг розпізнати")
    else:
        errors.append("GROQ_API_KEY не додано")

    return None, "; ".join(errors[:3])


async def send_sticker_safe(message_or_cb, key: str):
    file_id = STICKERS.get(key, "").strip()
    if not file_id:
        return
    try:
        if isinstance(message_or_cb, CallbackQuery):
            await message_or_cb.message.answer_sticker(file_id)
        else:
            await message_or_cb.answer_sticker(file_id)
    except Exception:
        pass


async def format_multi_meal_response(user_id: int, entries: list[dict], transcript: str = "") -> str:
    today_str = date.today().isoformat()
    summary = await get_day_summary(user_id, today_str)
    totals = summary["totals"]
    user = summary["user"]
    k_goal = float(user.get("daily_kcal_goal") or 2150)
    p_goal = float(user.get("protein_goal") or 140)
    f_goal = float(user.get("fat_goal") or 70)
    c_goal = float(user.get("carbs_goal") or 220)
    k_pct = round((totals["kcal"] / k_goal) * 100) if k_goal else 0
    p_pct = round((totals["protein"] / p_goal) * 100) if p_goal else 0
    f_pct = round((totals["fat"] / f_goal) * 100) if f_goal else 0
    c_pct = round((totals["carbs"] / c_goal) * 100) if c_goal else 0

    lines = []
    if transcript:
        lines.append(f"«{transcript}»\n")
    lines.append("✅ Прийом їжі записано!\n")
    meal_kcal = meal_p = meal_f = meal_c = 0.0
    for e in entries:
        lines.append(
            f"• {e['name']} ({e['portion_label']}) — "
            f"{round(e['kcal'])} ккал | Б: {e['protein']:.1f}г • Ж: {e['fat']:.1f}г • В: {e['carbs']:.1f}г"
        )
        meal_kcal += e["kcal"]
        meal_p += e["protein"]
        meal_f += e["fat"]
        meal_c += e["carbs"]

    lines.append(
        f"\n🍽 Підсумок прийому:\n"
        f"🔥 {round(meal_kcal)} ккал | Б: {meal_p:.1f}г • Ж: {meal_f:.1f}г • В: {meal_c:.1f}г\n\n"
        f"📊 Огляд за день:\n"
        f"🔥 Ккал: [{make_color_bar(totals['kcal'], k_goal)}] {round(totals['kcal'])}/{round(k_goal)} ({k_pct}%)\n"
        f"🥩 Білки: [{make_color_bar(totals['protein'], p_goal)}] {round(totals['protein'])}/{round(p_goal)} ({p_pct}%)\n"
        f"🥑 Жири: [{make_color_bar(totals['fat'], f_goal)}] {round(totals['fat'])}/{round(f_goal)} ({f_pct}%)\n"
        f"🍞 Вугл: [{make_color_bar(totals['carbs'], c_goal)}] {round(totals['carbs'])}/{round(c_goal)} ({c_pct}%)"
    )
    return "\n".join(lines)


async def start_onboarding_flow(message_or_cb, state: FSMContext):
    await state.clear()
    await send_sticker_safe(message_or_cb, "welcome")
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="👨 Чоловік", callback_data="gender:m"),
        InlineKeyboardButton(text="👩 Жінка", callback_data="gender:f"),
    ]])
    text = "⚙️ Налаштування профілю\n\nДля персонального розрахунку норми обери свою стать:"
    if isinstance(message_or_cb, CallbackQuery):
        await message_or_cb.message.answer(text, parse_mode="HTML", reply_markup=kb)
    else:
        await message_or_cb.answer(text, parse_mode="HTML", reply_markup=kb)
    await state.set_state(Onboarding.gender)


@dp.message(F.sticker)
async def get_sticker_id(message: Message):
    await message.answer(
        f"file_id цього стікера:\n<code>{message.sticker.file_id}</code>",
        parse_mode="HTML",
    )


@dp.message(Command("summary"))
async def cmd_summary(message: Message):
    user_id = message.from_user.id
    today_str = date.today().isoformat()
    summary = await get_day_summary(user_id, today_str)
    totals = summary["totals"]
    user = summary["user"]
    k_goal = float(user.get("daily_kcal_goal") or 2150)
    p_goal = float(user.get("protein_goal") or 140)
    f_goal = float(user.get("fat_goal") or 70)
    c_goal = float(user.get("carbs_goal") or 220)
    w_ml = totals.get("water_ml", 0)
    w_goal = user.get("water_goal_ml", 2000)
    k_pct = round((totals["kcal"] / k_goal) * 100) if k_goal else 0
    p_pct = round((totals["protein"] / p_goal) * 100) if p_goal else 0
    f_pct = round((totals["fat"] / f_goal) * 100) if f_goal else 0
    c_pct = round((totals["carbs"] / c_goal) * 100) if c_goal else 0
    await message.answer(
        f"📊 Підсумок за сьогодні ({today_str}):\n\n"
        f"🔥 Ккал: [{make_color_bar(totals['kcal'], k_goal)}] {round(totals['kcal'])}/{round(k_goal)} ({k_pct}%)\n"
        f"🥩 Білки: [{make_color_bar(totals['protein'], p_goal)}] {round(totals['protein'])}/{round(p_goal)} ({p_pct}%)\n"
        f"🥑 Жири: [{make_color_bar(totals['fat'], f_goal)}] {round(totals['fat'])}/{round(f_goal)} ({f_pct}%)\n"
        f"🍞 Вугл: [{make_color_bar(totals['carbs'], c_goal)}] {round(totals['carbs'])}/{round(c_goal)} ({c_pct}%)\n"
        f"💧 Вода: {w_ml} / {w_goal} мл",
        parse_mode="HTML",
    )


@dp.message(Command("water"))
async def cmd_water(message: Message):
    today_str = date.today().isoformat()
    new_ml = await add_water(message.from_user.id, today_str, 250)
    await message.answer(f"💧 Додано +250 мл води!\nСьогодні випито: {new_ml} мл.", parse_mode="HTML")


@dp.message(Command("cancel_lm"))
async def cmd_cancel_last_meal(message: Message):
    user_id = message.from_user.id
    today_str = date.today().isoformat()
    summary = await get_day_summary(user_id, today_str)
    all_entries = [item for meal_items in summary["meals"].values() for item in meal_items]
    if not all_entries:
        await message.answer("За сьогодні немає записів для скасування.")
        return
    last_entry = max(all_entries, key=lambda x: x["id"])
    await bulk_delete_entries(user_id, [last_entry["id"]])
    await message.answer(
        f"↩️ Скасовано останній запис: {last_entry['name']} ({last_entry['portion_label']}, {round(last_entry['kcal'])} ккал).",
        parse_mode="HTML",
    )


@dp.message(Command("pro"))
@dp.message(F.text.casefold().contains("преміум"))
@dp.message(F.text.casefold().contains("премиум"))
async def cmd_pro(message: Message):
    await message.answer(
        "👑 <b>CaloLaba ПРЕМІУМ</b>\n\n"
        "• Відстеження Цукру та Солі\n"
        "• Голосовий та фото-сканер без лімітів\n"
        "• Розширений аналіз раціону\n\n"
        "Оформити підписку можна всередині Mini App (кнопка Menu → 👑 ПРЕМІУМ).",
        parse_mode="HTML",
    )


@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "ℹ️ Як користуватися CaloLaba:\n\n"
        "• Напиши, що з'їв — можна одразу списком через кому.\n"
        "• Надішли голосове повідомлення 🎤.\n"
        "• Надішли фото страви 📷 (у чат або прямо в Mini App).\n\n"
        "Швидкі команди:\n"
        "/start — головне меню\n"
        "/profile — редагувати профіль\n"
        "/summary — підсумок за день\n"
        "/water — додати +250 мл води\n"
        "/cancel_lm — скасувати останній запис\n"
        "/pro — інформація про ПРЕМІУМ",
        parse_mode="HTML",
    )


@dp.message(Command("profile"))
async def cmd_profile(message: Message, state: FSMContext):
    await ensure_user(message.from_user.id)
    await start_onboarding_flow(message, state)


@dp.callback_query(F.data == "edit_profile")
async def cb_edit_profile(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await start_onboarding_flow(cb, state)


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    uid = message.from_user.id
    await ensure_user(uid)
    await state.clear()
    metrics = await get_user_metrics(uid)
    has_profile = bool(metrics and any(m.get("weight") for m in metrics))
    if has_profile:
        last_w = next((m["weight"] for m in reversed(metrics) if m.get("weight")), None)
        today_str = date.today().isoformat()
        summary = await get_day_summary(uid, today_str)
        totals = summary["totals"]
        user = summary["user"]
        k_goal = float(user.get("daily_kcal_goal") or 2150)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⚙️ Редагувати профіль", callback_data="edit_profile")]
        ])
        await message.answer(
            f"👋 З поверненням до CaloLaba!\n\n"
            f"⚖️ Поточна вага: {last_w:g} кг\n"
            f"🔥 Сьогодні: {round(totals['kcal'])} / {round(k_goal)} ккал\n"
            f"💧 Вода: {totals.get('water_ml', 0)} мл\n\n"
            f"Надішли фото, текст або голосове повідомлення, щоб записати їжу!",
            parse_mode="HTML",
            reply_markup=kb,
        )
    else:
        await start_onboarding_flow(message, state)


@dp.callback_query(Onboarding.gender, F.data.startswith("gender:"))
async def cb_gender(cb: CallbackQuery, state: FSMContext):
    g = cb.data.split(":")[1]
    await state.update_data(gender=g)
    await cb.message.edit_text(f"Стать: {'Чоловік' if g == 'm' else 'Жінка'}", parse_mode="HTML")
    await send_sticker_safe(cb, "age")
    await cb.message.answer("Введи свій рік народження (наприклад, 1991):", parse_mode="HTML")
    await state.set_state(Onboarding.birth_year)
    await cb.answer()


@dp.message(Onboarding.birth_year)
async def msg_birth_year(message: Message, state: FSMContext):
    try:
        year = int((message.text or "").strip())
        if year < 1920 or year > datetime.now().year - 10:
            raise ValueError()
    except ValueError:
        await message.answer("Будь ласка, введи коректний рік народження (наприклад, 1991).")
        return
    age = datetime.now().year - year
    await state.update_data(age=age, birth_year=year)
    await send_sticker_safe(message, "height")
    await message.answer(f"Рік народження: {year} ({age} років)\n\nТепер введи свій зріст у см (наприклад, 180):", parse_mode="HTML")
    await state.set_state(Onboarding.height)


@dp.message(Onboarding.height)
async def msg_height(message: Message, state: FSMContext):
    try:
        h = float((message.text or "").replace(",", ".").strip())
        if h < 100 or h > 250:
            raise ValueError()
    except ValueError:
        await message.answer("Введи коректний зріст у сантиметрах (наприклад, 180).")
        return
    await state.update_data(height=h)
    await send_sticker_safe(message, "weight")
    await message.answer(f"📏 Зріст: {h:g} см\n\nВведи свою поточну вагу в кг (наприклад, 111.5):", parse_mode="HTML")
    await state.set_state(Onboarding.weight)


@dp.message(Onboarding.weight)
async def msg_weight(message: Message, state: FSMContext):
    try:
        w = float((message.text or "").replace(",", ".").strip())
        if w < 30 or w > 300:
            raise ValueError()
    except ValueError:
        await message.answer("Введи коректну вагу в кілограмах (наприклад, 75.5).")
        return
    await state.update_data(weight=w)
    await send_sticker_safe(message, "activity")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🪑 Малоактивний", callback_data="act:1.25")],
        [InlineKeyboardButton(text="🚶 Легка активність (1-3 рази/тиж)", callback_data="act:1.375")],
        [InlineKeyboardButton(text="🏃 Середня (3-5 разів/тиж)", callback_data="act:1.55")],
        [InlineKeyboardButton(text="🏋️ Висока (щодня)", callback_data="act:1.725")],
    ])
    await message.answer(f"⚖️ Вага: {w:g} кг\n\nОбери свій рівень активності:", parse_mode="HTML", reply_markup=kb)
    await state.set_state(Onboarding.activity)


@dp.callback_query(Onboarding.activity, F.data.startswith("act:"))
async def cb_activity(cb: CallbackQuery, state: FSMContext):
    factor = float(cb.data.split(":")[1])
    data = await state.get_data()
    uid = cb.from_user.id
    norms = calc_daily_norms(
        data.get("gender", "m"),
        int(data.get("age", 30)),
        float(data.get("height", 175)),
        float(data.get("weight", 80)),
        factor,
    )
    await save_user_profile(uid, country="ua", goal="deficit")
    await save_user_metrics(uid, {"log_date": date.today().isoformat(), "weight": float(data.get("weight", 80))})
    await state.clear()
    await send_sticker_safe(cb, "done")
    await cb.message.edit_text(
        f"✅ Профіль налаштовано!\n\n"
        f"Денна норма:\n"
        f"⚡ Калорії: {norms['kcal']} ккал\n"
        f"🥩 Білки: {norms['protein']} г\n"
        f"🥑 Жири: {norms['fat']} г\n"
        f"🍞 Вуглеводи: {norms['carbs']} г\n\n"
        f"Надішли мені, що ти з'їв — фото, текст (можна списком через кому) або голосове повідомлення 🎤!",
        parse_mode="HTML",
    )
    await cb.answer()


@dp.message(F.voice)
async def handle_voice(message: Message):
    wait_msg = await message.answer("🎤 Розпізнаю голосове повідомлення...")
    file_info = await bot.get_file(message.voice.file_id)
    file_bytes = await bot.download_file(file_info.file_path)
    ogg_bytes = file_bytes.read()
    parsed, err = await parse_food_items_ai(audio_bytes=ogg_bytes, mime_type="audio/ogg")
    if not parsed:
        await wait_msg.edit_text(
            f"⚠️ Не вдалося розпізнати голос.\n<code>{err}</code>\n\nСпробуй ще раз або перевір ключі GEMINI_API_KEY / GROQ_API_KEY на Railway.",
            parse_mode="HTML",
        )
        return
    entries = []
    for item in parsed["items"]:
        entry = {
            "log_date": date.today().isoformat(),
            "meal_type": "snack1",
            "name": str(item.get("title") or "Страва"),
            "portion_label": f"{int(round(float(item.get('grams', 100))))} г",
            "grams": float(item.get("grams", 100)),
            "kcal": float(item.get("calories", 0)),
            "protein": float(item.get("protein", 0)),
            "carbs": float(item.get("carbs", 0)),
            "fat": float(item.get("fat", 0)),
            "fiber": float(item.get("fiber", 0)),
            "sugar": float(item.get("sugar", 0)),
            "salt": float(item.get("salt", 0)),
            "source": "ai_voice",
        }
        await add_food_entry(message.from_user.id, entry)
        entries.append(entry)
    report = await format_multi_meal_response(
        message.from_user.id, entries, transcript=(parsed.get("transcript") or "").strip()
    )
    await wait_msg.edit_text(report, parse_mode="HTML")


@dp.message(F.photo)
async def handle_photo(message: Message):
    wait_msg = await message.answer("📷 Аналізую фото страви через AI...")
    photo = message.photo[-1]
    file_info = await bot.get_file(photo.file_id)
    file_bytes = await bot.download_file(file_info.file_path)
    img_bytes = file_bytes.read()
    parsed, err = await parse_food_items_ai(image_bytes=img_bytes, mime_type="image/jpeg", caption=message.caption or "")
    if not parsed:
        await wait_msg.edit_text(
            f"⚠️ Не вдалося розпізнати фото.\n<code>{err}</code>\n\nПеревір ключі GEMINI_API_KEY / GROQ_API_KEY на Railway.",
            parse_mode="HTML",
        )
        return
    entries = []
    for item in parsed["items"]:
        entry = {
            "log_date": date.today().isoformat(),
            "meal_type": "lunch",
            "name": str(item.get("title") or "Страва з фото"),
            "portion_label": f"{int(round(float(item.get('grams', 100))))} г",
            "grams": float(item.get("grams", 100)),
            "kcal": float(item.get("calories", 0)),
            "protein": float(item.get("protein", 0)),
            "carbs": float(item.get("carbs", 0)),
            "fat": float(item.get("fat", 0)),
            "fiber": float(item.get("fiber", 0)),
            "sugar": float(item.get("sugar", 0)),
            "salt": float(item.get("salt", 0)),
            "source": "ai_photo",
        }
        await add_food_entry(message.from_user.id, entry)
        entries.append(entry)
    report = await format_multi_meal_response(message.from_user.id, entries)
    await wait_msg.edit_text(report, parse_mode="HTML")


@dp.message(F.text & ~F.text.startswith("/"))
async def handle_text(message: Message):
    wait_msg = await message.answer("⏳ Рахую кожен продукт окремо через AI...")
    parsed, err = await parse_food_items_ai(text=message.text)
    if not parsed:
        await wait_msg.edit_text(
            f"⚠️ Не вдалося розпізнати продукти.\n<code>{err}</code>\n\nСпробуй ще раз.",
            parse_mode="HTML",
        )
        return
    entries = []
    for item in parsed["items"]:
        entry = {
            "log_date": date.today().isoformat(),
            "meal_type": "snack1",
            "name": str(item.get("title") or "Страва"),
            "portion_label": f"{int(round(float(item.get('grams', 100))))} г",
            "grams": float(item.get("grams", 100)),
            "kcal": float(item.get("calories", 0)),
            "protein": float(item.get("protein", 0)),
            "carbs": float(item.get("carbs", 0)),
            "fat": float(item.get("fat", 0)),
            "fiber": float(item.get("fiber", 0)),
            "sugar": float(item.get("sugar", 0)),
            "salt": float(item.get("salt", 0)),
            "source": "ai_text",
        }
        await add_food_entry(message.from_user.id, entry)
        entries.append(entry)
    report = await format_multi_meal_response(message.from_user.id, entries)
    await wait_msg.edit_text(report, parse_mode="HTML")


@dp.pre_checkout_query()
async def process_pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@dp.message(F.successful_payment)
async def process_successful_payment(message: Message):
    await set_user_pro(message.from_user.id, True)
    await message.answer("🎉 Дякуємо! Підписку CaloLaba PRO активовано.", parse_mode="HTML")


async def setup_bot_commands():
    commands = [
        BotCommand(command="summary", description="Підсумок за день"),
        BotCommand(command="water", description="Додати +250 мл води"),
        BotCommand(command="cancel_lm", description="Скасувати останній запис"),
        BotCommand(command="profile", description="Редагувати профіль"),
        BotCommand(command="pro", description="Підписка ПРЕМІУМ"),
        BotCommand(command="start", description="Головне меню"),
        BotCommand(command="help", description="Довідка"),
    ]
    await bot.set_my_commands(commands, scope=BotCommandScopeDefault())


async def main():
    await init_db()
    await setup_bot_commands()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
