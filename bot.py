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

from database import ensure_user, get_today_summary, get_user_profile, add_quick_food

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
        f"🥗 <b>CaloLaba — трекер калорій та КБЖУ</b>\n\n{extra}",
        reply_markup=main_kb(),
    )


@dp.message(F.text == "📊 Сьогодні")
@dp.message(Command("today"))
async def cmd_today(message: types.Message) -> None:
    summary = await get_today_summary(message.from_user.id)
    profile = await get_user_profile(message.from_user.id)
    goal = profile.get("daily_calories", 2000) if profile else 2000
    water = summary.get("water_ml", 0)
    await message.answer(
        f"📊 <b>Сьогодні:</b>\n"
        f"🔥 Калорії: <b>{summary.get('calories', 0):.0f} / {goal}</b> ккал\n"
        f"🥩 Білки: <b>{summary.get('protein', 0):.1f}</b> г\n"
        f"🥑 Жири: <b>{summary.get('fat', 0):.1f}</b> г\n"
        f"🍞 Вуглеводи: <b>{summary.get('carbs', 0):.1f}</b> г\n"
        f"💧 Вода: <b>{water}</b> мл",
        reply_markup=main_kb(),
    )


@dp.message(F.text == "⭐ PRO")
@dp.message(Command("pro"))
async def cmd_pro(message: types.Message) -> None:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⭐ Підписка на місяць", callback_data="buy_pro_month")],
            [InlineKeyboardButton(text="💎 Підписка на рік", callback_data="buy_pro_year")],
        ]
    )
    await message.answer(
        "⭐ <b>CaloLaba PRO</b>\n\n"
        "• Розпізнавання страв по фото (AI)\n"
        "• Голосовий ввід їжі\n"
        "• Тижнева аналітика та рекомендації",
        reply_markup=kb,
    )


@dp.message(F.text)
async def quick_food_text(message: types.Message) -> None:
    text = (message.text or "").strip()
    if not text or text.startswith("/"):
        return
    res = await add_quick_food(message.from_user.id, text)
    if res:
        await message.answer(
            f"✅ Додано: <b>{res['name']}</b>\n"
            f"🔥 {res['calories']:.0f} ккал | Б: {res['protein']:.1f} г | Ж: {res['fat']:.1f} г | В: {res['carbs']:.1f} г",
            reply_markup=main_kb(),
        )
    else:
        await message.answer(
            "Не вдалося розпізнати страву. Спробуй написати, наприклад: <i>вівсянка 200г з бананом</i>.",
            reply_markup=main_kb(),
        )
