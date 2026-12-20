import asyncio
import os
from datetime import date, datetime
from typing import Optional

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
    PreCheckoutQuery,
)

from ai_nutrition import analyze_food_text_ai, analyze_food_photo_ai
from database import (
    init_db,
    ensure_user,
    get_day_summary,
    add_food_entry,
    set_user_pro,
    save_user_metrics,
    save_user_profile,
    get_user_profile,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip().rstrip("/")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

# ==========================================================
# СЮДИ ВСТАВЛЯЙ file_id СВОЇХ СТІКЕРІВ
# Щоб дізнатися file_id, просто надішли стікер своєму боту!
# ==========================================================
STICKERS = {
    "welcome": "",   # привітання / вибір статі
    "age": "",       # рік народження
    "height": "",    # зріст
    "weight": "",    # вага
    "activity": "",  # активність
    "done": "",      # профіль налаштовано
}

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


class Onboarding(StatesGroup):
    gender = State()
    birth_year = State()
    height = State()
    weight = State()
    activity = State()


def build_webapp_kb(user_id: int) -> InlineKeyboardMarkup:
    url = f"{WEBAPP_URL}?user_id={user_id}" if WEBAPP_URL else f"https://example.com?user_id={user_id}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🥗 Відкрити CaloLaba", web_app=WebAppInfo(url=url))]
        ]
    )


def make_color_bar(val: float, goal: float, length: int = 10) -> str:
    if goal <= 0:
        return "⬜" * length
    ratio = val / goal
    filled = int(round(min(1.0, max(0.0, ratio)) * length))
    if ratio > 1.05:
        char = "🟥"
    elif ratio >= 0.75:
        char = "🟨"
    else:
        char = "🟩"
    return (char * filled) + ("⬜" * (length - filled))


def calc_daily_norms(gender: str, age: int, height: float, weight: float, factor: float) -> dict:
    # Mifflin-St Jeor
    s = 5 if gender == "m" else -161
    bmr = 10 * weight + 6.25 * height - 5 * age + s
    tdee = bmr * factor
    kcal = round(max(1400, tdee - 500))  # помірний дефіцит
    protein = round(weight * 1.5)
    fat = round(weight * 0.65)
    carbs = round(max(50, (kcal - protein * 4 - fat * 9) / 4))
    return {"kcal": kcal, "protein": protein, "fat": fat, "carbs": carbs}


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


async def format_meal_response(user_id: int, entry: dict) -> str:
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

    return (
        f"✅ <b>Прийом їжі записано!</b>\n\n"
        f"{entry['name']} {entry['portion_label']}. "
        f"Ккал {round(entry['kcal'])}, Б: {entry['protein']}г, Ж: {entry['fat']}г, В: {entry['carbs']}г\n\n"
        f"📊 <b>Підсумки прийому їжі:</b>\n"
        f"🔥 Ккал:   {round(entry['kcal'])}\n"
        f"🥩 Білки:  {entry['protein']} г\n"
        f"🥑 Жири:   {entry['fat']} г\n"
        f"🍚 Вугл:   {entry['carbs']} г\n\n"
        f"🗓 <b>Огляд за день:</b>\n"
        f"🔥 Ккал:  [{make_color_bar(totals['kcal'], k_goal)}] {round(totals['kcal'])}/{round(k_goal)} ({k_pct}%)\n"
        f"🥩 Білки: [{make_color_bar(totals['protein'], p_goal)}] {round(totals['protein'])}/{round(p_goal)} ({p_pct}%)\n"
        f"🥑 Жири:  [{make_color_bar(totals['fat'], f_goal)}] {round(totals['fat'])}/{round(f_goal)} ({f_pct}%)\n"
        f"🍚 Вугл:  [{make_color_bar(totals['carbs'], c_goal)}] {round(totals['carbs'])}/{round(c_goal)} ({c_pct}%)"
    )


def build_meal_result_kb(user_id: int) -> InlineKeyboardMarkup:
    url = f"{WEBAPP_URL}?user_id={user_id}" if WEBAPP_URL else f"https://example.com?user_id={user_id}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✏️ Виправити", web_app=WebAppInfo(url=url))],
            [InlineKeyboardButton(text="🥗 Відкрити CaloLaba", web_app=WebAppInfo(url=url))],
        ]
    )


async def analyze_voice_gemini(audio_bytes: bytes, mime_type: str = "audio/ogg") -> Optional[dict]:
    """Розпізнає голосове повідомлення та одразу рахує КБЖУ через Gemini API."""
    if not GEMINI_API_KEY:
        return None
    import base64
    import json
    import httpx

    b64_audio = base64.b64encode(audio_bytes).decode("utf-8")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    prompt = (
        "Прослухай аудіо, де користувач називає, що він з'їв або випив. "
        "Поверни ЛИШЕ валідний JSON без markdown-обгорток із полями: "
        '{"transcript": "дослівний текст", "title": "коротка назва страви", '
        '"grams": число_грамів, "calories": число_ккал, "protein": число, '
        '"carbs": число, "fat": число, "fiber": число, "sugar": число, "salt": число}. '
        "Якщо вагу не вказано, оціни стандартну порцію."
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": mime_type, "data": b64_audio}},
                ]
            }
        ],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
            raw_text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            if raw_text.startswith("```"):
                raw_text = raw_text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            return json.loads(raw_text)
    except Exception:
        return None


# ==========================================================
# ХЕНДЛЕР ДЛЯ ОТРИМАННЯ file_id ТВІЇХ СТІКЕРІВ
# ==========================================================
@dp.message(F.sticker)
async def get_sticker_id(message: Message):
    await message.answer(
        f"🆔 <b>file_id цього стікера:</b>\n<code>{message.sticker.file_id}</code>\n\n"
        f"Встав його у словник <code>STICKERS</code> у файлі <code>bot.py</code>.",
        parse_mode="HTML",
    )


# ==========================================================
# ОНБОРДИНГ (/start)
# ==========================================================
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await ensure_user(message.from_user.id)
    await state.clear()
    await send_sticker_safe(message, "welcome")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👨 Чоловік", callback_data="gender:m"),
                InlineKeyboardButton(text="👩 Жінка", callback_data="gender:f"),
            ],
            [InlineKeyboardButton(text="🥗 Одразу відкрити додаток", web_app=WebAppInfo(url=f"{WEBAPP_URL}?user_id={message.from_user.id}" if WEBAPP_URL else f"https://example.com?user_id={message.from_user.id}"))],
        ]
    )
    await message.answer(
        "Привіт! Я <b>CaloLaba</b> — твій розумний щоденник харчування.\n"
        "Ти можеш надсилати мені <b>фото</b>, <b>текст</b> або <b>голосові повідомлення</b> про їжу.\n\n"
        "Для персонального розрахунку норми обери свою стать:",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await state.set_state(Onboarding.gender)


@dp.callback_query(Onboarding.gender, F.data.startswith("gender:"))
async def cb_gender(cb: CallbackQuery, state: FSMContext):
    g = cb.data.split(":")[1]
    await state.update_data(gender=g)
    await cb.message.edit_text(f"Стать: <b>{'Чоловік' if g == 'm' else 'Жінка'}</b>", parse_mode="HTML")
    await send_sticker_safe(cb, "age")
    await cb.message.answer("Введи свій <b>рік народження</b> (наприклад, <code>1991</code>):", parse_mode="HTML")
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
    await message.answer(f"Рік народження: <b>{year}</b> ({age} років)\n\nТепер введи свій <b>зріст у см</b> (наприклад, <code>180</code>):", parse_mode="HTML")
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
    await message.answer(f"📏 Зріст: <b>{h:g} см</b>\n\nВведи свою <b>поточну вагу в кг</b> (наприклад, <code>111.5</code>):", parse_mode="HTML")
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
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🪑 Малоактивний", callback_data="act:1.25")],
            [InlineKeyboardButton(text="🚶 Легка активність (1-3 рази/тиж)", callback_data="act:1.375")],
            [InlineKeyboardButton(text="🏃 Середня (3-5 разів/тиж)", callback_data="act:1.55")],
            [InlineKeyboardButton(text="🏋️ Висока (щодня)", callback_data="act:1.725")],
        ]
    )
    await message.answer(f"⚖️ Вага: <b>{w:g} кг</b>\n\nОбери свій рівень <b>активності</b>:", parse_mode="HTML", reply_markup=kb)
    await state.set_state(Onboarding.activity)


@dp.callback_query(Onboarding.activity, F.data.startswith("act:"))
async def cb_activity(cb: CallbackQuery, state: FSMContext):
    factor = float(cb.data.split(":")[1])
    data = await state.get_data()
    uid = cb.from_user.id

    gender = data.get("gender", "m")
    age = int(data.get("age", 30))
    height = float(data.get("height", 175))
    weight = float(data.get("weight", 80))
    norms = calc_daily_norms(gender, age, height, weight, factor)

    await save_user_profile(uid, country="ua", goal="deficit")
    await save_user_metrics(uid, {"log_date": date.today().isoformat(), "weight": weight})
    await state.clear()
    await send_sticker_safe(cb, "done")

    await cb.message.edit_text(
        f"✅ <b>Профіль налаштовано!</b>\n\n"
        f"Денна норма:\n"
        f"⚡ Калорії:   <b>{norms['kcal']} ккал</b>\n"
        f"🥩 Білки:     <b>{norms['protein']} г</b>\n"
        f"🥑 Жири:      <b>{norms['fat']} г</b>\n"
        f"🍚 Вуглеводи: <b>{norms['carbs']} г</b>\n\n"
        f"💡 Створено помірний дефіцит калорій для плавного та безпечного схуднення.\n\n"
        f"Надішли мені, що ти з'їв — <b>фото</b>, <b>текст</b> або <b>голосове повідомлення</b> 🎤!",
        parse_mode="HTML",
        reply_markup=build_webapp_kb(uid),
    )
    await cb.answer()


# ==========================================================
# ЛОГУВАННЯ ЇЖІ: ГОЛОС (БЕЗКОШТОВНО), ФОТО, ТЕКСТ
# ==========================================================
@dp.message(F.voice)
async def handle_voice(message: Message):
    wait_msg = await message.answer("🎤 Розпізнаю голосове повідомлення через Gemini...")
    file_info = await bot.get_file(message.voice.file_id)
    file_bytes = await bot.download_file(file_info.file_path)
    ogg_bytes = file_bytes.read()

    res = await analyze_voice_gemini(ogg_bytes, mime_type="audio/ogg")
    if not res:
        await wait_msg.edit_text(
            "⚠️ Не вдалося розпізнати голос (перевір, чи додано <code>GEMINI_API_KEY</code> у налаштуваннях Railway). "
            "Напиши, будь ласка, страву текстом.",
            parse_mode="HTML",
        )
        return

    text = (res.get("transcript") or res.get("title") or "").strip()
    entry = {
        "log_date": date.today().isoformat(),
        "meal_type": "snack1",
        "name": res.get("title", text[:40] or "Страва з голосу"),
        "portion_label": f"{int(res.get('grams', 100))} г",
        "grams": float(res.get("grams", 100)),
        "kcal": float(res.get("calories", 0)),
        "protein": float(res.get("protein", 0)),
        "carbs": float(res.get("carbs", 0)),
        "fat": float(res.get("fat", 0)),
        "fiber": float(res.get("fiber", 0)),
        "sugar": float(res.get("sugar", 0)),
        "salt": float(res.get("salt", 0)),
        "source": "ai_voice",
    }
    await add_food_entry(message.from_user.id, entry)
    report = await format_meal_response(message.from_user.id, entry)
    await wait_msg.edit_text(
        f"<i>«{text}»</i>\n\n{report}",
        parse_mode="HTML",
        reply_markup=build_meal_result_kb(message.from_user.id),
    )


@dp.message(F.photo)
async def handle_photo(message: Message):
    wait_msg = await message.answer("⏳ Аналізую фото страви через AI...")
    photo = message.photo[-1]
    file_info = await bot.get_file(photo.file_id)
    file_bytes = await bot.download_file(file_info.file_path)
    img_bytes = file_bytes.read()

    res = await analyze_food_photo_ai(img_bytes, caption=message.caption or "")
    entry = {
        "log_date": date.today().isoformat(),
        "meal_type": "lunch",
        "name": res.get("title", "Страва з фото"),
        "portion_label": f"{int(res.get('grams', 100))} г",
        "grams": float(res.get("grams", 100)),
        "kcal": float(res.get("calories", 0)),
        "protein": float(res.get("protein", 0)),
        "carbs": float(res.get("carbs", 0)),
        "fat": float(res.get("fat", 0)),
        "fiber": float(res.get("fiber", 0)),
        "sugar": float(res.get("sugar", 0)),
        "salt": float(res.get("salt", 0)),
        "source": "ai_photo",
    }
    await add_food_entry(message.from_user.id, entry)
    report = await format_meal_response(message.from_user.id, entry)
    await wait_msg.edit_text(
        report,
        parse_mode="HTML",
        reply_markup=build_meal_result_kb(message.from_user.id),
    )


@dp.message(F.text & ~F.text.startswith("/"))
async def handle_text(message: Message):
    wait_msg = await message.answer("⏳ Рахую КБЖУ через AI...")
    res = await analyze_food_text_ai(message.text)
    entry = {
        "log_date": date.today().isoformat(),
        "meal_type": "snack1",
        "name": res.get("title", message.text[:40]),
        "portion_label": f"{int(res.get('grams', 100))} г",
        "grams": float(res.get("grams", 100)),
        "kcal": float(res.get("calories", 0)),
        "protein": float(res.get("protein", 0)),
        "carbs": float(res.get("carbs", 0)),
        "fat": float(res.get("fat", 0)),
        "fiber": float(res.get("fiber", 0)),
        "sugar": float(res.get("sugar", 0)),
        "salt": float(res.get("salt", 0)),
        "source": "ai_text",
    }
    await add_food_entry(message.from_user.id, entry)
    report = await format_meal_response(message.from_user.id, entry)
    await wait_msg.edit_text(
        report,
        parse_mode="HTML",
        reply_markup=build_meal_result_kb(message.from_user.id),
    )


@dp.pre_checkout_query()
async def process_pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@dp.message(F.successful_payment)
async def process_successful_payment(message: Message):
    await set_user_pro(message.from_user.id, True)
    await message.answer(
        "🎉 Дякуємо! Підписку <b>CaloLaba PRO</b> активовано.",
        parse_mode="HTML",
        reply_markup=build_webapp_kb(message.from_user.id),
    )


async def main():
    await init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
