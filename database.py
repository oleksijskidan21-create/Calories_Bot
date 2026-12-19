import os
import secrets
from datetime import datetime, timedelta, timezone
import aiosqlite
import asyncpg

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

SQLITE_PATH = os.getenv("DB_PATH", "calorie_app.db").strip()
USE_PG = bool(DATABASE_URL)
_pg_pool: asyncpg.Pool | None = None


def _convert_sql(sql: str) -> str:
    if not USE_PG:
        return sql
    out = []
    idx = 1
    for ch in sql:
        if ch == "?":
            out.append(f"${idx}")
            idx += 1
        else:
            out.append(ch)
    return "".join(out)


async def _get_pool() -> asyncpg.Pool:
    global _pg_pool
    if _pg_pool is None:
        _pg_pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=5)
    return _pg_pool


async def execute(sql: str, params: tuple = ()) -> None:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            await conn.execute(_convert_sql(sql), *params)
    else:
        async with aiosqlite.connect(SQLITE_PATH) as db:
            await db.execute(sql, params)
            await db.commit()


async def execute_insert(sql: str, params: tuple = ()) -> int:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            q = _convert_sql(sql)
            if "RETURNING" not in q.upper():
                q = q.rstrip().rstrip(";") + " RETURNING id"
            val = await conn.fetchval(q, *params)
            return int(val)
    else:
        async with aiosqlite.connect(SQLITE_PATH) as db:
            cur = await db.execute(sql, params)
            await db.commit()
            return int(cur.lastrowid)


async def fetch_one(sql: str, params: tuple = ()) -> dict | None:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(_convert_sql(sql), *params)
            return dict(row) if row else None
    else:
        async with aiosqlite.connect(SQLITE_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(sql, params)
            row = await cur.fetchone()
            return dict(row) if row else None


async def fetch_all(sql: str, params: tuple = ()) -> list[dict]:
    if USE_PG:
        pool = await _get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(_convert_sql(sql), *params)
            return [dict(r) for r in rows]
    else:
        async with aiosqlite.connect(SQLITE_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(sql, params)
            rows = await cur.fetchall()
            return [dict(r) for r in rows]


def calculate_kbju(
    gender: str,
    age: int,
    height: float,
    weight: float,
    activity: str,
    goal: str,
    diet: str,
) -> dict:
    if gender == "m":
        bmr = 10 * weight + 6.25 * height - 5 * age + 5
    else:
        bmr = 10 * weight + 6.25 * height - 5 * age - 161

    act_mult = {
        "low": 1.2,
        "light": 1.375,
        "med": 1.55,
        "high": 1.725,
    }.get(activity, 1.375)
    tdee = bmr * act_mult

    if goal == "lose":
        calories = tdee * 0.85
    elif goal == "gain":
        calories = tdee * 1.15
    else:
        calories = tdee

    calories = max(1200, round(calories))

    if diet == "hp":
        p_ratio, f_ratio, c_ratio = 0.35, 0.25, 0.40
    elif diet == "keto":
        p_ratio, f_ratio, c_ratio = 0.25, 0.65, 0.10
    else:
        p_ratio, f_ratio, c_ratio = 0.30, 0.30, 0.40

    return {
        "target_calories": calories,
        "target_protein": round((calories * p_ratio) / 4, 1),
        "target_fat": round((calories * f_ratio) / 9, 1),
        "target_carbs": round((calories * c_ratio) / 4, 1),
    }


async def init_db() -> None:
    if USE_PG:
        stmts = [
            """CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                username TEXT DEFAULT '',
                lang TEXT DEFAULT 'uk',
                gender TEXT DEFAULT 'm',
                age INTEGER DEFAULT 28,
                height DOUBLE PRECISION DEFAULT 175,
                weight DOUBLE PRECISION DEFAULT 75,
                activity TEXT DEFAULT 'light',
                goal TEXT DEFAULT 'keep',
                diet TEXT DEFAULT 'std',
                target_calories INTEGER DEFAULT 2150,
                target_protein DOUBLE PRECISION DEFAULT 148,
                target_fat DOUBLE PRECISION DEFAULT 67,
                target_carbs DOUBLE PRECISION DEFAULT 228,
                is_premium INTEGER DEFAULT 0,
                premium_until TEXT,
                onboarded INTEGER DEFAULT 0,
                sleep_sync_token TEXT,
                created_at TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS products (
                id SERIAL PRIMARY KEY,
                barcode TEXT,
                name_uk TEXT NOT NULL,
                name_en TEXT NOT NULL,
                calories DOUBLE PRECISION NOT NULL,
                protein DOUBLE PRECISION NOT NULL,
                fat DOUBLE PRECISION NOT NULL,
                carbs DOUBLE PRECISION NOT NULL,
                sugar DOUBLE PRECISION DEFAULT 0,
                salt DOUBLE PRECISION DEFAULT 0,
                calcium DOUBLE PRECISION DEFAULT 0,
                magnesium DOUBLE PRECISION DEFAULT 0,
                owner_id BIGINT DEFAULT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS food_logs (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                log_date TEXT NOT NULL,
                meal_type TEXT NOT NULL,
                name_uk TEXT NOT NULL,
                name_en TEXT NOT NULL,
                grams DOUBLE PRECISION NOT NULL,
                calories DOUBLE PRECISION NOT NULL,
                protein DOUBLE PRECISION NOT NULL,
                fat DOUBLE PRECISION NOT NULL,
                carbs DOUBLE PRECISION NOT NULL,
                sugar DOUBLE PRECISION DEFAULT 0,
                salt DOUBLE PRECISION DEFAULT 0,
                calcium DOUBLE PRECISION DEFAULT 0,
                magnesium DOUBLE PRECISION DEFAULT 0,
                created_at TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS sleep_logs (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                log_date TEXT NOT NULL,
                hours DOUBLE PRECISION NOT NULL,
                quality TEXT DEFAULT 'good',
                source TEXT DEFAULT 'manual',
                created_at TEXT NOT NULL
            )""",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS sleep_sync_token TEXT",
            "ALTER TABLE sleep_logs ADD COLUMN IF NOT EXISTS source TEXT DEFAULT 'manual'",
        ]
        for s in stmts:
            await execute(s)
    else:
        async with aiosqlite.connect(SQLITE_PATH) as db:
            await db.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT DEFAULT '',
                    lang TEXT DEFAULT 'uk',
                    gender TEXT DEFAULT 'm',
                    age INTEGER DEFAULT 28,
                    height REAL DEFAULT 175,
                    weight REAL DEFAULT 75,
                    activity TEXT DEFAULT 'light',
                    goal TEXT DEFAULT 'keep',
                    diet TEXT DEFAULT 'std',
                    target_calories INTEGER DEFAULT 2150,
                    target_protein REAL DEFAULT 148,
                    target_fat REAL DEFAULT 67,
                    target_carbs REAL DEFAULT 228,
                    is_premium INTEGER DEFAULT 0,
                    premium_until TEXT,
                    onboarded INTEGER DEFAULT 0,
                    sleep_sync_token TEXT,
                    created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    barcode TEXT,
                    name_uk TEXT NOT NULL,
                    name_en TEXT NOT NULL,
                    calories REAL NOT NULL,
                    protein REAL NOT NULL,
                    fat REAL NOT NULL,
                    carbs REAL NOT NULL,
                    sugar REAL DEFAULT 0,
                    salt REAL DEFAULT 0,
                    calcium REAL DEFAULT 0,
                    magnesium REAL DEFAULT 0,
                    owner_id INTEGER DEFAULT NULL
                );
                CREATE TABLE IF NOT EXISTS food_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    log_date TEXT NOT NULL,
                    meal_type TEXT NOT NULL,
                    name_uk TEXT NOT NULL,
                    name_en TEXT NOT NULL,
                    grams REAL NOT NULL,
                    calories REAL NOT NULL,
                    protein REAL NOT NULL,
                    fat REAL NOT NULL,
                    carbs REAL NOT NULL,
                    sugar REAL DEFAULT 0,
                    salt REAL DEFAULT 0,
                    calcium REAL DEFAULT 0,
                    magnesium REAL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sleep_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    log_date TEXT NOT NULL,
                    hours REAL NOT NULL,
                    quality TEXT DEFAULT 'good',
                    source TEXT DEFAULT 'manual',
                    created_at TEXT NOT NULL
                );
                """
            )
            cur = await db.execute("PRAGMA table_info(users)")
            ucols = [r[1] for r in await cur.fetchall()]
            if "sleep_sync_token" not in ucols:
                await db.execute("ALTER TABLE users ADD COLUMN sleep_sync_token TEXT")

            cur = await db.execute("PRAGMA table_info(sleep_logs)")
            scols = [r[1] for r in await cur.fetchall()]
            if "source" not in scols:
                await db.execute("ALTER TABLE sleep_logs ADD COLUMN source TEXT DEFAULT 'manual'")
            await db.commit()

    cnt_row = await fetch_one("SELECT COUNT(*) AS cnt FROM products")
    if cnt_row and int(cnt_row["cnt"]) == 0:
        seed_products = [
            ("4820000010011", "Вівсянка на воді", "Oatmeal (cooked)", 88, 3.0, 1.7, 15.0, 0.5, 0.1, 12, 27),
            ("4820000010028", "Куряче філе запечене", "Baked Chicken Breast", 165, 31.0, 3.6, 0.0, 0.0, 0.2, 15, 29),
            ("4820000010035", "Гречка варена", "Boiled Buckwheat", 110, 4.2, 1.1, 21.3, 0.2, 0.1, 7, 51),
            ("4820000010042", "Яйце куряче варене", "Boiled Chicken Egg", 155, 12.6, 10.6, 1.1, 1.1, 0.3, 50, 10),
            ("4820000010059", "Банан стиглий", "Ripe Banana", 89, 1.1, 0.3, 22.8, 12.2, 0.0, 5, 27),
            ("4820000010066", "Сир кисломолочний 5%", "Cottage Cheese 5%", 121, 17.2, 5.0, 1.8, 1.8, 0.3, 164, 23),
            ("4820000010073", "Лосось слабосолоний", "Lightly Salted Salmon", 202, 20.0, 13.0, 0.0, 0.0, 2.8, 13, 29),
            ("4820000010080", "Картопля варена в мундирі", "Boiled Jacket Potato", 87, 1.9, 0.1, 20.1, 0.9, 0.1, 8, 22),
            ("4820000010097", "Салат Олів'є з куркою", "Olivier Salad with Chicken", 112, 6.4, 7.1, 5.8, 1.4, 0.9, 22, 14),
            ("4820000010103", "Авокадо свіже", "Fresh Avocado", 160, 2.0, 14.7, 8.5, 0.7, 0.02, 12, 29),
        ]
        for p in seed_products:
            await execute(
                """INSERT INTO products
                (barcode, name_uk, name_en, calories, protein, fat, carbs, sugar, salt, calcium, magnesium)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                p,
            )


async def get_or_create_user(user_id: int, username: str = "", lang: str = "uk") -> dict:
    row = await fetch_one("SELECT * FROM users WHERE user_id = ?", (user_id,))
    if row:
        user = dict(row)
        if user.get("is_premium") and user.get("premium_until"):
            try:
                if datetime.fromisoformat(user["premium_until"]) < datetime.now(timezone.utc):
                    await execute("UPDATE users SET is_premium = 0 WHERE user_id = ?", (user_id,))
                    user["is_premium"] = 0
            except Exception:
                pass
        if not user.get("sleep_sync_token"):
            token = secrets.token_urlsafe(16)
            await execute("UPDATE users SET sleep_sync_token = ? WHERE user_id = ?", (token, user_id))
            user["sleep_sync_token"] = token
        return user

    now = datetime.now(timezone.utc).isoformat()
    lang_clean = "en" if str(lang).startswith("en") else "uk"
    token = secrets.token_urlsafe(16)
    await execute(
        "INSERT INTO users (user_id, username, lang, sleep_sync_token, created_at) VALUES (?, ?, ?, ?, ?)",
        (user_id, username or "", lang_clean, token, now),
    )
    return await fetch_one("SELECT * FROM users WHERE user_id = ?", (user_id,))


async def get_user_by_sleep_token(token: str) -> dict | None:
    if not token:
        return None
    return await fetch_one("SELECT * FROM users WHERE sleep_sync_token = ?", (token.strip(),))


async def update_user_profile(user_id: int, **fields) -> None:
    if not fields:
        return
    keys = ", ".join(f"{k} = ?" for k in fields.keys())
    params = tuple(list(fields.values()) + [user_id])
    await execute(f"UPDATE users SET {keys} WHERE user_id = ?", params)


async def activate_premium(user_id: int, days: int) -> None:
    until = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
    await update_user_profile(user_id, is_premium=1, premium_until=until)


async def get_weekly_log_count(user_id: int) -> int:
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    row = await fetch_one(
        "SELECT COUNT(*) AS cnt FROM food_logs WHERE user_id = ? AND created_at >= ?",
        (user_id, week_ago),
    )
    return int(row["cnt"]) if row else 0


async def can_add_entry(user_id: int) -> tuple[bool, int]:
    user = await get_or_create_user(user_id)
    if user.get("is_premium"):
        return True, 9999
    used = await get_weekly_log_count(user_id)
    return used < 10, max(0, 10 - used)


async def add_food_log(
    user_id: int,
    log_date: str,
    meal_type: str,
    name_uk: str,
    name_en: str,
    grams: float,
    per100: dict,
) -> tuple[bool, dict | None]:
    allowed, _ = await can_add_entry(user_id)
    if not allowed:
        return False, None
    ratio = grams / 100.0
    now = datetime.now(timezone.utc).isoformat()
    entry = {
        "user_id": user_id,
        "log_date": log_date,
        "meal_type": meal_type,
        "name_uk": name_uk,
        "name_en": name_en,
        "grams": round(grams, 1),
        "calories": round(per100.get("calories", 0) * ratio, 1),
        "protein": round(per100.get("protein", 0) * ratio, 1),
        "fat": round(per100.get("fat", 0) * ratio, 1),
        "carbs": round(per100.get("carbs", 0) * ratio, 1),
        "sugar": round(per100.get("sugar", 0) * ratio, 1),
        "salt": round(per100.get("salt", 0) * ratio, 2),
        "calcium": round(per100.get("calcium", 0) * ratio, 1),
        "magnesium": round(per100.get("magnesium", 0) * ratio, 1),
        "created_at": now,
    }
    entry_id = await execute_insert(
        """INSERT INTO food_logs
        (user_id, log_date, meal_type, name_uk, name_en, grams, calories, protein, fat, carbs, sugar, salt, calcium, magnesium, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            entry["user_id"], entry["log_date"], entry["meal_type"], entry["name_uk"],
            entry["name_en"], entry["grams"], entry["calories"], entry["protein"],
            entry["fat"], entry["carbs"], entry["sugar"], entry["salt"],
            entry["calcium"], entry["magnesium"], entry["created_at"],
        ),
    )
    entry["id"] = entry_id
    return True, entry


async def delete_food_logs(user_id: int, log_ids: list[int]) -> None:
    if not log_ids:
        return
    placeholders = ",".join("?" for _ in log_ids)
    await execute(
        f"DELETE FROM food_logs WHERE user_id = ? AND id IN ({placeholders})",
        tuple([user_id, *log_ids]),
    )


async def get_day_summary(user_id: int, log_date: str) -> dict:
    user = await get_or_create_user(user_id)
    logs = await fetch_all(
        "SELECT * FROM food_logs WHERE user_id = ? AND log_date = ? ORDER BY id ASC",
        (user_id, log_date),
    )
    sleep_row = await fetch_one(
        "SELECT * FROM sleep_logs WHERE user_id = ? AND log_date = ? ORDER BY id DESC LIMIT 1",
        (user_id, log_date),
    )
    totals = {
        "calories": round(sum(float(x["calories"]) for x in logs), 1),
        "protein": round(sum(float(x["protein"]) for x in logs), 1),
        "fat": round(sum(float(x["fat"]) for x in logs), 1),
        "carbs": round(sum(float(x["carbs"]) for x in logs), 1),
        "sugar": round(sum(float(x["sugar"]) for x in logs), 1),
        "salt": round(sum(float(x["salt"]) for x in logs), 2),
        "calcium": round(sum(float(x["calcium"]) for x in logs), 1),
        "magnesium": round(sum(float(x["magnesium"]) for x in logs), 1),
    }
    if not user.get("is_premium"):
        totals["sugar"] = None
        totals["salt"] = None
        totals["calcium"] = None
        totals["magnesium"] = None

    _, remaining = await can_add_entry(user_id)
    return {
        "user": user,
        "date": log_date,
        "totals": totals,
        "logs": logs,
        "sleep": sleep_row,
        "free_entries_left": remaining,
    }


async def search_products(query: str = "", barcode: str = "", user_id: int = 0) -> list[dict]:
    if barcode:
        return await fetch_all(
            "SELECT * FROM products WHERE barcode = ? AND (owner_id IS NULL OR owner_id = ?) LIMIT 20",
            (barcode.strip(), user_id),
        )
    if query.strip():
        q = f"%{query.strip()}%"
        return await fetch_all(
            """SELECT * FROM products
            WHERE (LOWER(name_uk) LIKE LOWER(?) OR LOWER(name_en) LIKE LOWER(?) OR barcode LIKE ?)
              AND (owner_id IS NULL OR owner_id = ?)
            ORDER BY owner_id DESC, id ASC LIMIT 50""",
            (q, q, q, user_id),
        )
    return await fetch_all(
        "SELECT * FROM products WHERE owner_id IS NULL OR owner_id = ? ORDER BY owner_id DESC, id ASC LIMIT 50",
        (user_id,),
    )


async def create_custom_product(user_id: int, data: dict) -> int:
    return await execute_insert(
        """INSERT INTO products
        (barcode, name_uk, name_en, calories, protein, fat, carbs, sugar, salt, calcium, magnesium, owner_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            data.get("barcode") or None,
            data["name_uk"],
            data.get("name_en") or data["name_uk"],
            float(data["calories"]),
            float(data["protein"]),
            float(data["fat"]),
            float(data["carbs"]),
            float(data.get("sugar", 0)),
            float(data.get("salt", 0)),
            float(data.get("calcium", 0)),
            float(data.get("magnesium", 0)),
            user_id,
        ),
    )


async def add_sleep_log(
    user_id: int,
    log_date: str,
    hours: float,
    quality: str = "good",
    source: str = "manual",
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    await execute(
        "INSERT INTO sleep_logs (user_id, log_date, hours, quality, source, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, log_date, float(hours), quality, source, now),
    )
