import asyncio
import os
from datetime import date

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.types import Message, PreCheckoutQuery, ReplyKeyboardMarkup, KeyboardButton, WebAppInfo

from ai_nutrition import analyze_food_photo_ai, analyze_food_text_ai
from database import init_db, get_day_summary, add_food_entry, set_user_pro

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip()
if WEBAPP_URL and not WEBAPP_URL.startswith(("http://", "https://")):
    WEBAPP_URL = f"https://{WEBAPP_URL}"

ADMIN_IDS = {
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}

dp = Dispatcher()


def main_kb() -> ReplyKeyboardMarkup:
    buttons = []
    if WEBAPP_URL:
        buttons.append([KeyboardButton(text="🥗 Відкрити CaloLaba", web_app=WebAppInfo(url=WEBAPP_URL))])
    buttons.append([KeyboardButton(text="📊 Підсумок дня"), KeyboardButton(text="👑 ПРЕМІУМ")])
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


@dp.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "Вітаю у <b>CaloLaba</b>! Надішли текст страви (наприклад, <i>вівсянка 200 г</i>) "
        "або фото (доступно в PRO), щоб додати її в щоденник.",
        reply_markup=main_kb(),
    )


@dp.message(F.text == "📊 Підсумок дня")
async def on_summary(message: Message):
    uid = message.from_user.id
    data = await get_day_summary(uid, date.today().isoformat())
    t = data["totals"]
    u = data["user"]
    is_pro = u.get("is_pro") or (uid in ADMIN_IDS)
    text = (
        f"<b>Підсумок за {date.today().isoformat()}</b>\n"
        f"🔥 Калорії: <b>{round(t['kcal'])}</b> / {round(u['daily_kcal_goal'])} ккал\n"
        f"Б: {t['protein']} г · В: {t['carbs']} г · Ж: {t['fat']} г · Вол: {t['fiber']} г\n"
        f"💧 Вода: {t['water_ml']} / {u['water_goal_ml']} мл\n"
    )
    if is_pro:
        text += f"🍬 Цукор: {t['sugar']} г · 🧂 Сіль: {t['salt']} г"
    await message.answer(text, reply_markup=main_kb())


@dp.message(F.text == "👑 ПРЕМІУМ")
async def on_pro_info(message: Message):
    uid = message.from_user.id
    data = await get_day_summary(uid, date.today().isoformat())
    if data["user"].get("is_pro") or uid in ADMIN_IDS:
        await message.answer("✅ У тебе вже активна підписка <b>ПРЕМІУМ</b>!", reply_markup=main_kb())
    else:
        await message.answer(
            "👑 Оформити <b>ПРЕМІУМ</b> (цукор, сіль, безліміт AI-фотосканера) можна прямо в додатку CaloLaba.",
            reply_markup=main_kb(),
        )


@dp.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@dp.message(F.successful_payment)
async def on_successful_payment(message: Message):
    payload = message.successful_payment.invoice_payload or ""
    parts = payload.split("_")
    uid = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else message.from_user.id
    await set_user_pro(uid, True)
    await message.answer("🎉 Оплата успішна! <b>CaloLaba ПРЕМІУМ</b> активовано.", reply_markup=main_kb())


@dp.message(F.photo)
async def on_photo(message: Message, bot: Bot):
    uid = message.from_user.id
    data = await get_day_summary(uid, date.today().isoformat())
    if not data["user"].get("is_pro") and uid not in ADMIN_IDS:
        await message.answer("🔒 Розпізнавання страв по фото доступне в <b>PRO</b>.", reply_markup=main_kb())
        return
    photo = message.photo[-1]
    file = await bot.get_file(photo.file_id)
    buf = await bot.download_file(file.file_path)
    img_bytes = buf.read()
    res = await analyze_food_photo_ai(img_bytes, caption=message.caption or "")
    grams = float(res.get("grams") or 100)
    await add_food_entry(uid, {
        "log_date": date.today().isoformat(),
        "meal_type": "lunch",
        "name": res.get("title") or "Страва з фото",
        "portion_label": f"{int(grams)} г",
        "grams": grams,
        "kcal": float(res.get("calories") or 0),
        "protein": float(res.get("protein") or 0),
        "carbs": float(res.get("carbs") or 0),
        "fat": float(res.get("fat") or 0),
        "fiber": float(res.get("fiber") or 0),
        "sugar": float(res.get("sugar") or 0),
        "salt": float(res.get("salt") or 0),
        "source": "ai_photo",
    })
    await message.answer(
        f"✅ Додано: <b>{res.get('title')}</b> ({int(grams)} г)\n"
        f"🔥 {res.get('calories')} ккал · Б {res.get('protein')} · В {res.get('carbs')} · Ж {res.get('fat')}\n"
        f"💡 {res.get('advice', '')}",
        reply_markup=main_kb(),
    )


@dp.message(F.text)
async def on_text_food(message: Message):
    uid = message.from_user.id
    res = await analyze_food_text_ai(message.text)
    grams = float(res.get("grams") or 100)
    await add_food_entry(uid, {
        "log_date": date.today().isoformat(),
        "meal_type": "lunch",
        "name": res.get("title") or message.text,
        "portion_label": f"{int(grams)} г",
        "grams": grams,
        "kcal": float(res.get("calories") or 0),
        "protein": float(res.get("protein") or 0),
        "carbs": float(res.get("carbs") or 0),
        "fat": float(res.get("fat") or 0),
        "fiber": float(res.get("fiber") or 0),
        "sugar": float(res.get("sugar") or 0),
        "salt": float(res.get("salt") or 0),
        "source": "ai_text",
    })
    await message.answer(
        f"✅ Додано: <b>{res.get('title')}</b> ({int(grams)} г)\n"
        f"🔥 {res.get('calories')} ккал · Б {res.get('protein')} · В {res.get('carbs')} · Ж {res.get('fat')}\n"
        f"💡 {res.get('advice', '')}",
        reply_markup=main_kb(),
    )


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is not set")
    await init_db()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
