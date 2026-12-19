import os
from datetime import datetime, timedelta, timezone
import aiosqlite

DB_PATH = os.getenv("DB_PATH", "calories.db")
FREE_DAILY_LIMIT = 10


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT '',
                full_name TEXT DEFAULT '',
                daily_goal INTEGER DEFAULT 2000,
                water_ml INTEGER DEFAULT 0,
                is_pro INTEGER DEFAULT 0,
                pro_until TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS food_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                grams REAL DEFAULT 100,
                calories REAL NOT NULL,
                protein REAL DEFAULT 0,
                fat REAL DEFAULT 0,
                carbs REAL DEFAULT 0,
                sugar REAL DEFAULT 0,
                sodium REAL DEFAULT 0,
                calcium REAL DEFAULT 0,
                magnesium REAL DEFAULT 0,
                logged_date TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        # М'яка міграція для існуючої бази
        cur = await db.execute("PRAGMA table_info(users)")
        cols = {row[1] for row in await cur.fetchall()}
        if "water_ml" not in cols:
            await db.execute("ALTER TABLE users ADD COLUMN water_ml INTEGER DEFAULT 0")
        await db.commit()


async def ensure_user(user_id: int, username: str = "", full_name: str = "") -> dict:
    now = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        if not row:
            await db.execute(
                """
                INSERT INTO users (user_id, username, full_name, daily_goal, water_ml, is_pro, created_at)
                VALUES (?, ?, ?, 2000, 0, 0, ?)
                """,
                (user_id, username, full_name or "Користувач", now),
            )
            await db.commit()
            cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
        return dict(row)


async def is_user_pro(user: dict) -> bool:
    if not user.get("is_pro"):
        return False
    pro_until = user.get("pro_until")
    if not pro_until:
        return True
    try:
        dt = datetime.fromisoformat(pro_until)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt > datetime.now(timezone.utc)
    except Exception:
        return True


async def set_pro(user_id: int, days: int = 30) -> dict:
    await ensure_user(user_id)
    if days <= 0:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE users SET is_pro = 0, pro_until = NULL WHERE user_id = ?",
                (user_id,),
            )
            await db.commit()
        return {"is_pro": False, "pro_until": None}

    until = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET is_pro = 1, pro_until = ? WHERE user_id = ?",
            (until, user_id),
        )
        await db.commit()
    return {"is_pro": True, "pro_until": until}


async def add_water(user_id: int, ml: int = 250) -> int:
    user = await ensure_user(user_id)
    new_val = max(0, int(user.get("water_ml") or 0) + int(ml))
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET water_ml = ? WHERE user_id = ?",
            (new_val, user_id),
        )
        await db.commit()
    return new_val


async def set_daily_goal(user_id: int, goal: int) -> int:
    await ensure_user(user_id)
    safe_goal = max(800, min(10000, int(goal)))
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET daily_goal = ? WHERE user_id = ?",
            (safe_goal, user_id),
        )
        await db.commit()
    return safe_goal


async def add_food_entry(user_id: int, payload: dict) -> tuple[bool, str]:
    user = await ensure_user(user_id)
    pro = await is_user_pro(user)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = datetime.now(timezone.utc).isoformat()

    async with aiosqlite.connect(DB_PATH) as db:
        if not pro:
            cur = await db.execute(
                "SELECT COUNT(*) FROM food_logs WHERE user_id = ? AND logged_date = ?",
                (user_id, today),
            )
            count = (await cur.fetchone())[0]
            if count >= FREE_DAILY_LIMIT:
                return False, f"Досягнуто ліміт {FREE_DAILY_LIMIT} записів на день у безкоштовному тарифі."

        await db.execute(
            """
            INSERT INTO food_logs (
                user_id, title, grams, calories, protein, fat, carbs,
                sugar, sodium, calcium, magnesium, logged_date, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                payload["title"],
                float(payload.get("grams", 100)),
                float(payload.get("calories", 0)),
                float(payload.get("protein", 0)),
                float(payload.get("fat", 0)),
                float(payload.get("carbs", 0)),
                float(payload.get("sugar", 0)),
                float(payload.get("sodium", 0)),
                float(payload.get("calcium", 0)),
                float(payload.get("magnesium", 0)),
                today,
                now,
            ),
        )
        await db.commit()
    return True, "ok"


async def delete_food_entry(user_id: int, entry_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "DELETE FROM food_logs WHERE id = ? AND user_id = ?",
            (entry_id, user_id),
        )
        await db.commit()
        return cur.rowcount > 0


async def get_day_state(user_id: int) -> dict:
    user = await ensure_user(user_id)
    pro = await is_user_pro(user)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM food_logs WHERE user_id = ? AND logged_date = ? ORDER BY id DESC",
            (user_id, today),
        )
        logs = [dict(r) for r in await cur.fetchall()]

        # Останні 7 днів для міні-стрічки
        week_start = (datetime.now(timezone.utc) - timedelta(days=6)).strftime("%Y-%m-%d")
        cur_w = await db.execute(
            """
            SELECT logged_date, COALESCE(SUM(calories), 0) as kcal
            FROM food_logs
            WHERE user_id = ? AND logged_date >= ?
            GROUP BY logged_date
            ORDER BY logged_date ASC
            """,
            (user_id, week_start),
        )
        week_map = {r["logged_date"]: round(float(r["kcal"]), 1) for r in await cur_w.fetchall()}

    week = []
    for i in range(6, -1, -1):
        d_str = (datetime.now(timezone.utc) - timedelta(days=i)).strftime("%Y-%m-%d")
        week.append({"date": d_str, "calories": week_map.get(d_str, 0)})

    totals = {
        "calories": round(sum(x["calories"] for x in logs), 1),
        "protein": round(sum(x["protein"] for x in logs), 1),
        "fat": round(sum(x["fat"] for x in logs), 1),
        "carbs": round(sum(x["carbs"] for x in logs), 1),
        "sugar": round(sum(x["sugar"] for x in logs), 1),
        "sodium": round(sum(x["sodium"] for x in logs), 1),
        "calcium": round(sum(x["calcium"] for x in logs), 1),
        "magnesium": round(sum(x["magnesium"] for x in logs), 1),
    }

    if not pro:
        for k in ("sugar", "sodium", "calcium", "magnesium"):
            totals[k] = None

    return {
        "user": user,
        "date": today,
        "daily_goal": user["daily_goal"],
        "water_ml": int(user.get("water_ml") or 0),
        "water_goal_ml": 2000,
        "is_pro": pro,
        "pro_until": user.get("pro_until"),
        "limit": None if pro else FREE_DAILY_LIMIT,
        "count": len(logs),
        "totals": totals,
        "week": week,
        "logs": logs,
    }
