import os
import re
from datetime import date, datetime, timedelta, timezone
import aiosqlite

DB_PATH = os.getenv("DB_PATH", "calolaba.db").strip() or "calolaba.db"

# Постійні ID власників/розробників (завжди мають PRO назавжди)
ADMIN_IDS = {
    int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
}
DEV_IDS = {
    int(x.strip()) for x in os.getenv("DEV_IDS", "").split(",") if x.strip().isdigit()
}
OWNER_IDS = ADMIN_IDS | DEV_IDS

# Розширений довідник популярних страв (на 100 г) для автопідбору по перших літерах
FOOD_CATALOG = [
    {"title": "Куряче філе варене", "calories": 165, "protein": 31.0, "fat": 3.6, "carbs": 0.0, "sugar": 0.0, "sodium": 74, "calcium": 15, "magnesium": 29},
    {"title": "Куряче філе смажене", "calories": 195, "protein": 29.0, "fat": 7.5, "carbs": 0.0, "sugar": 0.0, "sodium": 80, "calcium": 15, "magnesium": 28},
    {"title": "Курячі котлети", "calories": 210, "protein": 19.5, "fat": 12.0, "carbs": 6.5, "sugar": 1.0, "sodium": 380, "calcium": 25, "magnesium": 22},
    {"title": "Курячий бульйон", "calories": 35, "protein": 4.0, "fat": 1.5, "carbs": 1.0, "sugar": 0.3, "sodium": 320, "calcium": 10, "magnesium": 6},
    {"title": "Свинина тушкована", "calories": 260, "protein": 18.0, "fat": 20.5, "carbs": 1.0, "sugar": 0.5, "sodium": 390, "calcium": 18, "magnesium": 20},
    {"title": "Свинина запечена", "calories": 245, "protein": 22.0, "fat": 17.0, "carbs": 0.0, "sugar": 0.0, "sodium": 310, "calcium": 16, "magnesium": 22},
    {"title": "Плов зі свининою", "calories": 220, "protein": 9.5, "fat": 10.5, "carbs": 22.0, "sugar": 1.5, "sodium": 410, "calcium": 20, "magnesium": 25},
    {"title": "Плов з куркою", "calories": 185, "protein": 11.0, "fat": 6.5, "carbs": 21.0, "sugar": 1.2, "sodium": 380, "calcium": 18, "magnesium": 24},
    {"title": "Яловичина тушкована", "calories": 215, "protein": 23.0, "fat": 13.0, "carbs": 0.5, "sugar": 0.2, "sodium": 340, "calcium": 14, "magnesium": 23},
    {"title": "Гречка варена", "calories": 110, "protein": 4.2, "fat": 1.1, "carbs": 21.3, "sugar": 0.9, "sodium": 5, "calcium": 18, "magnesium": 85},
    {"title": "Рис варений", "calories": 130, "protein": 2.7, "fat": 0.3, "carbs": 28.0, "sugar": 0.1, "sodium": 2, "calcium": 10, "magnesium": 12},
    {"title": "Вівсянка на воді", "calories": 88, "protein": 3.0, "fat": 1.7, "carbs": 15.0, "sugar": 0.5, "sodium": 4, "calcium": 16, "magnesium": 38},
    {"title": "Вівсянка на молоці", "calories": 120, "protein": 4.5, "fat": 4.0, "carbs": 16.5, "sugar": 4.5, "sodium": 42, "calcium": 95, "magnesium": 40},
    {"title": "Вівсянка суха", "calories": 370, "protein": 12.5, "fat": 6.2, "carbs": 65.0, "sugar": 1.2, "sodium": 10, "calcium": 54, "magnesium": 138},
    {"title": "Макарони варені", "calories": 158, "protein": 5.8, "fat": 0.9, "carbs": 30.9, "sugar": 0.6, "sodium": 3, "calcium": 7, "magnesium": 18},
    {"title": "Картопля варена", "calories": 82, "protein": 2.0, "fat": 0.1, "carbs": 18.0, "sugar": 0.9, "sodium": 5, "calcium": 10, "magnesium": 22},
    {"title": "Картопля пюре", "calories": 106, "protein": 2.1, "fat": 3.5, "carbs": 16.5, "sugar": 1.4, "sodium": 290, "calcium": 24, "magnesium": 20},
    {"title": "Борщ український", "calories": 58, "protein": 2.5, "fat": 2.2, "carbs": 7.0, "sugar": 2.8, "sodium": 340, "calcium": 22, "magnesium": 18},
    {"title": "Суп курячий з локшиною", "calories": 50, "protein": 3.5, "fat": 1.5, "carbs": 5.5, "sugar": 0.8, "sodium": 360, "calcium": 12, "magnesium": 9},
    {"title": "Яйце варене", "calories": 155, "protein": 13.0, "fat": 11.0, "carbs": 1.1, "sugar": 1.1, "sodium": 124, "calcium": 50, "magnesium": 10},
    {"title": "Яєчня", "calories": 196, "protein": 13.6, "fat": 14.8, "carbs": 0.8, "sugar": 0.4, "sodium": 210, "calcium": 56, "magnesium": 12},
    {"title": "Омлет з молоком", "calories": 154, "protein": 10.6, "fat": 11.5, "carbs": 1.9, "sugar": 1.4, "sodium": 220, "calcium": 85, "magnesium": 11},
    {"title": "Сир кисломолочний 5%", "calories": 121, "protein": 17.0, "fat": 5.0, "carbs": 1.8, "sugar": 1.8, "sodium": 42, "calcium": 164, "magnesium": 23},
    {"title": "Сир твердий", "calories": 350, "protein": 24.0, "fat": 27.0, "carbs": 1.3, "sugar": 0.5, "sodium": 650, "calcium": 720, "magnesium": 28},
    {"title": "Йогурт натуральний", "calories": 63, "protein": 4.0, "fat": 2.5, "carbs": 6.0, "sugar": 5.0, "sodium": 46, "calcium": 121, "magnesium": 12},
    {"title": "Молоко 2.5%", "calories": 52, "protein": 2.8, "fat": 2.5, "carbs": 4.7, "sugar": 4.7, "sodium": 44, "calcium": 120, "magnesium": 11},
    {"title": "Банан", "calories": 89, "protein": 1.1, "fat": 0.3, "carbs": 22.8, "sugar": 12.2, "sodium": 1, "calcium": 5, "magnesium": 27},
    {"title": "Яблуко", "calories": 52, "protein": 0.3, "fat": 0.2, "carbs": 14.0, "sugar": 10.4, "sodium": 1, "calcium": 6, "magnesium": 5},
    {"title": "Авокадо", "calories": 160, "protein": 2.0, "fat": 15.0, "carbs": 9.0, "sugar": 0.7, "sodium": 7, "calcium": 12, "magnesium": 29},
    {"title": "Лосось запечений", "calories": 208, "protein": 20.0, "fat": 13.0, "carbs": 0.0, "sugar": 0.0, "sodium": 59, "calcium": 12, "magnesium": 29},
    {"title": "Тунець у власному соку", "calories": 116, "protein": 26.0, "fat": 1.0, "carbs": 0.0, "sugar": 0.0, "sodium": 330, "calcium": 10, "magnesium": 32},
    {"title": "Хліб цільнозерновий", "calories": 247, "protein": 13.0, "fat": 3.4, "carbs": 41.0, "sugar": 5.5, "sodium": 400, "calcium": 107, "magnesium": 75},
    {"title": "Хліб білий", "calories": 265, "protein": 9.0, "fat": 3.2, "carbs": 49.0, "sugar": 5.0, "sodium": 490, "calcium": 150, "magnesium": 25},
    {"title": "Салат зі свіжих овочів", "calories": 45, "protein": 1.2, "fat": 2.5, "carbs": 4.8, "sugar": 2.5, "sodium": 140, "calcium": 22, "magnesium": 15},
    {"title": "Кава латте", "calories": 55, "protein": 3.0, "fat": 2.5, "carbs": 5.0, "sugar": 4.8, "sodium": 45, "calcium": 110, "magnesium": 12},
    {"title": "Кава капучино", "calories": 48, "protein": 2.5, "fat": 2.0, "carbs": 4.5, "sugar": 4.2, "sodium": 38, "calcium": 92, "magnesium": 10},
    {"title": "Протеїновий коктейль", "calories": 115, "protein": 22.0, "fat": 1.5, "carbs": 3.0, "sugar": 1.5, "sodium": 80, "calcium": 130, "magnesium": 25},
]


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT '',
                full_name TEXT DEFAULT '',
                daily_calories INTEGER DEFAULT 2000,
                protein_goal REAL DEFAULT 120,
                fat_goal REAL DEFAULT 65,
                carbs_goal REAL DEFAULT 220,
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
            """
        )
        # Безпечна міграція для старих баз (додаємо meal_type якщо його ще немає)
        cur = await db.execute("PRAGMA table_info(food_logs)")
        cols = {row[1] for row in await cur.fetchall()}
        if "meal_type" not in cols:
            await db.execute("ALTER TABLE food_logs ADD COLUMN meal_type TEXT DEFAULT 'breakfast'")
        await db.commit()


def _is_future_iso(iso_str: str | None) -> bool:
    if not iso_str:
        return False
    try:
        return datetime.fromisoformat(iso_str) > datetime.now(timezone.utc)
    except Exception:
        return False


def is_owner(user_id: int) -> bool:
    return int(user_id) in OWNER_IDS


async def ensure_user(user_id: int, username: str = "", full_name: str = "") -> dict:
    await init_db()
    now = datetime.now(timezone.utc).isoformat()
    uid = int(user_id)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
        row = await cur.fetchone()
        if not row:
            owner_flag = 1 if is_owner(uid) else 0
            pro_until = "2099-12-31T23:59:59+00:00" if owner_flag else None
            await db.execute(
                """
                INSERT INTO users (user_id, username, full_name, is_pro, pro_until, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (uid, username or "", full_name or "", owner_flag, pro_until, now),
            )
            await db.commit()
            cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
            row = await cur.fetchone()
        return dict(row)


async def set_daily_goal(user_id: int, daily_goal: int) -> int:
    await ensure_user(user_id)
    goal = max(800, int(daily_goal))
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET daily_calories = ? WHERE user_id = ?",
            (goal, int(user_id)),
        )
        await db.commit()
    return goal


async def set_pro(user_id: int, days: int = 365) -> dict:
    await ensure_user(user_id)
    d = int(days)
    if d >= 36500:
        pro_until = "2099-12-31T23:59:59+00:00"
        is_pro = 1
    elif d > 0:
        pro_until = (datetime.now(timezone.utc) + timedelta(days=d)).isoformat()
        is_pro = 1
    else:
        pro_until = None
        is_pro = 0
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET is_pro = ?, pro_until = ? WHERE user_id = ?",
            (is_pro, pro_until, int(user_id)),
        )
        await db.commit()
    return {"is_pro": bool(is_pro), "pro_until": pro_until, "days": d}


def search_foods(query: str, limit: int = 8) -> list[dict]:
    q = (query or "").strip().lower()
    if not q:
        return FOOD_CATALOG[:limit]
    starts = [item for item in FOOD_CATALOG if item["title"].lower().startswith(q)]
    contains = [item for item in FOOD_CATALOG if q in item["title"].lower() and item not in starts]
    return (starts + contains)[:limit]


def _estimate_macros_from_text(text: str) -> dict:
    raw = (text or "").strip()
    lower = raw.lower()

    grams = 100.0
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:г|гр|g|мл|ml)", lower)
    if m:
        grams = float(m.group(1).replace(",", "."))
    else:
        m_num = re.search(r"(\d+(?:[.,]\d+)?)", lower)
        if m_num:
            val = float(m_num.group(1).replace(",", "."))
            if 10 <= val <= 2000:
                grams = val

    matches = search_foods(re.sub(r"\d+(?:[.,]\d+)?\s*(?:г|гр|g|мл|ml)?", "", lower).strip(), limit=1)
    base = matches[0] if matches else {
        "title": raw[:120], "calories": 160, "protein": 8.0, "fat": 6.0, "carbs": 18.0,
        "sugar": 2.0, "sodium": 150, "calcium": 20, "magnesium": 15,
    }
    factor = grams / 100.0
    return {
        "title": raw[:120],
        "grams": round(grams, 1),
        "calories": round(base["calories"] * factor, 1),
        "protein": round(base["protein"] * factor, 1),
        "fat": round(base["fat"] * factor, 1),
        "carbs": round(base["carbs"] * factor, 1),
        "sugar": round(base.get("sugar", 0) * factor, 1),
        "sodium": round(base.get("sodium", 0) * factor, 1),
        "calcium": round(base.get("calcium", 0) * factor, 1),
        "magnesium": round(base.get("magnesium", 0) * factor, 1),
    }


async def add_food_entry(user_id: int, entry: dict | str, grams: float = 100.0) -> tuple[bool, str]:
    await ensure_user(user_id)
    now = datetime.now(timezone.utc).isoformat()
    today = date.today().isoformat()

    if isinstance(entry, str):
        cleaned = entry.strip()
        if not cleaned:
            return False, "Порожній опис страви"
        payload = _estimate_macros_from_text(cleaned)
        meal_type = "breakfast"
        target_date = today
    else:
        payload = dict(entry or {})
        title = (payload.get("title") or payload.get("food_name") or "").strip() or "Страва"
        grams_val = float(payload.get("grams") or grams or 100.0)
        meal_type = (payload.get("meal_type") or "breakfast").strip().lower()
        if meal_type not in ("breakfast", "lunch", "dinner"):
            meal_type = "breakfast"
        target_date = (payload.get("log_date") or today).strip() or today

        kcal_raw = payload.get("calories")
        if kcal_raw is None or float(kcal_raw) <= 0:
            est = _estimate_macros_from_text(f"{title} {grams_val}г")
            est["title"] = title
            est["grams"] = grams_val
            payload = est
        else:
            payload["title"] = title
            payload["grams"] = grams_val

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO food_logs (
                user_id, food_name, meal_type, grams, calories, protein, fat, carbs,
                sugar, sodium, calcium, magnesium, log_date, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(user_id),
                str(payload.get("title") or "Страва")[:120],
                meal_type,
                float(payload.get("grams") or 100.0),
                float(payload.get("calories") or 0.0),
                float(payload.get("protein") or 0.0),
                float(payload.get("fat") or 0.0),
                float(payload.get("carbs") or 0.0),
                float(payload.get("sugar") or 0.0),
                float(payload.get("sodium") or 0.0),
                float(payload.get("calcium") or 0.0),
                float(payload.get("magnesium") or 0.0),
                target_date,
                now,
            ),
        )
        await db.commit()
    return True, "ok"


async def delete_food_entry(user_id: int, entry_id: int) -> bool:
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "DELETE FROM food_logs WHERE id = ? AND user_id = ?",
            (int(entry_id), int(user_id)),
        )
        await db.commit()
        return (cur.rowcount or 0) > 0


async def add_water(user_id: int, ml: int = 250, log_date: str | None = None) -> int:
    await ensure_user(user_id)
    day = log_date or date.today().isoformat()
    now = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO water_logs (user_id, amount_ml, log_date, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (int(user_id), int(ml), day, now),
        )
        await db.commit()
    return await get_water_total(user_id, day)


async def get_water_total(user_id: int, target_date: str | None = None) -> int:
    await ensure_user(user_id)
    day = target_date or date.today().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT COALESCE(SUM(amount_ml), 0) FROM water_logs WHERE user_id = ? AND log_date = ?",
            (int(user_id), day),
        )
        row = await cur.fetchone()
        return int(row[0]) if row else 0


async def get_day_state(user_id: int, target_date: str | None = None) -> dict:
    user = await ensure_user(user_id)
    day = target_date or date.today().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT
                id,
                food_name AS title,
                COALESCE(meal_type, 'breakfast') AS meal_type,
                grams,
                calories,
                protein,
                fat,
                carbs,
                sugar,
                sodium,
                calcium,
                magnesium,
                created_at
            FROM food_logs
            WHERE user_id = ? AND log_date = ?
            ORDER BY id DESC
            """,
            (int(user_id), day),
        )
        entries = [dict(r) for r in await cur.fetchall()]

    totals = {
        "calories": round(sum(float(e.get("calories") or 0) for e in entries), 1),
        "protein": round(sum(float(e.get("protein") or 0) for e in entries), 1),
        "fat": round(sum(float(e.get("fat") or 0) for e in entries), 1),
        "carbs": round(sum(float(e.get("carbs") or 0) for e in entries), 1),
        "sugar": round(sum(float(e.get("sugar") or 0) for e in entries), 1),
        "sodium": round(sum(float(e.get("sodium") or 0) for e in entries), 1),
        "calcium": round(sum(float(e.get("calcium") or 0) for e in entries), 1),
        "magnesium": round(sum(float(e.get("magnesium") or 0) for e in entries), 1),
    }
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
        "pro_until": "2099-12-31T23:59:59+00:00" if owner else user.get("pro_until"),
    }


async def add_quick_food(user_id: int, text: str) -> dict | None:
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    payload = _estimate_macros_from_text(cleaned)
    ok, _ = await add_food_entry(user_id, payload)
    return payload if ok else None


async def get_today_summary(user_id: int, target_date: str | None = None) -> dict:
    state = await get_day_state(user_id, target_date)
    totals = state["totals"]
    return {
        "calories": totals["calories"],
        "protein": totals["protein"],
        "fat": totals["fat"],
        "carbs": totals["carbs"],
        "meals_count": state["entries_count"],
        "water_ml": state["water_ml"],
    }


async def get_user_profile(user_id: int) -> dict:
    return await ensure_user(user_id)
