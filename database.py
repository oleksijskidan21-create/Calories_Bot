import aiosqlite
from datetime import datetime, timedelta, timezone

DB_PATH = "calorie_app.db"


def calculate_kbju(gender: str, age: int, height: float, weight: float, activity: str, goal: str, diet: str):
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

    protein = round((calories * p_ratio) / 4, 1)
    fat = round((calories * f_ratio) / 9, 1)
    carbs = round((calories * c_ratio) / 4, 1)

    return {
        "target_calories": calories,
        "target_protein": protein,
        "target_fat": fat,
        "target_carbs": carbs,
    }


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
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
            created_at TEXT NOT NULL
        );
        """)

        cursor = await db.execute("SELECT COUNT(*) FROM products")
        count = (await cursor.fetchone())[0]
        if count == 0:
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
            await db.executemany(
                """INSERT INTO products
                (barcode, name_uk, name_en, calories, protein, fat, carbs, sugar, salt, calcium, magnesium)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                seed_products
            )
        await db.commit()


async def get_or_create_user(user_id: int, username: str = "", lang: str = "uk"):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        if row:
            user = dict(row)
            if user["is_premium"] and user["premium_until"]:
                if datetime.fromisoformat(user["premium_until"]) < datetime.now(timezone.utc):
                    await db.execute("UPDATE users SET is_premium = 0 WHERE user_id = ?", (user_id,))
                    await db.commit()
                    user["is_premium"] = 0
            return user

        now = datetime.now(timezone.utc).isoformat()
        lang_clean = "en" if str(lang).startswith("en") else "uk"
        await db.execute(
            "INSERT INTO users (user_id, username, lang, created_at) VALUES (?, ?, ?, ?)",
            (user_id, username or "", lang_clean, now)
        )
        await db.commit()
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        return dict(await cur.fetchone())


async def update_user_profile(user_id: int, **fields):
    if not fields:
        return
    keys = ", ".join(f"{k} = ?" for k in fields.keys())
    values = list(fields.values()) + [user_id]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE users SET {keys} WHERE user_id = ?", values)
        await db.commit()


async def activate_premium(user_id: int, days: int):
    until = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
    await update_user_profile(user_id, is_premium=1, premium_until=until)


async def get_weekly_log_count(user_id: int) -> int:
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT COUNT(*) FROM food_logs WHERE user_id = ? AND created_at >= ?",
            (user_id, week_ago)
        )
        return (await cur.fetchone())[0]


async def can_add_entry(user_id: int) -> tuple[bool, int]:
    user = await get_or_create_user(user_id)
    if user["is_premium"]:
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
):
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
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """INSERT INTO food_logs
            (user_id, log_date, meal_type, name_uk, name_en, grams, calories, protein, fat, carbs, sugar, salt, calcium, magnesium, created_at)
            VALUES (:user_id, :log_date, :meal_type, :name_uk, :name_en, :grams, :calories, :protein, :fat, :carbs, :sugar, :salt, :calcium, :magnesium, :created_at)""",
            entry
        )
        await db.commit()
        entry["id"] = cur.lastrowid
    return True, entry


async def delete_food_logs(user_id: int, log_ids: list[int]):
    if not log_ids:
        return
    placeholders = ",".join("?" for _ in log_ids)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            f"DELETE FROM food_logs WHERE user_id = ? AND id IN ({placeholders})",
            [user_id, *log_ids]
        )
        await db.commit()


async def get_day_summary(user_id: int, log_date: str):
    user = await get_or_create_user(user_id)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM food_logs WHERE user_id = ? AND log_date = ? ORDER BY id ASC",
            (user_id, log_date)
        )
        logs = [dict(r) for r in await cur.fetchall()]

        cur_sleep = await db.execute(
            "SELECT * FROM sleep_logs WHERE user_id = ? AND log_date = ? ORDER BY id DESC LIMIT 1",
            (user_id, log_date)
        )
        sleep_row = await cur_sleep.fetchone()

    totals = {
        "calories": round(sum(x["calories"] for x in logs), 1),
        "protein": round(sum(x["protein"] for x in logs), 1),
        "fat": round(sum(x["fat"] for x in logs), 1),
        "carbs": round(sum(x["carbs"] for x in logs), 1),
        "sugar": round(sum(x["sugar"] for x in logs), 1),
        "salt": round(sum(x["salt"] for x in logs), 2),
        "calcium": round(sum(x["calcium"] for x in logs), 1),
        "magnesium": round(sum(x["magnesium"] for x in logs), 1),
    }

    if not user["is_premium"]:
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
        "sleep": dict(sleep_row) if sleep_row else None,
        "free_entries_left": remaining,
    }


async def search_products(query: str = "", barcode: str = "", user_id: int = 0):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if barcode:
            cur = await db.execute(
                "SELECT * FROM products WHERE barcode = ? AND (owner_id IS NULL OR owner_id = ?) LIMIT 20",
                (barcode.strip(), user_id)
            )
            return [dict(r) for r in await cur.fetchall()]

        if query.strip():
            q = f"%{query.strip()}%"
            cur = await db.execute(
                """SELECT * FROM products
                WHERE (name_uk LIKE ? OR name_en LIKE ? OR barcode LIKE ?)
                  AND (owner_id IS NULL OR owner_id = ?)
                ORDER BY owner_id DESC, id ASC LIMIT 50""",
                (q, q, q, user_id)
            )
            return [dict(r) for r in await cur.fetchall()]

        cur = await db.execute(
            "SELECT * FROM products WHERE owner_id IS NULL OR owner_id = ? ORDER BY owner_id DESC, id ASC LIMIT 50",
            (user_id,)
        )
        return [dict(r) for r in await cur.fetchall()]


async def create_custom_product(user_id: int, data: dict):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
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
            )
        )
        await db.commit()
        return cur.lastrowid


async def add_sleep_log(user_id: int, log_date: str, hours: float, quality: str = "good"):
    now = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO sleep_logs (user_id, log_date, hours, quality, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, log_date, hours, quality, now)
        )
        await db.commit()
