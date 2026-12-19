import os
from datetime import date
import aiosqlite
from aiogram.types import FSInputFile
from database import DB_PATH
from locales import t

try:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
except Exception:  # pragma: no cover
    AsyncIOScheduler = None

STICKER_DIR = os.getenv("STICKER_DIR", "static/stickers").strip()
FALLBACK_SHEET = os.getenv("STICKER_SHEET_PATH", "1000017956.png").strip()

STICKER_IDS = {
    "breakfast": os.getenv("STICKER_BREAKFAST", "").strip(),
    "lunch": os.getenv("STICKER_LUNCH", "").strip(),
    "dinner": os.getenv("STICKER_DINNER", "").strip(),
    "daily": os.getenv("STICKER_DAILY", "").strip(),
    "upsell": os.getenv("STICKER_UPSELL", "").strip(),
}

STICKER_FILES = {
    "breakfast": os.path.join(STICKER_DIR, "breakfast.png"),
    "lunch": os.path.join(STICKER_DIR, "lunch.png"),
    "dinner": os.path.join(STICKER_DIR, "dinner.png"),
    "daily": os.path.join(STICKER_DIR, "daily.png"),
    "upsell": os.path.join(STICKER_DIR, "upsell.png"),
}


async def _send_sticker_for_event(bot, user_id: int, event_key: str) -> None:
    file_id = STICKER_IDS.get(event_key, "")
    if file_id:
        try:
            await bot.send_sticker(user_id, file_id)
            return
        except Exception:
            pass

    file_path = STICKER_FILES.get(event_key, "")
    if file_path and os.path.exists(file_path):
        try:
            await bot.send_photo(user_id, FSInputFile(file_path))
            return
        except Exception:
            pass

    if FALLBACK_SHEET and os.path.exists(FALLBACK_SHEET):
        try:
            await bot.send_photo(user_id, FSInputFile(FALLBACK_SHEET))
        except Exception:
            pass


def setup_scheduler(bot):
    if AsyncIOScheduler is None:
        return None

    scheduler = AsyncIOScheduler(timezone="Europe/Kyiv")

    async def send_meal_reminder(meal_type: str, key: str, event_key: str):
        today = date.today().isoformat()
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT user_id, lang FROM users WHERE onboarded = 1")
            users = await cur.fetchall()
            for u in users:
                c2 = await db.execute(
                    "SELECT COUNT(*) FROM food_logs WHERE user_id = ? AND log_date = ? AND meal_type = ?",
                    (u["user_id"], today, meal_type),
                )
                if (await c2.fetchone())[0] == 0:
                    try:
                        await _send_sticker_for_event(bot, u["user_id"], event_key)
                        await bot.send_message(u["user_id"], t(u["lang"], key))
                    except Exception:
                        pass

    async def send_daily_empty_reminder():
        today = date.today().isoformat()
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT user_id, lang FROM users WHERE onboarded = 1")
            users = await cur.fetchall()
            for u in users:
                c2 = await db.execute(
                    "SELECT COUNT(*) FROM food_logs WHERE user_id = ? AND log_date = ?",
                    (u["user_id"], today),
                )
                if (await c2.fetchone())[0] == 0:
                    try:
                        await _send_sticker_for_event(bot, u["user_id"], "daily")
                        await bot.send_message(u["user_id"], t(u["lang"], "rem_daily"))
                    except Exception:
                        pass

    async def send_premium_upsell():
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT user_id, lang FROM users WHERE is_premium = 0 AND onboarded = 1"
            )
            users = await cur.fetchall()
            for u in users:
                try:
                    await _send_sticker_for_event(bot, u["user_id"], "upsell")
                    await bot.send_message(u["user_id"], t(u["lang"], "rem_upsell"))
                except Exception:
                    pass

    scheduler.add_job(
        send_meal_reminder, "cron", hour=9, minute=30, args=["breakfast", "rem_breakfast", "breakfast"]
    )
    scheduler.add_job(
        send_meal_reminder, "cron", hour=14, minute=0, args=["lunch", "rem_lunch", "lunch"]
    )
    scheduler.add_job(
        send_meal_reminder, "cron", hour=19, minute=30, args=["dinner", "rem_dinner", "dinner"]
    )
    scheduler.add_job(send_daily_empty_reminder, "cron", hour=20, minute=45)
    scheduler.add_job(send_premium_upsell, "cron", day_of_week="wed,sat", hour=12, minute=0)
    scheduler.start()
    return scheduler
