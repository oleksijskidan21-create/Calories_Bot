import os
from aiogram import Bot, Dispatcher, F, types
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from database import add_food_entry, get_day_state, set_pro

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
    rows.append([
        KeyboardButton(text="📊 Сьогодні"),
        KeyboardButton(text="⭐ PRO"),
    ])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


@dp.message(Command("start"))
async def cmd_start(message: types.Message) -> None:
    user_id = message.from_user.id if message.from_user else 0
    await get_day_state(user_id)
    url = get_webapp_url()
    extra = (
        "Відкрий Mini App кнопкою нижче або напиши страву текстом."
        if url
        else "⚠️ <b>WEBAPP_URL не налаштовано</b> у Railway Variables (має бути <code>https://...</code>)."
    )
    await message.answer(
        f"🥗 <b>CaloLaba — трекер калорій та КБЖУ</b>\n\n{extra}",
        reply_markup=main_kb(),
    )


@dp.message(F.text == "📊 Сьогодні")
@dp.message(Command("today"))
async def cmd_today(message: types.Message) -> None:
    user_id = message.from_user.id if message.from_user else 0
    state = await get_day_state(user_id)
    totals = state.get("totals", {})
    goal = state.get("daily_goal", 2000)
    water = state.get("water_ml", 0)
    await message.answer(
        f"📊 <b>Сьогодні:</b>\n"
        f"🔥 Калорії: <b>{totals.get('calories', 0):.0f} / {goal}</b> ккал\n"
        f"🥩 Білки: <b>{totals.get('protein', 0):.1f}</b> г\n"
        f"🥑 Жири: <b>{totals.get('fat', 0):.1f}</b> г\n"
        f"🍞 Вуглеводи: <b>{totals.get('carbs', 0):.1f}</b> г\n"
        f"💧 Вода: <b>{water}</b> мл",
        reply_markup=main_kb(),
    )


@dp.message(F.text == "⭐ PRO")
@dp.message(Command("pro"))
async def cmd_pro(message: types.Message) -> None:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⭐ Підписка на місяць (500 ⭐)", callback_data="buy_pro_month")],
            [InlineKeyboardButton(text="💎 Підписка на рік (1800 ⭐)", callback_data="buy_pro_year")],
        ]
    )
    await message.answer(
        "⭐ <b>CaloLaba PRO</b>\n\n"
        "• Розпізнавання страв по фото (AI)\n"
        "• Голосовий ввід їжі\n"
        "• Тижнева аналітика та рекомендації",
        reply_markup=kb,
    )


@dp.callback_query(F.data.in_({"buy_pro_month", "buy_pro_year"}))
async def cb_buy_pro(callback: types.CallbackQuery) -> None:
    user_id = callback.from_user.id if callback.from_user else 0
    is_year = callback.data == "buy_pro_year"
    amount = 1800 if is_year else 500
    days = 365 if is_year else 30
    title = "CaloLaba PRO (1 рік)" if is_year else "CaloLaba PRO (1 місяць)"
    payload = f"pro_{days}_{user_id}"
    link = await bot.create_invoice_link(
        title=title,
        description="Безліміт записів та мікроелементи",
        payload=payload,
        currency="XTR",
        prices=[{"label": title, "amount": amount}],
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="💳 Оплатити в Stars", url=link)]]
    )
    await callback.message.answer(f"Оберіть оплату для <b>{title}</b>:", reply_markup=kb)
    await callback.answer()


@dp.pre_checkout_query()
async def on_pre_checkout(pre_checkout_query: types.PreCheckoutQuery) -> None:
    await pre_checkout_query.answer(ok=True)


@dp.message(F.successful_payment)
async def on_successful_payment(message: types.Message) -> None:
    payload = (message.successful_payment.invoice_payload or "").strip()
    user_id = message.from_user.id if message.from_user else 0
    days = 365 if "_365_" in payload or payload.endswith("_year") else 30
    await set_pro(user_id, days=days)
    await message.answer(f"✅ Підписку <b>CaloLaba PRO</b> активовано на {days} днів!", reply_markup=main_kb())


@dp.message(F.text)
async def quick_food_text(message: types.Message) -> None:
    text = (message.text or "").strip()
    if not text or text.startswith("/"):
        return
    user_id = message.from_user.id if message.from_user else 0
    ok, msg = await add_food_entry(user_id, text)
    if ok:
        await message.answer(f"✅ Додано: <b>{text}</b>", reply_markup=main_kb())
    else:
        await message.answer(f"⚠️ {msg}", reply_markup=main_kb())
