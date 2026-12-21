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

from ai_nutrition import analyze_food_photo_ai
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

# Актуальні моделі з автоматичним перебором і retry при 503
GEMINI_MODELS = list(dict.fromkeys([
    m for m in [
        os.getenv("GEMINI_MODEL", "").strip(),
        "gemini-3.8-flash",
        "gemini-2.5-flash",
        "gemini-2.0-flash-lite",
        "gemini-1.5-flash",
    ]
    if m
]))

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
        char = "🟨"
    else:
        char = "🟩"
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


async def parse_food_items_gemini(text: str = "", audio_bytes: Optional[bytes] = None, mime_type: str = "audio/ogg") -> Optional[dict]:
    if not GEMINI_API_KEY:
        print("[bot voice] GEMINI_API_KEY is missing!")
        return None

    prompt = (
        "Ти дієтолог. Розбий повідомлення користувача про їжу на ОКРЕМІ продукти/страви. "
        "Ніколи не об'єднуй різні страви в один рядок! Кожен продукт має бути окремим елементом масиву items. "
        "Якщо вагу продукту вказано — використовуй саме її (наприклад, 45 г шоколаду = ~238 ккал, а не 100 г). "
        "Якщо вагу не вказано — оціни стандартну порцію. "
        "Поверни ЛИШЕ валідний JSON без markdown-обгорток у форматі: "
        '{"transcript": "дослівний текст або порожньо", '
        '"items": [{"title": "Назва продукту", "grams": число, "calories": число, '
        '"protein": число, "carbs": число, "fat": число, "fiber": число, "sugar": число, "salt": число}]}.'
    )

    parts = [{"text": prompt}]
    if text:
        parts.append({"text": f"Повідомлення користувача: {text}"})
    if audio_bytes:
        b64_audio = base64.b64encode(audio_bytes).decode("utf-8")
        parts.append({"inline_data": {"mime_type": mime_type, "data": b64_audio}})

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseMimeType": "application/json"},
    }

    async with httpx.AsyncClient(timeout=35.0) as client:
        for model in GEMINI_MODELS:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
            for attempt in range(2):
                try:
                    resp = await client.post(url, json=payload)
                    if resp.status_code == 503 and attempt == 0:
                        print(f"[bot voice] Model {model} 503 UNAVAILABLE, retrying in 1.5s...")
                        await asyncio.sleep(1.5)
                        continue
                    if resp.status_code != 200:
                        print(f"[bot voice] Model {model} failed: {resp.status_code} {resp.text[:250]}")
                        break
                    raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                    if raw_text.startswith("```"):
                        raw_text = raw_text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
                    data = json.loads(raw_text)
                    if isinstance(data, dict) and isinstance(data.get("items"), list) and data["items"]:
                        print(f"[bot voice] Success with model {model}")
                        return data
                    if isinstance(data, dict) and data.get("title"):
                        print(f"[bot voice] Success with model {model}")
                        return {"transcript": data.get("transcript", text), "items": [data]}
                    break
                except Exception as e:
                    print(f"[bot voice] Model {model} exception: {e}")
                    break
    return None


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
        lines.append(f"<i>«{transcript}»</i>\n")
    lines.append("✅ <b>Прийом їжі записано!</b>\n")

    meal_kcal = 0.0
    meal_p = 0.0
    meal_f = 0.0
    meal_c = 0.0

    for e in entries:
        lines.append(
            f"{e['name']} {e['portion_label']}. "
            f"Ккал {round(e['kcal'])}, Б: {e['protein']:.1f}г, Ж: {e['fat']:.1f}г, В: {e['carbs']:.1f}г"
        )
        meal_kcal += e["kcal"]
        meal_p += e["protein"]
        meal_f += e["fat"]
        meal_c += e["carbs"]

    lines.append(
        f"\n📊 <b>Підсумки прийому їжі:</b>\n"
        f"🔥 Ккал:   {round(meal_kcal)}\n"
        f"🥩 Білки:  {meal_p:.1f} г\n"
        f"🥑 Жири:   {meal_f:.1f} г\n"
        f"🍚 Вугл:   {meal_c:.1f} г\n\n"
        f"🗓 <b>Огляд за день:</b>\n"
        f"🔥 Ккал:  [{make_color_bar(totals['kcal'], k_goal)}] {round(totals['kcal'])}/{round(k_goal)} ({k_pct}%)\n"
        f"🥩 Білки: [{make_color_bar(totals['protein'], p_goal)}] {round(totals['protein'])}/{round(p_goal)} ({p_pct}%)\n"
        f"🥑 Жири:  [{make_color_bar(totals['fat'], f_goal)}] {round(totals['fat'])}/{round(f_goal)} ({f_pct}%)\n"
        f"🍚 Вугл:  [{make_color_bar(totals['carbs'], c_goal)}] {round(totals['carbs'])}/{round(c_goal)} ({c_pct}%)"
    )
    return "\n".join(lines)


async def start_onboarding_flow(message_or_cb, state: FSMContext):
    await state.clear()
    await send_sticker_safe(message_or_cb, "welcome")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👨 Чоловік", callback_data="gender:m"),
                InlineKeyboardButton(text="👩 Жінка", callback_data="gender:f"),
            ]
        ]
    )
    text = (
        "⚙️ <b>Налаштування профілю</b>\n\n"
        "Для персонального розрахунку норми обери свою стать:"
    )
    if isinstance(message_or_cb, CallbackQuery):
        await message_or_cb.message.answer(text, parse_mode="HTML", reply_markup=kb)
    else:
        await message_or_cb.answer(text, parse_mode="HTML", reply_markup=kb)
    await state.set_state(Onboarding.gender)


@dp.message(F.sticker)
async def get_sticker_id(message: Message):
    await message.answer(
        f"🆔 <b>file_id цього стікера:</b>\n<code>{message.sticker.file_id}</code>\n\n"
        f"Встав його у словник <code>STICKERS</code> у файлі <code>bot.py</code>.",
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
        f"📊 <b>Підсумок за сьогодні ({today_str}):</b>\n\n"
        f"🔥 Ккал:  [{make_color_bar(totals['kcal'], k_goal)}] {round(totals['kcal'])}/{round(k_goal)} ({k_pct}%)\n"
        f"🥩 Білки: [{make_color_bar(totals['protein'], p_goal)}] {round(totals['protein'])}/{round(p_goal)} ({p_pct}%)\n"
        f"🥑 Жири:  [{make_color_bar(totals['fat'], f_goal)}] {round(totals['fat'])}/{round(f_goal)} ({f_pct}%)\n"
        f"🍚 Вугл:  [{make_color_bar(totals['carbs'], c_goal)}] {round(totals['carbs'])}/{round(c_goal)} ({c_pct}%)\n"
        f"💧 Вода:  {w_ml} / {w_goal} мл",
        parse_mode="HTML",
    )


@dp.message(Command("water"))
async def cmd_water(message: Message):
    today_str = date.today().isoformat()
    new_ml = await add_water(message.from_user.id, today_str, 250)
    await message.answer(
        f"💧 Додано +250 мл води!\nСьогодні випито: <b>{new_ml} мл</b>.",
        parse_mode="HTML",
    )


@dp.message(Command("cancel_lm"))
async def cmd_cancel_last_meal(message: Message):
    user_id = message.from_user.id
    today_str = date.today().isoformat()
    summary = await get_day_summary(user_id, today_str)
    all_entries = []
    for meal_items in summary["meals"].values():
        all_entries.extend(meal_items)
    if not all_entries:
        await message.answer("За сьогодні немає записів для скасування.")
        return
    last_entry = max(all_entries, key=lambda x: x["id"])
    await bulk_delete_entries(user_id, [last_entry["id"]])
    await message.answer(
        f"↩️ Скасовано останній запис: <b>{last_entry['name']}</b> ({last_entry['portion_label']}, {round(last_entry['kcal'])} ккал).",
        parse_mode="HTML",
    )


@dp.message(Command("pro"))
async def cmd_pro(message: Message):
    await message.answer(
        "👑 <b>CaloLaba ПРЕМІУМ</b>\n\n"
        "• Відстеження <b>Цукру</b> та <b>Солі</b>\n"
        "• Голосовий та фото-сканер без лімітів\n"
        "• Розширений аналіз раціону\n\n"
        "Оформити підписку можна всередині Mini App (кнопка <b>Menu</b> → <b>👑 ПРЕМІУМ</b>).",
        parse_mode="HTML",
    )


@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "ℹ️ <b>Як користуватися CaloLaba:</b>\n\n"
        "• Напиши, що з'їв — можна одразу списком через кому.\n"
        "• Надішли <b>голосове повідомлення</b> 🎤.\n"
        "• Надішли <b>фото страви</b> 📷 (у чат або прямо в Mini App).\n\n"
        "<b>Швидкі команди:</b>\n"
        "/start — головне меню (не обнуляє профіль)\n"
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

        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="⚙️ Редагувати профіль", callback_data="edit_profile")]
            ]
        )
        await message.answer(
            f"👋 З поверненням до <b>CaloLaba</b>!\n\n"
            f"⚖️ Поточна вага: <b>{last_w:g} кг</b>\n"
            f"🔥 Сьогодні: <b>{round(totals['kcal'])} / {round(k_goal)} ккал</b>\n"
            f"💧 Вода: <b>{totals.get('water_ml', 0)} мл</b>\n\n"
            f"Надішли <b>фото</b>, <b>текст</b> або <b>голосове повідомлення</b>, щоб записати їжу — або натисни кнопку нижче, якщо хочеш змінити дані профілю.",
            parse_mode="HTML",
            reply_markup=kb,
        )
    else:
        await start_onboarding_flow(message, state)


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
    await message.answer(
        f"Рік народження: <b>{year}</b> ({age} років)\n\n"
        f"Тепер введи свій <b>зріст у см</b> (наприклад, <code>180</code>):",
        parse_mode="HTML",
    )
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
    await message.answer(
        f"📏 Зріст: <b>{h:g} см</b>\n\n"
        f"Введи свою <b>поточну вагу в кг</b> (наприклад, <code>111.5</code>):",
        parse_mode="HTML",
    )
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
    await message.answer(
        f"⚖️ Вага: <b>{w:g} кг</b>\n\nОбери свій рівень <b>активності</b>:",
        parse_mode="HTML",
        reply_markup=kb,
    )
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
        f"Надішли мені, що ти з'їв — <b>фото</b>, <b>текст</b> (можна списком через кому) або <b>голосове повідомлення</b> 🎤!",
        parse_mode="HTML",
    )
    await cb.answer()


@dp.message(F.voice)
async def handle_voice(message: Message):
    wait_msg = await message.answer("🎤 Розпізнаю голосове повідомлення...")
    file_info = await bot.get_file(message.voice.file_id)
    file_bytes = await bot.download_file(file_info.file_path)
    ogg_bytes = file_bytes.read()

    parsed = await parse_food_items_gemini(audio_bytes=ogg_bytes, mime_type="audio/ogg")
    if not parsed:
        await wait_msg.edit_text(
            "⚠️ Не вдалося розпізнати голос (сервер AI тимчасово перевантажений або недоступний). Спробуй ще раз через кілька секунд.",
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
        message.from_user.id,
        entries,
        transcript=(parsed.get("transcript") or "").strip(),
    )
    await wait_msg.edit_text(report, parse_mode="HTML")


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
        "portion_label": f"{int(round(float(res.get('grams', 100))))} г",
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
    report = await format_multi_meal_response(message.from_user.id, [entry])
    await wait_msg.edit_text(report, parse_mode="HTML")


@dp.message(F.text & ~F.text.startswith("/"))
async def handle_text(message: Message):
    wait_msg = await message.answer("⏳ Рахую кожен продукт окремо через AI...")
    parsed = await parse_food_items_gemini(text=message.text)
    if not parsed:
        await wait_msg.edit_text(
            "⚠️ Не вдалося розпізнати продукти (сервер AI тимчасово перевантажений). Спробуй ще раз.",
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
    await message.answer(
        "🎉 Дякуємо! Підписку <b>CaloLaba PRO</b> активовано.",
        parse_mode="HTML",
    )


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
