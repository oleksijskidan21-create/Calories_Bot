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

from database import add_food_entry, add_water, ensure_user, get_day_state, set_pro

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip()
ADMIN_IDS = {
    int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
}

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()


def get_webapp_url() -> str:
    url = os.getenv("WEBAPP_URL", WEBAPP_URL).strip()
    if url.startswith("https://") and "example.com" not in url:
        return url
    return ""


def main_kb() -> ReplyKeyboardMarkup:
    url = get_webapp_url()
    rows = []
    if url:
        rows.append([KeyboardButton(text="🥗 Щоденник калорій", web_app=WebAppInfo(url=url))])
    rows.append([KeyboardButton(text="📊 Сьогодні"), KeyboardButton(text="💧 +250 мл"), KeyboardButton(text="💎 PRO")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


@dp.message(Command("start"))
async def cmd_start(message: types.Message) -> None:
    await ensure_user(
        message.from_user.id,
        message.from_user.username or "",
        message.from_user.full_name or "",
    )
    url = get_webapp_url()
    extra = (
        "Відкрий Mini App кнопкою нижче або напиши страву текстом."
        if url
        else "⚠️ <b>WEBAPP_URL не налаштовано</b> у Railway Variables (має бути <code>https://...</code>)."
    )
    await message.answer(
        f"🥗 <b>CaloLaba — трекер калорій та КБЖУ</b>

{extra}",
        reply_markup=main_kb(),
    )


@dp.message(F.text == "💧 +250 мл")
async def cmd_water(message: types.Message) -> None:
    total = await add_water(message.from_user.id, 250)
    await message.answer(f"💧 Додано 250 мл води. Сьогодні: <b>{total} / 2000 мл</b>.", reply_markup=main_kb())


@dp.message(F.text == "📊 Сьогодні")
@dp.message(Command("today"))
async def cmd_today(message: types.Message) -> None:
    st = await get_day_state(message.from_user.id)
    t = st["totals"]
    micro = (
        f"Цукор: {t['sugar']}г • Сіль: {t['sodium']}мг • Ca: {t['calcium']}мг • Mg: {t['magnesium']}мг"
        if st["is_pro"]
        else "🔒 Мікроелементи доступні в PRO."
    )
    limit_str = "" if st["is_pro"] else f"/{st['limit']}"
    await message.answer(
        f"📅 <b>{st['date']}</b>
"
        f"🔥 <b>{t['calories']} / {st['daily_goal']} ккал</b>
"
        f"Б: {t['protein']}г • Ж: {t['fat']}г • В: {t['carbs']}г
"
        f"💧 Вода: {st['water_ml']} / {st['water_goal_ml']} мл
"
        f"Записів: {st['count']}{limit_str}
"
        f"{micro}",
        reply_markup=main_kb(),
    )


@dp.message(F.text == "💎 PRO")
@dp.message(Command("pro"))
async def cmd_pro(message: types.Message) -> None:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⭐ 1 місяць — 500 XTR", callback_data="buy_pro_30")],
            [InlineKeyboardButton(text="⭐ 1 рік — 1800 XTR", callback_data="buy_pro_365")],
        ]
    )
    await message.answer(
        "💎 <b>CaloLaba PRO</b>
"
        "• Безліміт записів на день
"
        "• Цукор, сіль, кальцій і магній
"
        "• Оплата через Telegram Stars",
        reply_markup=kb,
    )


@dp.callback_query(F.data.in_({"buy_pro_30", "buy_pro_365"}))
async def cb_buy_pro(callback: types.CallbackQuery) -> None:
    is_year = callback.data == "buy_pro_365"
    amount = 1800 if is_year else 500
    days = 365 if is_year else 30
    title = "CaloLaba PRO (1 рік)" if is_year else "CaloLaba PRO (1 місяць)"
    await callback.message.answer_invoice(
        title=title,
        description="Безліміт записів та мікроелементи",
        payload=f"pro_{days}_{callback.from_user.id}",
        currency="XTR",
        prices=[LabeledPrice(label=title, amount=amount)],
    )
    await callback.answer()


@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery) -> None:
    await query.answer(ok=True)


@dp.message(F.successful_payment)
async def on_successful_payment(message: types.Message) -> None:
    payload = message.successful_payment.invoice_payload or ""
    days = 365 if "_365_" in payload else 30
    await set_pro(message.from_user.id, days=days)
    await message.answer(f"✅ Оплату отримано! PRO активовано на {days} днів.", reply_markup=main_kb())


@dp.message(Command("grant_pro"))
async def cmd_grant_pro(message: types.Message) -> None:
    if ADMIN_IDS and message.from_user.id not in ADMIN_IDS:
        await message.answer("⛔ Недостатньо прав.")
        return
    parts = (message.text or "").split()
    target_id = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else message.from_user.id
    days = int(parts[2]) if len(parts) > 2 and parts[2].lstrip("-").isdigit() else 30
    res = await set_pro(target_id, days=days)
    status = f"PRO на {days} дн." if res["is_pro"] else "FREE (знято)"
    await message.answer(f"✅ Користувачу <code>{target_id}</code> встановлено: <b>{status}</b>.")


@dp.message(F.text & ~F.text.startswith("/"))
async def quick_food_text(message: types.Message) -> None:
    if message.text in {"📊 Сьогодні", "💧 +250 мл", "💎 PRO"}:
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
        await message.answer(f"⚠️ {msg}
Натисни <b>💎 PRO</b>.")
        return
    await message.answer("✅ Додано запис (150 ккал). Уточнити КБЖУ можна в Mini App.", reply_markup=main_kb())
