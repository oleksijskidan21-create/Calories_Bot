import os
import re
from datetime import date, datetime, timedelta, timezone
import aiosqlite

DB_PATH = os.getenv("DB_PATH", "calolaba.db").strip() or "calolaba.db"

ADMIN_IDS = {int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()}
DEV_IDS = {int(x.strip()) for x in os.getenv("DEV_IDS", "").split(",") if x.strip().isdigit()}
OWNER_IDS = ADMIN_IDS | DEV_IDS

FOOD_CATALOG = [
    {"title": "Копчена ковбаса", "calories": 460, "protein": 18.0, "fat": 42.0, "carbs": 0.5, "sugar": 0.2, "sodium": 1650, "calcium": 15, "magnesium": 18},
    {"title": "Шоколад чорний 70%", "calories": 560, "protein": 7.8, "fat": 40.0, "carbs": 33.0, "sugar": 28.0, "sodium": 20, "calcium": 65, "magnesium": 175},
    {"title": "Шоколад молочний", "calories": 535, "protein": 7.6, "fat": 30.0, "carbs": 59.0, "sugar": 51.0, "sodium": 80, "calcium": 190, "magnesium": 60},
    {"title": "Куряче філе варене", "calories": 165, "protein": 31.0, "fat": 3.6, "carbs": 0.0, "sugar": 0.0, "sodium": 74, "calcium": 15, "magnesium": 29},
    {"title": "Курячі котлети", "calories": 210, "protein": 19.5, "fat": 12.0, "carbs": 6.5, "sugar": 1.0, "sodium": 380, "calcium": 25, "magnesium": 22},
    {"title": "Свинина тушкована", "calories": 260, "protein": 18.0, "fat": 20.5, "carbs": 1.0, "sugar": 0.5, "sodium": 390, "calcium": 18, "magnesium": 20},
    {"title": "Плов зі свининою", "calories": 220, "protein": 9.5, "fat": 10.5, "carbs": 22.0, "sugar": 1.5, "sodium": 410, "calcium": 20, "magnesium": 25},
    {"title": "Гречка варена", "calories": 110, "protein": 4.2, "fat": 1.1, "carbs": 21.3, "sugar": 0.9, "sodium": 5, "calcium": 18, "magnesium": 85},
    {"title": "Вівсянка на молоці", "calories": 120, "protein": 4.5, "fat": 4.0, "carbs": 16.5, "sugar": 4.5, "sodium": 42, "calcium": 95, "magnesium": 40},
    {"title": "Яйце варене", "calories": 155, "protein": 13.0, "fat": 11.0, "carbs": 1.1, "sugar": 1.1, "sodium": 124, "calcium": 50, "magnesium": 10},
    {"title": "Сир твердий", "calories": 350, "protein": 24.0, "fat": 27.0, "carbs": 1.3, "sugar": 0.5, "sodium": 650, "calcium": 720, "magnesium": 28},
    {"title": "Банан", "calories": 89, "protein": 1.1, "fat": 0.3, "carbs": 22.8, "sugar": 12.2, "sodium": 1, "calcium": 5, "magnesium": 27},
]


def is_owner(user_id: int) -> bool:
    return int(user_id) in OWNER_IDS


def _is_future_iso(iso_str: str | None) -> bool:
    if not iso_str:
        return False
    try:
        return datetime.fromisoformat(iso_str) > datetime.now(timezone.utc)
    except Exception:
        return False


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT '',
                full_name TEXT DEFAULT '',
                daily_calories INTEGER DEFAULT 2000,
                water_goal INTEGER DEFAULT 2000,
                is_pro INTEGER DEFAULT 0,
                pro_until TEXT DEFAULT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS food_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                food_name TEXT NOT NULL,
                meal_type TEXT DEFAULT 'breakfast',
                grams REAL DEFAULT 100,
                calories REAL NOT NULL,
                protein REAL DEFAULT 0,
                fat REAL DEFAULT 0,
                carbs REAL DEFAULT 0,
                sugar REAL DEFAULT 0,
                sodium REAL DEFAULT 0,
                calcium REAL DEFAULT 0,
                magnesium REAL DEFAULT 0,
                log_date TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS water_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount_ml INTEGER NOT NULL,
                log_date TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)
        cur = await db.execute("PRAGMA table_info(food_logs)")
        cols = {r[1] for r in await cur.fetchall()}
        if "meal_type" not in cols:
            await db.execute("ALTER TABLE food_logs ADD COLUMN meal_type TEXT DEFAULT 'breakfast'")
        await db.commit()


async def ensure_user(user_id: int, username: str = "", full_name: str = "") -> dict:
    await init_db()
    uid = int(user_id)
    now = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
        row = await cur.fetchone()
        if not row:
            owner_flag = 1 if is_owner(uid) else 0
            pro_until = "2099-12-31T23:59:59+00:00" if owner_flag else None
            await db.execute(
                "INSERT INTO users (user_id, username, full_name, is_pro, pro_until, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (uid, username or "", full_name or "", owner_flag, pro_until, now),
            )
            await db.commit()
            cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
            row = await cur.fetchone()
        return dict(row)


async def set_pro(user_id: int, days: int = 365) -> dict:
    await ensure_user(user_id)
    d = int(days)
    pro_until = (
        "2099-12-31T23:59:59+00:00"
        if d >= 36500
        else ((datetime.now(timezone.utc) + timedelta(days=d)).isoformat() if d > 0 else None)
    )
    is_pro = 1 if d > 0 else 0
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET is_pro = ?, pro_until = ? WHERE user_id = ?", (is_pro, pro_until, int(user_id)))
        await db.commit()
    return {"is_pro": bool(is_pro), "pro_until": pro_until, "days": d}


async def set_daily_goal(user_id: int, daily_goal: int) -> int:
    await ensure_user(user_id)
    goal = max(800, int(daily_goal))
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET daily_calories = ? WHERE user_id = ?", (goal, int(user_id)))
        await db.commit()
    return goal


def search_foods(query: str, limit: int = 8) -> list[dict]:
    q = (query or "").strip().lower()
    if not q:
        return FOOD_CATALOG[:limit]
    starts = [x for x in FOOD_CATALOG if x["title"].lower().startswith(q)]
    contains = [x for x in FOOD_CATALOG if q in x["title"].lower() and x not in starts]
    return (starts + contains)[:limit]


def estimate_macros_fallback(text: str) -> dict:
    raw = (text or "").strip()
    lower = raw.lower()
    grams = 100.0
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:г|гр|g|мл|ml)", lower)
    if m:
        grams = float(m.group(1).replace(",", "."))
    base = next((x for x in FOOD_CATALOG if any(w in lower for w in x["title"].lower().split() if len(w) >= 4)), None)
    if not base:
        if "ковбас" in lower or "колбас" in lower:
            base = FOOD_CATALOG[0]
        elif "шоколад" in lower:
            base = FOOD_CATALOG[1]
        else:
            base = {
                "title": raw[:120],
                "calories": 160,
                "protein": 8.0,
                "fat": 6.0,
                "carbs": 18.0,
                "sugar": 2.0,
                "sodium": 150,
                "calcium": 20,
                "magnesium": 15,
            }
    f = grams / 100.0
    return {
        "title": raw[:120],
        "grams": round(grams, 1),
        "calories": round(base["calories"] * f, 1),
        "protein": round(base["protein"] * f, 1),
        "fat": round(base["fat"] * f, 1),
        "carbs": round(base["carbs"] * f, 1),
        "sugar": round(base.get("sugar", 0) * f, 1),
        "sodium": round(base.get("sodium", 0) * f, 1),
        "calcium": round(base.get("calcium", 0) * f, 1),
        "magnesium": round(base.get("magnesium", 0) * f, 1),
    }


async def add_food_entry(user_id: int, entry: dict | str, grams: float = 100.0) -> tuple[bool, dict | str]:
    await ensure_user(user_id)
    now = datetime.now(timezone.utc).isoformat()
    today = date.today().isoformat()
    if isinstance(entry, str):
        payload = estimate_macros_fallback(entry)
        meal_type, target_date = "breakfast", today
    else:
        payload = dict(entry or {})
        title = (payload.get("title") or payload.get("food_name") or "").strip() or "Страва"
        grams_val = float(payload.get("grams") or grams or 100.0)
        meal_type = payload.get("meal_type") if payload.get("meal_type") in ("breakfast", "lunch", "dinner") else "breakfast"
        target_date = (payload.get("log_date") or today).strip() or today
        if payload.get("calories") is None or float(payload.get("calories") or 0) <= 0:
            est = estimate_macros_fallback(f"{title} {grams_val}г")
            est["title"], est["grams"] = title, grams_val
            payload = est
        else:
            payload["title"], payload["grams"] = title, grams_val

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO food_logs (user_id, food_name, meal_type, grams, calories, protein, fat, carbs, sugar, sodium, calcium, magnesium, log_date, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                int(user_id), str(payload["title"])[:120], meal_type, float(payload["grams"]),
                float(payload.get("calories") or 0), float(payload.get("protein") or 0),
                float(payload.get("fat") or 0), float(payload.get("carbs") or 0),
                float(payload.get("sugar") or 0), float(payload.get("sodium") or 0),
                float(payload.get("calcium") or 0), float(payload.get("magnesium") or 0),
                target_date, now,
            ),
        )
        await db.commit()
    return True, payload


async def delete_food_entry(user_id: int, entry_id: int) -> bool:
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("DELETE FROM food_logs WHERE id = ? AND user_id = ?", (int(entry_id), int(user_id)))
        await db.commit()
        return (cur.rowcount or 0) > 0


async def add_water(user_id: int, ml: int = 250, log_date: str | None = None) -> int:
    await ensure_user(user_id)
    day = log_date or date.today().isoformat()
    now = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO water_logs (user_id, amount_ml, log_date, created_at) VALUES (?, ?, ?, ?)", (int(user_id), int(ml), day, now))
        await db.commit()
    return await get_water_total(user_id, day)


async def get_water_total(user_id: int, target_date: str | None = None) -> int:
    await ensure_user(user_id)
    day = target_date or date.today().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT COALESCE(SUM(amount_ml), 0) FROM water_logs WHERE user_id = ? AND log_date = ?", (int(user_id), day))
        row = await cur.fetchone()
        return int(row[0]) if row else 0


async def get_day_state(user_id: int, target_date: str | None = None) -> dict:
    user = await ensure_user(user_id)
    day = target_date or date.today().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """SELECT id, food_name AS title, COALESCE(meal_type, 'breakfast') AS meal_type, grams, calories, protein, fat, carbs, sugar, sodium, calcium, magnesium, created_at
               FROM food_logs WHERE user_id = ? AND log_date = ? ORDER BY id DESC""",
            (int(user_id), day),
        )
        entries = [dict(r) for r in await cur.fetchall()]
    totals = {k: round(sum(float(e.get(k) or 0) for e in entries), 1) for k in ("calories", "protein", "fat", "carbs", "sugar", "sodium", "calcium", "magnesium")}
    water_ml = await get_water_total(user_id, day)
    owner = is_owner(user_id)
    is_pro = owner or bool(user.get("is_pro")) or _is_future_iso(user.get("pro_until"))
    return {
        "date": day,
        "daily_goal": int(user.get("daily_calories") or 2000),
        "water_goal": int(user.get("water_goal") or 2000),
        "water_ml": water_ml,
        "totals": totals,
        "entries": entries,
        "entries_count": len(entries),
        "entries_limit": "∞" if is_pro else 5,
        "is_pro": is_pro,
        "is_owner": owner,
    }
