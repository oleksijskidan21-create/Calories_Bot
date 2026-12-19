import os
import re
from datetime import date, datetime, timedelta, timezone
import aiosqlite

DB_PATH = os.getenv("DB_PATH", "calolaba.db").strip() or "calolaba.db"

# Базовий довідник продуктів (на 100 г) для швидкого текстового розпізнавання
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


async def ensure_user(user_id: int, username: str = "", full_name: str = "") -> dict:
    await init_db()
    now = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        if not row:
            await db.execute(
                """
                INSERT INTO users (user_id, username, full_name, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, username or "", full_name or "", now),
            )
            await db.commit()
            cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
        return dict(row)


async def get_user_profile(user_id: int) -> dict:
    return await ensure_user(user_id)


async def update_user_profile(
    user_id: int,
    daily_calories: int = 2000,
    protein_goal: float = 120,
    fat_goal: float = 65,
    carbs_goal: float = 220,
    water_goal: int = 2000,
) -> dict:
    await ensure_user(user_id)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            UPDATE users
            SET daily_calories = ?, protein_goal = ?, fat_goal = ?, carbs_goal = ?, water_goal = ?
            WHERE user_id = ?
            """,
            (int(daily_calories), float(protein_goal), float(fat_goal), float(carbs_goal), int(water_goal), user_id),
        )
        await db.commit()
    return await get_user_profile(user_id)


async def set_user_pro(user_id: int, days: int = 30) -> dict:
    await ensure_user(user_id)
    pro_until = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat() if days > 0 else None
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET is_pro = ?, pro_until = ? WHERE user_id = ?",
            (1 if days > 0 else 0, pro_until, user_id),
        )
        await db.commit()
    return await get_user_profile(user_id)


def _estimate_macros_from_text(text: str) -> tuple[str, float, float, float, float, float]:
    raw = (text or "").strip()
    lower = raw.lower()

    grams = 100.0
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:г|гр|g|мл|ml)\b", lower)
    if m:
        grams = float(m.group(1).replace(",", "."))
    else:
        m_num = re.search(r"\b(\d+(?:[.,]\d+)?)\b", lower)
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


async def add_quick_food(user_id: int, text: str) -> dict | None:
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    await ensure_user(user_id)
    name, grams, kcal, protein, fat, carbs = _estimate_macros_from_text(cleaned)
    return await add_food_entry(
        user_id=user_id,
        food_name=name,
        grams=grams,
        calories=kcal,
        protein=protein,
        fat=fat,
        carbs=carbs,
    )


async def add_food_entry(
    user_id: int,
    food_name: str,
    grams: float = 100.0,
    calories: float | None = None,
    protein: float | None = None,
    fat: float | None = None,
    carbs: float | None = None,
    log_date: str | None = None,
) -> dict:
    await ensure_user(user_id)
    text = f"{food_name} {grams}г".strip()
    name, est_grams, est_kcal, est_p, est_f, est_c = _estimate_macros_from_text(text)

    final_grams = float(grams) if grams is not None else est_grams
    final_kcal = float(calories) if calories is not None else est_kcal
    final_p = float(protein) if protein is not None else est_p
    final_f = float(fat) if fat is not None else est_f
    final_c = float(carbs) if carbs is not None else est_c
    day = log_date or date.today().isoformat()
    now = datetime.now(timezone.utc).isoformat()

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            INSERT INTO food_logs (user_id, food_name, grams, calories, protein, fat, carbs, log_date, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, (food_name or "").strip() or name, final_grams, final_kcal, final_p, final_f, final_c, day, now),
        )
        log_id = cur.lastrowid
        await db.commit()

    return {
        "id": log_id,
        "name": (food_name or "").strip() or name,
        "grams": final_grams,
        "calories": final_kcal,
        "protein": final_p,
        "fat": final_f,
        "carbs": final_c,
        "log_date": day,
    }


async def get_food_logs_by_date(user_id: int, target_date: str | None = None) -> list[dict]:
    await ensure_user(user_id)
    day = target_date or date.today().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT * FROM food_logs
            WHERE user_id = ? AND log_date = ?
            ORDER BY id DESC
            """,
            (user_id, day),
        )
        return [dict(r) for r in await cur.fetchall()]


async def delete_food_log(user_id: int, log_id: int) -> None:
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM food_logs WHERE id = ? AND user_id = ?",
            (log_id, user_id),
        )
        await db.commit()


async def add_water(user_id: int, amount_ml: int = 250, log_date: str | None = None) -> dict:
    await ensure_user(user_id)
    day = log_date or date.today().isoformat()
    now = datetime.now(timezone.utc).isoformat()
    amt = int(amount_ml)
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            INSERT INTO water_logs (user_id, amount_ml, log_date, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, amt, day, now),
        )
        log_id = cur.lastrowid
        await db.commit()
    total = await get_water_total(user_id, day)
    return {"id": log_id, "amount_ml": amt, "total_ml": total, "log_date": day}


async def get_water_total(user_id: int, target_date: str | None = None) -> int:
    await ensure_user(user_id)
    day = target_date or date.today().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT COALESCE(SUM(amount_ml), 0) FROM water_logs WHERE user_id = ? AND log_date = ?",
            (user_id, day),
        )
        row = await cur.fetchone()
        return int(row[0]) if row else 0


async def add_weight(user_id: int, weight_kg: float, log_date: str | None = None) -> dict:
    await ensure_user(user_id)
    day = log_date or date.today().isoformat()
    now = datetime.now(timezone.utc).isoformat()
    w = float(weight_kg)
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            INSERT INTO weight_logs (user_id, weight_kg, log_date, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, w, day, now),
        )
        log_id = cur.lastrowid
        await db.commit()
    return {"id": log_id, "weight_kg": w, "log_date": day}


async def get_weight_logs(user_id: int, limit: int = 30) -> list[dict]:
    await ensure_user(user_id)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM weight_logs WHERE user_id = ? ORDER BY log_date DESC, id DESC LIMIT ?",
            (user_id, limit),
        )
        return [dict(r) for r in await cur.fetchall()]


async def add_sleep(user_id: int, hours: float, log_date: str | None = None) -> dict:
    await ensure_user(user_id)
    day = log_date or date.today().isoformat()
    now = datetime.now(timezone.utc).isoformat()
    h = float(hours)
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            INSERT INTO sleep_logs (user_id, hours, log_date, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, h, day, now),
        )
        log_id = cur.lastrowid
        await db.commit()
    return {"id": log_id, "hours": h, "log_date": day}


async def get_today_summary(user_id: int, target_date: str | None = None) -> dict:
    await ensure_user(user_id)
    day = target_date or date.today().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT
                COALESCE(SUM(calories), 0) AS calories,
                COALESCE(SUM(protein), 0) AS protein,
                COALESCE(SUM(fat), 0) AS fat,
                COALESCE(SUM(carbs), 0) AS carbs,
                COUNT(*) AS meals_count
            FROM food_logs
            WHERE user_id = ? AND log_date = ?
            """,
            (user_id, day),
        )
        row = await cur.fetchone()
        summary = dict(row) if row else {
            "calories": 0.0,
            "protein": 0.0,
            "fat": 0.0,
            "carbs": 0.0,
            "meals_count": 0,
        }
    summary["water_ml"] = await get_water_total(user_id, day)
    return summary
