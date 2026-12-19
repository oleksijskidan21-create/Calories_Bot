import os
import re
from datetime import date, datetime, timedelta, timezone
import aiosqlite

DB_PATH = os.getenv("DB_PATH", "calolaba.db").strip() or "calolaba.db"

FOOD_DB_100G = {
    "вівсянк": (370, 12.5, 6.2, 65.0),
    "овсянк": (370, 12.5, 6.2, 65.0),
    "гречк": (110, 4.2, 1.1, 21.3),
    "рис": (130, 2.7, 0.3, 28.0),
    "курк": (165, 31.0, 3.6, 0.0),
    "куряч": (165, 31.0, 3.6, 0.0),
    "куриц": (165, 31.0, 3.6, 0.0),
    "індичк": (150, 29.0, 3.0, 0.0),
    "яйц": (155, 13.0, 11.0, 1.1),
    "яєчн": (196, 13.6, 14.8, 0.8),
    "банан": (89, 1.1, 0.3, 22.8),
    "яблук": (52, 0.3, 0.2, 14.0),
    "творог": (121, 17.0, 5.0, 1.8),
    "сир кисломолоч": (121, 17.0, 5.0, 1.8),
    "сир": (330, 24.0, 25.0, 1.3),
    "молок": (52, 2.8, 2.5, 4.7),
    "йогурт": (63, 4.0, 2.5, 6.0),
    "хліб": (265, 9.0, 3.2, 49.0),
    "картопл": (82, 2.0, 0.1, 18.0),
    "лосос": (208, 20.0, 13.0, 0.0),
    "тунец": (132, 29.0, 1.0, 0.0),
    "риб": (150, 20.0, 7.0, 0.0),
    "авокадо": (160, 2.0, 15.0, 9.0),
    "салат": (35, 1.5, 1.0, 5.0),
    "кава": (45, 2.0, 1.5, 5.0),
    "латте": (55, 3.0, 2.5, 5.0),
    "капучино": (48, 2.5, 2.0, 4.5),
    "борщ": (58, 2.5, 2.2, 7.0),
    "суп": (50, 2.0, 1.8, 6.5),
    "макарон": (158, 5.8, 0.9, 30.9),
    "паста": (158, 5.8, 0.9, 30.9),
    "протеїн": (390, 78.0, 5.0, 8.0),
}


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

            CREATE TABLE IF NOT EXISTS weight_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                weight_kg REAL NOT NULL,
                log_date TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sleep_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                hours REAL NOT NULL,
                log_date TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        await db.commit()


def _is_future_iso(iso_str: str | None) -> bool:
    if not iso_str:
        return False
    try:
        return datetime.fromisoformat(iso_str) > datetime.now(timezone.utc)
    except Exception:
        return False


async def ensure_user(user_id: int, username: str = "", full_name: str = "") -> dict:
    await init_db()
    now = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (int(user_id),))
        row = await cur.fetchone()
        if not row:
            await db.execute(
                """
                INSERT INTO users (user_id, username, full_name, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (int(user_id), username or "", full_name or "", now),
            )
            await db.commit()
            cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (int(user_id),))
            row = await cur.fetchone()
        return dict(row)


async def get_user_profile(user_id: int) -> dict:
    return await ensure_user(user_id)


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
    pro_until = (datetime.now(timezone.utc) + timedelta(days=int(days))).isoformat() if int(days) > 0 else None
    is_pro = 1 if int(days) > 0 else 0
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET is_pro = ?, pro_until = ? WHERE user_id = ?",
            (is_pro, pro_until, int(user_id)),
        )
        await db.commit()
    return {"is_pro": bool(is_pro), "pro_until": pro_until, "days": int(days)}


def _estimate_macros_from_text(text: str) -> tuple[str, float, float, float, float, float]:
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

    matched = None
    for key, macros in FOOD_DB_100G.items():
        if key in lower:
            matched = macros
            break

    if matched:
        kcal_100, p_100, f_100, c_100 = matched
    else:
        kcal_100, p_100, f_100, c_100 = (160.0, 8.0, 6.0, 18.0)

    factor = grams / 100.0
    return (
        raw[:120],
        round(grams, 1),
        round(kcal_100 * factor, 1),
        round(p_100 * factor, 1),
        round(f_100 * factor, 1),
        round(c_100 * factor, 1),
    )


async def add_food_entry(user_id: int, entry: dict | str, grams: float = 100.0) -> tuple[bool, str]:
    await ensure_user(user_id)
    now = datetime.now(timezone.utc).isoformat()
    today = date.today().isoformat()

    if isinstance(entry, str):
        cleaned = entry.strip()
        if not cleaned:
            return False, "Порожній опис страви"
        title, est_grams, kcal, protein, fat, carbs = _estimate_macros_from_text(cleaned)
        payload = {
            "title": title,
            "grams": est_grams,
            "calories": kcal,
            "protein": protein,
            "fat": fat,
            "carbs": carbs,
        }
    else:
        payload = dict(entry or {})
        title = (payload.get("title") or payload.get("food_name") or "").strip() or "Страва"
        grams_val = float(payload.get("grams") or grams or 100.0)
        kcal_raw = payload.get("calories")
        if kcal_raw is None or float(kcal_raw) <= 0:
            _, est_grams, est_kcal, est_p, est_f, est_c = _estimate_macros_from_text(f"{title} {grams_val}г")
            payload["grams"] = grams_val or est_grams
            payload["calories"] = est_kcal
            payload.setdefault("protein", est_p)
            payload.setdefault("fat", est_f)
            payload.setdefault("carbs", est_c)
        else:
            payload["grams"] = grams_val

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO food_logs (
                user_id, food_name, grams, calories, protein, fat, carbs,
                sugar, sodium, calcium, magnesium, log_date, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(user_id),
                title[:120],
                float(payload.get("grams") or 100.0),
                float(payload.get("calories") or 0.0),
                float(payload.get("protein") or 0.0),
                float(payload.get("fat") or 0.0),
                float(payload.get("carbs") or 0.0),
                float(payload.get("sugar") or 0.0),
                float(payload.get("sodium") or 0.0),
                float(payload.get("calcium") or 0.0),
                float(payload.get("magnesium") or 0.0),
                today,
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
    }
    water_ml = await get_water_total(user_id, day)
    is_pro = bool(user.get("is_pro")) or _is_future_iso(user.get("pro_until"))

    return {
        "date": day,
        "daily_goal": int(user.get("daily_calories") or 2000),
        "water_goal": int(user.get("water_goal") or 2000),
        "water_ml": water_ml,
        "totals": totals,
        "entries": entries,
        "is_pro": is_pro,
        "pro_until": user.get("pro_until"),
    }


async def add_quick_food(user_id: int, text: str) -> dict | None:
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    title, grams, kcal, protein, fat, carbs = _estimate_macros_from_text(cleaned)
    ok, _ = await add_food_entry(
        user_id,
        {
            "title": title,
            "grams": grams,
            "calories": kcal,
            "protein": protein,
            "fat": fat,
            "carbs": carbs,
        },
    )
    if not ok:
        return None
    return {
        "name": title,
        "grams": grams,
        "calories": kcal,
        "protein": protein,
        "fat": fat,
        "carbs": carbs,
    }


async def get_today_summary(user_id: int, target_date: str | None = None) -> dict:
    state = await get_day_state(user_id, target_date)
    totals = state["totals"]
    return {
        "calories": totals["calories"],
        "protein": totals["protein"],
        "fat": totals["fat"],
        "carbs": totals["carbs"],
        "meals_count": len(state["entries"]),
        "water_ml": state["water_ml"],
    }


async def get_user_profile(user_id: int) -> dict:
    return await ensure_user(user_id)
