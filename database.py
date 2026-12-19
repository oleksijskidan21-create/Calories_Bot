import os
from datetime import datetime, date
import aiosqlite

DB_PATH = os.getenv("CALOLABA_DB_PATH", "calolaba.db")

SEED_FOODS = [
    # Страви / напівфабрикати (включно з равіолі)
    ("Равіолі з м'ясом", "dish", None, 225, 10.5, 24.0, 9.5, 1.5, 1.2, 0.9),
    ("Равіолі з рікотою та шпинатом", "dish", None, 205, 8.2, 26.5, 7.2, 2.0, 2.1, 0.8),
    ("Равіолі з сиром", "dish", None, 235, 9.8, 25.0, 10.5, 1.2, 1.8, 0.9),
    ("Равіолі з куркою", "dish", None, 210, 11.2, 23.5, 7.8, 1.4, 1.0, 0.8),
    ("Пельмені зі свининою та яловичиною", "dish", None, 248, 11.5, 24.5, 11.5, 1.3, 1.0, 1.1),
    ("Вареники з картоплею", "dish", None, 178, 4.8, 32.0, 3.2, 2.2, 1.5, 0.8),
    ("Вареники з вишнею", "dish", None, 185, 4.2, 36.5, 2.1, 1.9, 12.0, 0.2),
    ("Вареники з сиром", "dish", None, 212, 10.4, 28.0, 6.2, 1.1, 4.5, 0.5),
    ("Борщ український з курятиною", "recipe", None, 58, 3.2, 6.5, 2.0, 1.8, 2.6, 0.9),
    ("Борщ український пісний", "recipe", None, 42, 1.4, 6.8, 1.1, 2.0, 2.8, 0.8),
    ("Запечені курячі крильця Барбекю", "dish", None, 199, 18.0, 5.0, 12.0, 0.4, 3.2, 1.1),
    ("Курячі крильця у медово-соєвому соусі", "dish", None, 197, 17.0, 8.0, 11.0, 0.3, 5.4, 1.4),
    ("Курячі білкові вафлі", "recipe", None, 99, 14.0, 4.0, 3.0, 0.8, 0.5, 0.6),
    ("Нагетси курячі смажені", "dish", None, 268, 14.0, 18.0, 16.0, 1.0, 0.8, 1.2),
    ("Бутерброд з яйцем", "dish", None, 226, 10.5, 21.0, 10.8, 1.2, 1.6, 0.9),
    ("Бутерброд з ковбасою та сиром", "dish", None, 262, 11.2, 20.5, 14.8, 1.0, 1.2, 1.4),
    ("Піца домашня", "recipe", None, 208, 9.2, 26.0, 7.5, 1.6, 2.4, 1.1),
    ("Плов зі свининою", "recipe", None, 220, 9.5, 22.0, 10.5, 1.2, 1.5, 1.0),
    ("Сирники зі сметаною", "dish", None, 218, 13.5, 19.0, 9.8, 0.6, 7.5, 0.4),
    ("Омлет з сиром", "dish", None, 192, 13.8, 1.5, 14.5, 0.0, 0.8, 0.9),
    ("Салат Цезар з куркою", "dish", None, 158, 12.5, 7.2, 8.8, 1.5, 1.8, 0.8),
    ("Суп-пюре гарбузовий", "recipe", None, 62, 1.8, 7.5, 2.8, 1.9, 3.4, 0.6),

    # М'ясо, риба, яйця
    ("Куряче філе варене", "product", None, 165, 31.0, 0.0, 3.6, 0.0, 0.0, 0.2),
    ("Курка запечена", "product", None, 190, 27.0, 0.0, 8.5, 0.0, 0.0, 0.3),
    ("Індичка філе запечене", "product", None, 135, 29.0, 0.0, 1.5, 0.0, 0.0, 0.2),
    ("Свинина тушкована", "product", None, 260, 18.0, 1.0, 20.5, 0.0, 0.5, 1.0),
    ("Яловичина відварна", "product", None, 218, 26.0, 0.0, 12.0, 0.0, 0.0, 0.2),
    ("Ковбаса копчена", "product", None, 420, 18.0, 0.5, 38.0, 0.0, 0.2, 3.5),
    ("Сосиски курячі", "product", None, 215, 12.0, 2.5, 17.5, 0.0, 0.5, 1.8),
    ("Лосось запечений", "product", None, 208, 20.0, 0.0, 13.0, 0.0, 0.0, 0.2),
    ("Скумбрія запечена", "product", None, 205, 19.0, 0.0, 14.0, 0.0, 0.0, 0.3),
    ("Тунець у власному соку", "product", None, 101, 23.0, 0.0, 1.0, 0.0, 0.0, 0.9),
    ("Яйце куряче варене", "product", None, 155, 13.0, 1.1, 11.0, 0.0, 1.1, 0.3),
    ("Яйця курячі смажені", "product", None, 196, 14.0, 1.0, 15.0, 0.0, 0.8, 0.5),

    # Крупи, макарони, хліб
    ("Гречка варена", "product", None, 110, 4.2, 21.3, 1.1, 2.7, 0.9, 0.1),
    ("Рис білий варений", "product", None, 130, 2.7, 28.0, 0.3, 0.4, 0.1, 0.0),
    ("Вівсянка на воді", "product", None, 88, 3.0, 15.0, 1.7, 2.5, 0.5, 0.1),
    ("Вівсянка на молоці", "product", None, 120, 4.5, 16.5, 4.0, 2.2, 4.5, 0.1),
    ("Макарони варені", "product", None, 131, 5.0, 25.0, 1.1, 1.8, 0.6, 0.1),
    ("Булгур варений", "product", None, 83, 3.1, 18.6, 0.2, 4.5, 0.1, 0.0),
    ("Кіноа варена", "product", None, 120, 4.4, 21.3, 1.9, 2.8, 0.9, 0.0),
    ("Хліб цільнозерновий", "product", None, 247, 13.0, 41.0, 3.4, 7.0, 5.0, 1.1),
    ("Лаваш тонкий", "product", None, 236, 7.9, 49.0, 1.0, 2.2, 1.0, 0.8),

    # Молочні продукти
    ("Сир кисломолочний 5%", "product", None, 121, 17.0, 1.8, 5.0, 0.0, 1.8, 0.1),
    ("Сир твердий", "product", None, 350, 24.0, 1.3, 27.0, 0.0, 0.5, 1.6),
    ("Моцарела", "product", None, 280, 22.0, 2.2, 20.0, 0.0, 1.0, 1.2),
    ("Йогурт грецький 2%", "product", None, 73, 10.0, 3.6, 2.0, 0.0, 3.2, 0.1),
    ("Кефір 2.5%", "product", None, 53, 2.9, 4.0, 2.5, 0.0, 4.0, 0.1),
    ("Молоко 2.5%", "product", None, 52, 2.8, 4.7, 2.5, 0.0, 4.7, 0.1),
    ("Сметана 15%", "product", None, 162, 2.6, 3.6, 15.0, 0.0, 3.2, 0.1),
    ("Масло вершкове 82.5%", "product", None, 748, 0.5, 0.8, 82.5, 0.0, 0.8, 0.1),

    # Овочі, фрукти, ягоди, горіхи
    ("Картопля варена", "product", None, 82, 2.0, 18.0, 0.1, 1.8, 0.9, 0.0),
    ("Огірок свіжий", "product", None, 15, 0.7, 3.6, 0.1, 0.5, 1.7, 0.0),
    ("Помідор свіжий", "product", None, 18, 0.9, 3.9, 0.2, 1.2, 2.6, 0.0),
    ("Капуста білокачанна", "product", None, 25, 1.3, 5.8, 0.1, 2.5, 3.2, 0.0),
    ("Морква свіжа", "product", None, 41, 0.9, 9.6, 0.2, 2.8, 4.7, 0.1),
    ("Авокадо", "product", None, 160, 2.0, 8.5, 14.7, 6.7, 0.7, 0.0),
    ("Банан", "product", None, 89, 1.1, 22.8, 0.3, 2.6, 12.2, 0.0),
    ("Яблуко", "product", None, 52, 0.3, 14.0, 0.2, 2.4, 10.4, 0.0),
    ("Шовковиця свіжа", "product", None, 43, 1.4, 9.8, 0.4, 1.7, 8.1, 0.0),
    ("Волоські горіхи", "product", None, 654, 15.0, 14.0, 65.0, 6.7, 2.6, 0.0),
    ("Мигдаль", "product", None, 579, 21.0, 22.0, 50.0, 12.5, 4.4, 0.0),

    # Солодощі та напої
    ("Шоколад чорний 70%", "product", None, 560, 7.8, 33.0, 40.0, 10.0, 28.0, 0.1),
    ("Шоколад молочний", "product", None, 535, 7.6, 59.0, 30.0, 3.4, 51.0, 0.2),
    ("Мед натуральний", "product", None, 304, 0.3, 82.4, 0.0, 0.2, 82.1, 0.0),
    ("Імбирний чай з лимоном і медом", "dish", None, 20, 0.1, 5.0, 0.0, 0.1, 4.8, 0.0),
    ("Кава Американо без цукру", "product", None, 2, 0.1, 0.2, 0.0, 0.0, 0.0, 0.0),
    ("Капучино з молоком", "dish", None, 48, 2.4, 3.8, 2.5, 0.0, 3.5, 0.1),
]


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

            CREATE TABLE IF NOT EXISTS foods_catalog (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                category TEXT DEFAULT 'product', -- product, dish, recipe
                barcode TEXT DEFAULT NULL,
                kcal REAL DEFAULT 0,
                protein REAL DEFAULT 0,
                carbs REAL DEFAULT 0,
                fat REAL DEFAULT 0,
                fiber REAL DEFAULT 0,
                sugar REAL DEFAULT 0,
                salt REAL DEFAULT 0,
                source TEXT DEFAULT 'local' -- local, off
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
                source TEXT DEFAULT 'manual',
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
        # Seed local catalog if empty or missing new items
        for row in SEED_FOODS:
            await db.execute(
                """INSERT OR IGNORE INTO foods_catalog
                   (name, category, barcode, kcal, protein, carbs, fat, fiber, sugar, salt, source)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'local')""",
                row,
            )
        await db.commit()


async def search_foods_db(query: str = "", category: str = "all", limit: int = 30) -> list[dict]:
    q = (query or "").strip()
    cat = (category or "all").strip().lower()
    params = []
    where = []

    if cat in ("product", "dish", "recipe"):
        where.append("category = ?")
        params.append(cat)

    if q:
        like_q = f"%{q}%"
        where.append("(LOWER(name) LIKE LOWER(?) OR barcode = ?)")
        params.extend([like_q, q])

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    sql = f"SELECT * FROM foods_catalog {where_sql} ORDER BY id ASC LIMIT ?"
    params.append(limit)

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(sql, tuple(params))
        return [dict(r) for r in await cur.fetchall()]


async def upsert_catalog_food(item: dict) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT OR IGNORE INTO foods_catalog
               (name, category, barcode, kcal, protein, carbs, fat, fiber, sugar, salt, source)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                item["name"][:120],
                item.get("category", "product"),
                item.get("barcode"),
                round(float(item.get("kcal", 0)), 1),
                round(float(item.get("protein", 0)), 1),
                round(float(item.get("carbs", 0)), 1),
                round(float(item.get("fat", 0)), 1),
                round(float(item.get("fiber", 0)), 1),
                round(float(item.get("sugar", 0)), 1),
                round(float(item.get("salt", 0)), 2),
                item.get("source", "off"),
            ),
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
        "salt": round(sum(float(e["salt"]) for e in entries), 2),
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
