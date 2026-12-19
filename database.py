import os
from datetime import datetime, date
import aiosqlite

DB_PATH = os.getenv("CALOLABA_DB_PATH", "calolaba.db")


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                daily_kcal_goal REAL DEFAULT 2150,
                protein_goal REAL DEFAULT 148,
                carbs_goal REAL DEFAULT 228,
                fat_goal REAL DEFAULT 66.9,
                fiber_goal REAL DEFAULT 27.5,
                sugar_goal REAL DEFAULT 50,
                salt_goal REAL DEFAULT 5,
                water_goal_ml INTEGER DEFAULT 2000,
                is_pro INTEGER DEFAULT 0,
                streak_days INTEGER DEFAULT 1,
                last_active_date TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS food_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                log_date TEXT NOT NULL,
                meal_type TEXT NOT NULL, -- breakfast, snack1, lunch, snack2, dinner, snack3
                name TEXT NOT NULL,
                portion_label TEXT DEFAULT '100 г',
                grams REAL DEFAULT 100,
                kcal REAL DEFAULT 0,
                protein REAL DEFAULT 0,
                carbs REAL DEFAULT 0,
                fat REAL DEFAULT 0,
                fiber REAL DEFAULT 0,
                sugar REAL DEFAULT 0,
                salt REAL DEFAULT 0,
                source TEXT DEFAULT 'manual', -- manual, barcode, camera, ai
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS my_dishes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                portion_label TEXT DEFAULT '100 г',
                grams REAL DEFAULT 100,
                kcal REAL DEFAULT 0,
                protein REAL DEFAULT 0,
                carbs REAL DEFAULT 0,
                fat REAL DEFAULT 0,
                fiber REAL DEFAULT 0,
                sugar REAL DEFAULT 0,
                salt REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                log_date TEXT NOT NULL,
                title TEXT NOT NULL,
                minutes INTEGER DEFAULT 30,
                kcal_burned REAL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS water_logs (
                user_id INTEGER NOT NULL,
                log_date TEXT NOT NULL,
                amount_ml INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, log_date)
            );
            """
        )
        await db.commit()


async def get_or_create_user(user_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        if not row:
            today_str = date.today().isoformat()
            await db.execute(
                "INSERT INTO users (user_id, last_active_date) VALUES (?, ?)",
                (user_id, today_str),
            )
            await db.commit()
            cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
        return dict(row)


async def get_day_summary(user_id: int, log_date: str) -> dict:
    user = await get_or_create_user(user_id)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM food_entries WHERE user_id = ? AND log_date = ? ORDER BY id ASC",
            (user_id, log_date),
        )
        entries = [dict(r) for r in await cur.fetchall()]

        cur = await db.execute(
            "SELECT * FROM activity_logs WHERE user_id = ? AND log_date = ? ORDER BY id ASC",
            (user_id, log_date),
        )
        activities = [dict(r) for r in await cur.fetchall()]

        cur = await db.execute(
            "SELECT amount_ml FROM water_logs WHERE user_id = ? AND log_date = ?",
            (user_id, log_date),
        )
        wrow = await cur.fetchone()
        water_ml = int(wrow["amount_ml"]) if wrow else 0

    totals = {
        "kcal": round(sum(float(e["kcal"]) for e in entries), 1),
        "protein": round(sum(float(e["protein"]) for e in entries), 1),
        "carbs": round(sum(float(e["carbs"]) for e in entries), 1),
        "fat": round(sum(float(e["fat"]) for e in entries), 1),
        "fiber": round(sum(float(e["fiber"]) for e in entries), 1),
        "sugar": round(sum(float(e["sugar"]) for e in entries), 1),
        "salt": round(sum(float(e["salt"]) for e in entries), 1),
        "activity_kcal": round(sum(float(a["kcal_burned"]) for a in activities), 1),
        "water_ml": water_ml,
    }

    meals_order = ["breakfast", "snack1", "lunch", "snack2", "dinner", "snack3"]
    grouped = {m: [] for m in meals_order}
    for e in entries:
        mt = e["meal_type"] if e["meal_type"] in grouped else "breakfast"
        grouped[mt].append(e)

    return {
        "date": log_date,
        "user": user,
        "totals": totals,
        "meals": grouped,
        "activities": activities,
    }


async def add_food_entry(user_id: int, data: dict) -> int:
    now = datetime.utcnow().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """INSERT INTO food_entries
               (user_id, log_date, meal_type, name, portion_label, grams, kcal, protein, carbs, fat, fiber, sugar, salt, source, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                user_id,
                data["log_date"],
                data.get("meal_type", "breakfast"),
                data["name"].strip(),
                data.get("portion_label", f"{data.get('grams', 100)} г"),
                float(data.get("grams", 100)),
                float(data.get("kcal", 0)),
                float(data.get("protein", 0)),
                float(data.get("carbs", 0)),
                float(data.get("fat", 0)),
                float(data.get("fiber", 0)),
                float(data.get("sugar", 0)),
                float(data.get("salt", 0)),
                data.get("source", "manual"),
                now,
            ),
        )
        await db.commit()
        return int(cur.lastrowid)


async def bulk_delete_entries(user_id: int, entry_ids: list[int]) -> int:
    if not entry_ids:
        return 0
    placeholders = ",".join("?" for _ in entry_ids)
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            f"DELETE FROM food_entries WHERE user_id = ? AND id IN ({placeholders})",
            (user_id, *entry_ids),
        )
        await db.commit()
        return cur.rowcount


async def bulk_move_entries(user_id: int, entry_ids: list[int], target_meal_type: str, target_date: str | None = None) -> int:
    if not entry_ids:
        return 0
    placeholders = ",".join("?" for _ in entry_ids)
    async with aiosqlite.connect(DB_PATH) as db:
        if target_date:
            cur = await db.execute(
                f"UPDATE food_entries SET meal_type = ?, log_date = ? WHERE user_id = ? AND id IN ({placeholders})",
                (target_meal_type, target_date, user_id, *entry_ids),
            )
        else:
            cur = await db.execute(
                f"UPDATE food_entries SET meal_type = ? WHERE user_id = ? AND id IN ({placeholders})",
                (target_meal_type, user_id, *entry_ids),
            )
        await db.commit()
        return cur.rowcount


async def bulk_copy_entries(user_id: int, entry_ids: list[int], target_meal_type: str, target_date: str) -> int:
    if not entry_ids:
        return 0
    now = datetime.utcnow().isoformat()
    placeholders = ",".join("?" for _ in entry_ids)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            f"SELECT * FROM food_entries WHERE user_id = ? AND id IN ({placeholders})",
            (user_id, *entry_ids),
        )
        rows = await cur.fetchall()
        for r in rows:
            await db.execute(
                """INSERT INTO food_entries
                   (user_id, log_date, meal_type, name, portion_label, grams, kcal, protein, carbs, fat, fiber, sugar, salt, source, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    user_id, target_date, target_meal_type, r["name"], r["portion_label"],
                    r["grams"], r["kcal"], r["protein"], r["carbs"], r["fat"],
                    r["fiber"], r["sugar"], r["salt"], r["source"], now,
                ),
            )
        await db.commit()
        return len(rows)


async def bulk_save_to_my_dishes(user_id: int, entry_ids: list[int]) -> int:
    if not entry_ids:
        return 0
    placeholders = ",".join("?" for _ in entry_ids)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            f"SELECT * FROM food_entries WHERE user_id = ? AND id IN ({placeholders})",
            (user_id, *entry_ids),
        )
        rows = await cur.fetchall()
        for r in rows:
            await db.execute(
                """INSERT INTO my_dishes
                   (user_id, name, portion_label, grams, kcal, protein, carbs, fat, fiber, sugar, salt)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    user_id, r["name"], r["portion_label"], r["grams"],
                    r["kcal"], r["protein"], r["carbs"], r["fat"],
                    r["fiber"], r["sugar"], r["salt"],
                ),
            )
        await db.commit()
        return len(rows)


async def add_activity(user_id: int, log_date: str, title: str, minutes: int, kcal_burned: float) -> int:
    now = datetime.utcnow().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """INSERT INTO activity_logs (user_id, log_date, title, minutes, kcal_burned, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (user_id, log_date, title.strip(), int(minutes), float(kcal_burned), now),
        )
        await db.commit()
        return int(cur.lastrowid)


async def add_water(user_id: int, log_date: str, delta_ml: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT amount_ml FROM water_logs WHERE user_id = ? AND log_date = ?",
            (user_id, log_date),
        )
        row = await cur.fetchone()
        new_val = max(0, (int(row[0]) if row else 0) + int(delta_ml))
        await db.execute(
            """INSERT INTO water_logs (user_id, log_date, amount_ml)
               VALUES (?, ?, ?)
               ON CONFLICT(user_id, log_date) DO UPDATE SET amount_ml = excluded.amount_ml""",
            (user_id, log_date, new_val),
        )
        await db.commit()
        return new_val


async def set_user_pro(user_id: int, is_pro: bool) -> None:
    await get_or_create_user(user_id)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET is_pro = ? WHERE user_id = ?", (1 if is_pro else 0, user_id))
        await db.commit()
