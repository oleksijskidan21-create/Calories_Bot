from datetime import date
import aiosqlite
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from database import DB_PATH
from locales import t


def setup_scheduler(bot):
    scheduler = AsyncIOScheduler(timezone="Europe/Kyiv")

    async def send_meal_reminder(meal_type: str, key: str):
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
                        await bot.send_message(u["user_id"], t(u["lang"], "rem_daily"))
                    except Exception:
                        pass

    async def send_premium_upsell():
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT user_id, lang FROM users WHERE is_premium = 0 AND onboarded = 1")
            users = await cur.fetchall()
            for u in users:
                try:
                    await bot.send_message(u["user_id"], t(u["lang"], "rem_upsell"))
                except Exception:
                    pass

    scheduler.add_job(send_meal_reminder, "cron", hour=9, minute=30, args=["breakfast", "rem_breakfast"])
    scheduler.add_job(send_meal_reminder, "cron", hour=14, minute=0, args=["lunch", "rem_lunch"])
    scheduler.add_job(send_meal_reminder, "cron", hour=19, minute=30, args=["dinner", "rem_dinner"])
    scheduler.add_job(send_daily_empty_reminder, "cron", hour=20, minute=45)
    scheduler.add_job(send_premium_upsell, "cron", day_of_week="wed,sat", hour=12, minute=0)

    scheduler.start()
    return scheduler
