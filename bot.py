import os
from aiogram import Bot, Dispatcher, F, types
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    LabeledPrice,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from ai_nutrition import analyze_food_photo_ai, analyze_food_text_ai
from database import add_food_entry, get_day_state, set_user_pro

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()


def get_webapp_url() -> str:
    url = os.getenv("WEBAPP_URL", "").strip()
    if url and not url.startswith("http"):
        url = "https://" + url
    return url


def main_kb() -> ReplyKeyboardMarkup:
    url = get_webapp_url()
    rows = []
    if url:
        rows.append([KeyboardButton(text="🥗 Відкрити CaloLaba", web_app=WebAppInfo(url=url))])
    rows.append([KeyboardButton(text="📊 Сьогодні"), KeyboardButton(text="⭐ PRO")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


@dp.message(Command("start"))
async def cmd_start(message: types.Message) -> None:
    uid = message.from_user.id if message.from_user else 0
    await get_day_state(uid)
    await message.answer(
        """🥗 <b>CaloLaba</b>
Напиши страву текстом або надішли фото страви (у PRO).""",
        reply_markup=main_kb(),
    )


@dp.message(F.text == "📊 Сьогодні")
@dp.message(Command("today"))
async def cmd_today(message: types.Message) -> None:
    uid = message.from_user.id if message.from_user else 0
    st = await get_day_state(uid)
    t = st["totals"]
    await message.answer(
        f"""📊 <b>Сьогодні:</b>
🔥 {t['calories']:.0f} / {st['daily_goal']} ккал
🥩 Б: {t['protein']:.1f}г · 🥑 Ж: {t['fat']:.1f}г · 🍞 В: {t['carbs']:.1f}г
💧 Вода: {st['water_ml']} мл""",
        reply_markup=main_kb(),
    )


@dp.message(F.text == "⭐ PRO")
@dp.message(Command("pro"))
async def cmd_pro(message: types.Message) -> None:
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⭐ Місяць (500 ⭐)", callback_data="buy_pro_month")],
        [InlineKeyboardButton(text="💎 Рік (1800 ⭐)", callback_data="buy_pro_year")],
    ])
    await message.answer(
        "⭐ <b>CaloLaba PRO</b>: фото-сканер страв, відстеження цукру/солі, без реклами та розширений аналіз.",
        reply_markup=kb,
    )


@dp.callback_query(F.data.in_({"buy_pro_month", "buy_pro_year"}))
async def cb_buy_pro(callback: types.CallbackQuery) -> None:
    uid = callback.from_user.id if callback.from_user else 0
    is_year = callback.data == "buy_pro_year"
    days = 365 if is_year else 30
    amount = 1800 if is_year else 500
    title = "CaloLaba PRO (1 рік)" if is_year else "CaloLaba PRO (1 місяць)"
    link = await bot.create_invoice_link(
        title=title,
        description="Цукор/сіль, безліміт AI-фотосканера, без реклами та аналіз раціону",
        payload=f"pro_{days}_{uid}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=title, amount=amount)],
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💳 Оплатити в Stars", url=link)]])
    await callback.message.answer(f"Оплата <b>{title}</b>:", reply_markup=kb)
    await callback.answer()


@dp.pre_checkout_query()
async def on_pre_checkout(q: types.PreCheckoutQuery) -> None:
    await q.answer(ok=True)


@dp.message(F.successful_payment)
async def on_paid(message: types.Message) -> None:
    uid = message.from_user.id if message.from_user else 0
    payload = message.successful_payment.invoice_payload or ""
    days = 365 if "_365_" in payload else 30
    await set_user_pro(uid, True)
    await message.answer(f"✅ CaloLaba PRO активовано на {days} днів!", reply_markup=main_kb())


@dp.message(F.photo)
async def on_photo(message: types.Message) -> None:
    uid = message.from_user.id if message.from_user else 0
    st = await get_day_state(uid)
    if not st["is_pro"]:
        await message.answer("🔒 Розпізнавання страв по фото доступне в <b>PRO</b>.", reply_markup=main_kb())
        return
    photo = message.photo[-1]
    file = await bot.get_file(photo.file_id)
    buf = await bot.download_file(file.file_path)
    data = await analyze_food_photo_ai(buf.read(), message.caption or "")
    await add_food_entry(uid, data)
    await message.answer(
        f"""📸 Додано: <b>{data.get('title', 'Страва')}</b> ({data.get('grams', 100)}г)
🔥 {data.get('calories', 0)} ккал · Б {data.get('protein', 0)} · Ж {data.get('fat', 0)} · В {data.get('carbs', 0)}
💡 {data.get('advice', '')}""",
        reply_markup=main_kb(),
    )


@dp.message(F.text)
async def on_text(message: types.Message) -> None:
    text = (message.text or "").strip()
    if not text or text.startswith("/"):
        return
    uid = message.from_user.id if message.from_user else 0
    data = await analyze_food_text_ai(text)
    await add_food_entry(uid, data)
    await message.answer(
        f"""✅ Додано: <b>{data.get('title', text)}</b> ({data.get('grams', 100)}г)
🔥 {data.get('calories', 0)} ккал · Б {data.get('protein', 0)} · Ж {data.get('fat', 0)} · В {data.get('carbs', 0)}
💡 {data.get('advice', '')}""",
        reply_markup=main_kb(),
    )
