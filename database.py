from datetime import datetime, timedelta, timezone
import aiosqlite

DB_PATH = "calories.db"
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
                INSERT INTO users (user_id, username, full_name, daily_goal, is_pro, created_at)
                VALUES (?, ?, ?, 2000, 0, ?)
                """,
                (user_id, username, full_name or "Користувач", now),
            )
            await db.commit()
            cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
        return dict(row)


async def set_pro(user_id: int, days: int = 30) -> None:
    until = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET is_pro = 1, pro_until = ? WHERE user_id = ?",
            (until, user_id),
        )
        await db.commit()


async def add_food_entry(user_id: int, payload: dict) -> tuple[bool, str]:
    user = await ensure_user(user_id)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = datetime.now(timezone.utc).isoformat()

    async with aiosqlite.connect(DB_PATH) as db:
        if not user["is_pro"]:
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


async def get_day_state(user_id: int) -> dict:
    user = await ensure_user(user_id)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM food_logs WHERE user_id = ? AND logged_date = ? ORDER BY id DESC",
            (user_id, today),
        )
        logs = [dict(r) for r in await cur.fetchall()]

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

    is_pro = bool(user["is_pro"])
    if not is_pro:
        for k in ("sugar", "sodium", "calcium", "magnesium"):
            totals[k] = None

    return {
        "user": user,
        "date": today,
        "daily_goal": user["daily_goal"],
        "is_pro": is_pro,
        "limit": None if is_pro else FREE_DAILY_LIMIT,
        "count": len(logs),
        "totals": totals,
        "logs": logs,
    }
