import asyncio
import os
from datetime import date

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import (
    Message,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
    PreCheckoutQuery,
)

from ai_nutrition import analyze_food_text_ai, analyze_food_photo_ai
from database import init_db, add_food_entry, set_user_pro

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip().rstrip("/")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


def build_webapp_kb(user_id: int) -> InlineKeyboardMarkup:
    url = f"{WEBAPP_URL}?user_id={user_id}" if WEBAPP_URL else f"https://example.com?user_id={user_id}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🥗 Відкрити CaloLaba", web_app=WebAppInfo(url=url))]
        ]
    )


@dp.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "Вітаю у <b>CaloLaba</b>! Натисни кнопку нижче, щоб відкрити щоденник харчування, "
        "або просто надішли мені фото чи текст страви.",
        parse_mode="HTML",
        reply_markup=build_webapp_kb(message.from_user.id),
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
    await wait_msg.edit_text(
        f"✅ Додано: <b>{entry['name']}</b> ({entry['portion_label']})\n"
        f"🔥 {round(entry['kcal'])} ккал · Б {entry['protein']} · В {entry['carbs']} · Ж {entry['fat']}\n"
        f"💡 {res.get('advice', '')}",
        parse_mode="HTML",
        reply_markup=build_webapp_kb(message.from_user.id),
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
    await wait_msg.edit_text(
        f"✅ Додано: <b>{entry['name']}</b> ({entry['portion_label']})\n"
        f"🔥 {round(entry['kcal'])} ккал · Б {entry['protein']} · В {entry['carbs']} · Ж {entry['fat']}\n"
        f"💡 {res.get('advice', '')}",
        parse_mode="HTML",
        reply_markup=build_webapp_kb(message.from_user.id),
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
