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
    PreCheckoutQuery,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from database import add_food_entry, ensure_user, get_day_state, set_pro

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://example.com").strip()
ADMIN_IDS = {
    int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
}

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()


def main_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🥗 Щоденник калорій", web_app=WebAppInfo(url=WEBAPP_URL))],
            [KeyboardButton(text="📊 Сьогодні"), KeyboardButton(text="💎 PRO (Stars)")],
        ],
        resize_keyboard=True,
    )


@dp.message(Command("start"))
async def cmd_start(message: types.Message) -> None:
    await ensure_user(
        message.from_user.id,
        message.from_user.username or "",
        message.from_user.full_name or "",
    )
    await message.answer(
        "🥗 <b>Привіт! Це твій бот для калорій і КБЖУ.</b>\n\n"
        "Напиши страву текстом (наприклад: <i>«вівсянка 250 г, 320 ккал»</i>) "
        "або відкрий Mini App кнопкою нижче.",
        reply_markup=main_kb(),
    )


@dp.message(F.text == "📊 Сьогодні")
@dp.message(Command("today"))
async def cmd_today(message: types.Message) -> None:
    st = await get_day_state(message.from_user.id)
    t = st["totals"]
    micro = (
        f"Цукор: {t['sugar']}г • Сіль: {t['sodium']}мг • Ca: {t['calcium']}мг • Mg: {t['magnesium']}мг"
        if st["is_pro"]
        else "🔒 Мікроелементи (цукор, сіль, кальцій, магній) доступні в PRO."
    )
    limit_str = "" if st["is_pro"] else f"/{st['limit']}"
    await message.answer(
        f"📅 <b>{st['date']}</b>\n"
        f"🔥 <b>{t['calories']} / {st['daily_goal']} ккал</b>\n"
        f"Б: {t['protein']}г • Ж: {t['fat']}г • В: {t['carbs']}г\n"
        f"Записів: {st['count']}{limit_str}\n"
        f"{micro}",
        reply_markup=main_kb(),
    )


@dp.message(F.text == "💎 PRO (Stars)")
@dp.message(Command("pro"))
async def cmd_pro(message: types.Message) -> None:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⭐ Купити PRO (30 днів — 100 XTR)", callback_data="buy_pro_30")],
        ]
    )
    await message.answer(
        "💎 <b>PRO-доступ</b>\n"
        "• Безліміт записів їжі на день\n"
        "• Цукор, сіль, кальцій і магній\n"
        "• Оплата через Telegram Stars",
        reply_markup=kb,
    )


@dp.callback_query(F.data == "buy_pro_30")
async def cb_buy_pro(callback: types.CallbackQuery) -> None:
    await callback.message.answer_invoice(
        title="Calories PRO (30 днів)",
        description="Безліміт записів та мікроелементи",
        payload="pro_30_days",
        currency="XTR",
        prices=[LabeledPrice(label="PRO 30 днів", amount=100)],
    )
    await callback.answer()


@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery) -> None:
    await query.answer(ok=True)


@dp.message(F.successful_payment)
async def on_successful_payment(message: types.Message) -> None:
    await set_pro(message.from_user.id, days=30)
    await message.answer("✅ Оплату отримано! PRO активовано на 30 днів.", reply_markup=main_kb())


@dp.message(F.text & ~F.text.startswith("/"))
async def quick_food_text(message: types.Message) -> None:
    if message.text in {"📊 Сьогодні", "💎 PRO (Stars)"}:
        return
    ok, msg = await add_food_entry(
        message.from_user.id,
        {
            "title": message.text.strip()[:80],
            "grams": 100,
            "calories": 150,
            "protein": 5,
            "fat": 4,
            "carbs": 20,
        },
    )
    if not ok:
        await message.answer(f"⚠️ {msg}\nНатисни <b>💎 PRO (Stars)</b>.")
        return
    await message.answer("✅ Додано тестовий запис (150 ккал). Уточнити КБЖУ можна в Mini App.")


@dp.message(Command("stats"))
async def cmd_stats(message: types.Message) -> None:
    if ADMIN_IDS and message.from_user.id not in ADMIN_IDS:
        await message.answer("⛔ Недостатньо прав.")
        return
    st = await get_day_state(message.from_user.id)
    await message.answer(f"👤 ID: <code>{message.from_user.id}</code> • PRO: {st['is_pro']}")
