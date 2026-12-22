import os
import asyncpg
from datetime import date
from typing import Optional

_pool: Optional[asyncpg.Pool] = None


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        db_url = os.getenv("DATABASE_URL", "").strip()
        if db_url.startswith("postgres://"):
            db_url = db_url.replace("postgres://", "postgresql://", 1)
        if not db_url:
            raise RuntimeError("DATABASE_URL environment variable is not set!")
        _pool = await asyncpg.create_pool(db_url, min_size=1, max_size=5)
    return _pool


async def init_db():
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                is_pro BOOLEAN DEFAULT FALSE,
                daily_kcal_goal DOUBLE PRECISION DEFAULT 2150,
                protein_goal DOUBLE PRECISION DEFAULT 140,
                carbs_goal DOUBLE PRECISION DEFAULT 220,
                fat_goal DOUBLE PRECISION DEFAULT 70,
                fiber_goal DOUBLE PRECISION DEFAULT 28,
                sugar_goal DOUBLE PRECISION DEFAULT 50,
                salt_goal DOUBLE PRECISION DEFAULT 5,
                water_goal_ml INT DEFAULT 2000,
                streak_days INT DEFAULT 1,
                created_at TIMESTAMP DEFAULT NOW()
            );

            CREATE TABLE IF NOT EXISTS food_catalog (
                id SERIAL PRIMARY KEY,
                name TEXT UNIQUE NOT NULL,
                category VARCHAR(32) DEFAULT 'product',
                barcode VARCHAR(64),
                kcal DOUBLE PRECISION DEFAULT 0,
                protein DOUBLE PRECISION DEFAULT 0,
                carbs DOUBLE PRECISION DEFAULT 0,
                fat DOUBLE PRECISION DEFAULT 0,
                fiber DOUBLE PRECISION DEFAULT 0,
                sugar DOUBLE PRECISION DEFAULT 0,
                salt DOUBLE PRECISION DEFAULT 0,
                source VARCHAR(32) DEFAULT 'manual'
            );

            CREATE TABLE IF NOT EXISTS food_entries (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                log_date VARCHAR(10) NOT NULL,
                meal_type VARCHAR(32) NOT NULL,
                name TEXT NOT NULL,
                portion_label VARCHAR(64) DEFAULT '100 г',
                grams DOUBLE PRECISION DEFAULT 100,
                kcal DOUBLE PRECISION DEFAULT 0,
                protein DOUBLE PRECISION DEFAULT 0,
                carbs DOUBLE PRECISION DEFAULT 0,
                fat DOUBLE PRECISION DEFAULT 0,
                fiber DOUBLE PRECISION DEFAULT 0,
                sugar DOUBLE PRECISION DEFAULT 0,
                salt DOUBLE PRECISION DEFAULT 0,
                source VARCHAR(32) DEFAULT 'manual',
                photo_data TEXT,
                micros_json TEXT,
                created_at TIMESTAMP DEFAULT NOW()
            );

            CREATE TABLE IF NOT EXISTS meal_photos (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                log_date VARCHAR(10) NOT NULL,
                meal_type VARCHAR(32) NOT NULL,
                photo_data TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT NOW(),
                UNIQUE (user_id, log_date, meal_type)
            );

            CREATE TABLE IF NOT EXISTS activities (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                log_date VARCHAR(10) NOT NULL,
                title TEXT NOT NULL,
                minutes INT DEFAULT 30,
                kcal_burned DOUBLE PRECISION DEFAULT 0,
                created_at TIMESTAMP DEFAULT NOW()
            );

            CREATE TABLE IF NOT EXISTS water_logs (
                user_id BIGINT NOT NULL,
                log_date VARCHAR(10) NOT NULL,
                water_ml INT DEFAULT 0,
                PRIMARY KEY (user_id, log_date)
            );

            CREATE TABLE IF NOT EXISTS user_metrics (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                log_date VARCHAR(10) NOT NULL,
                weight DOUBLE PRECISION,
                chest DOUBLE PRECISION,
                waist DOUBLE PRECISION,
                hips DOUBLE PRECISION,
                fat_pct DOUBLE PRECISION,
                neck DOUBLE PRECISION,
                belly DOUBLE PRECISION,
                visceral_fat DOUBLE PRECISION,
                muscle_pct DOUBLE PRECISION,
                water_pct DOUBLE PRECISION,
                thigh DOUBLE PRECISION,
                calf DOUBLE PRECISION,
                arm DOUBLE PRECISION,
                UNIQUE (user_id, log_date)
            );

            CREATE TABLE IF NOT EXISTS user_profiles (
                user_id BIGINT PRIMARY KEY,
                country VARCHAR(10) DEFAULT 'ua',
                goal VARCHAR(20) DEFAULT 'deficit',
                height DOUBLE PRECISION DEFAULT 175.0,
                age INT DEFAULT 30,
                activity_factor DOUBLE PRECISION DEFAULT 1.25
            );
        """)
        # Безпечна міграція для існуючої таблиці food_entries
        await conn.execute("ALTER TABLE food_entries ADD COLUMN IF NOT EXISTS photo_data TEXT;")
        await conn.execute("ALTER TABLE food_entries ADD COLUMN IF NOT EXISTS micros_json TEXT;")


async def ensure_user(user_id: int):
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING",
            user_id,
        )


async def set_user_pro(user_id: int, enable: bool = True):
    await ensure_user(user_id)
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE users SET is_pro = $2 WHERE user_id = $1",
            user_id,
            enable,
        )


async def upsert_catalog_food(item: dict):
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO food_catalog (name, category, barcode, kcal, protein, carbs, fat, fiber, sugar, salt, source)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
            ON CONFLICT (name) DO UPDATE SET
                kcal = EXCLUDED.kcal,
                protein = EXCLUDED.protein,
                carbs = EXCLUDED.carbs,
                fat = EXCLUDED.fat,
                fiber = EXCLUDED.fiber,
                sugar = EXCLUDED.sugar,
                salt = EXCLUDED.salt,
                barcode = COALESCE(EXCLUDED.barcode, food_catalog.barcode)
            """,
            item.get("name", "").strip(),
            item.get("category", "product"),
            item.get("barcode"),
            float(item.get("kcal") or 0),
            float(item.get("protein") or 0),
            float(item.get("carbs") or 0),
            float(item.get("fat") or 0),
            float(item.get("fiber") or 0),
            float(item.get("sugar") or 0),
            float(item.get("salt") or 0),
            item.get("source", "manual"),
        )


async def search_foods_db(q: str = "", category: str = "all", limit: int = 40) -> list[dict]:
    pool = await get_pool()
    q_like = f"%{(q or '').strip()}%"
    async with pool.acquire() as conn:
        if category == "all":
            rows = await conn.fetch(
                "SELECT name, category, barcode, kcal, protein, carbs, fat, fiber, sugar, salt, source "
                "FROM food_catalog WHERE ($1 = '%%' OR name ILIKE $1 OR barcode = $2) "
                "ORDER BY id DESC LIMIT $3",
                q_like,
                (q or "").strip(),
                limit,
            )
        else:
            rows = await conn.fetch(
                "SELECT name, category, barcode, kcal, protein, carbs, fat, fiber, sugar, salt, source "
                "FROM food_catalog WHERE category = $1 AND ($2 = '%%' OR name ILIKE $2 OR barcode = $3) "
                "ORDER BY id DESC LIMIT $4",
                category,
                q_like,
                (q or "").strip(),
                limit,
            )
    return [dict(r) for r in rows]


async def get_day_summary(user_id: int, log_date: str) -> dict:
    await ensure_user(user_id)
    pool = await get_pool()
    async with pool.acquire() as conn:
        u_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)
        entries = await conn.fetch(
            "SELECT * FROM food_entries WHERE user_id = $1 AND log_date = $2 ORDER BY id ASC",
            user_id,
            log_date,
        )
        acts = await conn.fetch(
            "SELECT * FROM activities WHERE user_id = $1 AND log_date = $2 ORDER BY id ASC",
            user_id,
            log_date,
        )
        w_row = await conn.fetchrow(
            "SELECT water_ml FROM water_logs WHERE user_id = $1 AND log_date = $2",
            user_id,
            log_date,
        )
        p_rows = await conn.fetch(
            "SELECT meal_type, photo_data FROM meal_photos WHERE user_id = $1 AND log_date = $2",
            user_id,
            log_date,
        )

    meals = {
        "breakfast": [],
        "snack1": [],
        "lunch": [],
        "snack2": [],
        "dinner": [],
        "snack3": [],
    }
    totals = {
        "kcal": 0.0,
        "protein": 0.0,
        "carbs": 0.0,
        "fat": 0.0,
        "fiber": 0.0,
        "sugar": 0.0,
        "salt": 0.0,
        "activity_kcal": sum(float(a["kcal_burned"] or 0) for a in acts),
        "water_ml": int(w_row["water_ml"]) if w_row else 0,
    }
    for e in entries:
        d = dict(e)
        d.pop("created_at", None)
        mt = d.get("meal_type", "breakfast")
        meals.setdefault(mt, []).append(d)
        for k in ("kcal", "protein", "carbs", "fat", "fiber", "sugar", "salt"):
            totals[k] += float(d.get(k) or 0)

    for k in ("kcal", "protein", "carbs", "fat", "fiber", "sugar"):
        totals[k] = round(totals[k], 1)
    totals["salt"] = round(totals["salt"], 2)
    totals["activity_kcal"] = round(totals["activity_kcal"], 1)

    meal_photos = {r["meal_type"]: r["photo_data"] for r in p_rows}
    user_dict = dict(u_row) if u_row else {"user_id": user_id, "is_pro": False, "daily_kcal_goal": 2150}
    user_dict.pop("created_at", None)
    return {
        "user": user_dict,
        "totals": totals,
        "meals": meals,
        "meal_photos": meal_photos,
        "activities": [dict(a) for a in acts],
    }


async def add_food_entry(user_id: int, data: dict) -> int:
    await ensure_user(user_id)
    pool = await get_pool()
    async with pool.acquire() as conn:
        row_id = await conn.fetchval(
            """
            INSERT INTO food_entries
            (user_id, log_date, meal_type, name, portion_label, grams, kcal, protein, carbs, fat, fiber, sugar, salt, source, photo_data, micros_json)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16)
            RETURNING id
            """,
            user_id,
            data.get("log_date", date.today().isoformat()),
            data.get("meal_type", "breakfast"),
            data.get("name", "Страва"),
            data.get("portion_label", "100 г"),
            float(data.get("grams") or 100),
            float(data.get("kcal") or 0),
            float(data.get("protein") or 0),
            float(data.get("carbs") or 0),
            float(data.get("fat") or 0),
            float(data.get("fiber") or 0),
            float(data.get("sugar") or 0),
            float(data.get("salt") or 0),
            data.get("source", "manual"),
            data.get("photo_data"),
            data.get("micros_json"),
        )
    return int(row_id)


async def update_food_entry(user_id: int, entry_id: int, data: dict) -> bool:
    pool = await get_pool()
    async with pool.acquire() as conn:
        res = await conn.execute(
            """
            UPDATE food_entries SET
                log_date = COALESCE($3, log_date),
                meal_type = COALESCE($4, meal_type),
                name = $5,
                portion_label = $6,
                grams = $7,
                kcal = $8,
                protein = $9,
                carbs = $10,
                fat = $11,
                fiber = $12,
                sugar = $13,
                salt = $14,
                photo_data = COALESCE($15, photo_data),
                micros_json = COALESCE($16, micros_json)
            WHERE user_id = $1 AND id = $2
            """,
            user_id,
            entry_id,
            data.get("log_date"),
            data.get("meal_type"),
            data.get("name", "Страва"),
            data.get("portion_label", "100 г"),
            float(data.get("grams") or 100),
            float(data.get("kcal") or 0),
            float(data.get("protein") or 0),
            float(data.get("carbs") or 0),
            float(data.get("fat") or 0),
            float(data.get("fiber") or 0),
            float(data.get("sugar") or 0),
            float(data.get("salt") or 0),
            data.get("photo_data"),
            data.get("micros_json"),
        )
    return res.endswith("1")


async def save_meal_photo(user_id: int, log_date: str, meal_type: str, photo_data: str):
    await ensure_user(user_id)
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO meal_photos (user_id, log_date, meal_type, photo_data)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (user_id, log_date, meal_type) DO UPDATE
            SET photo_data = EXCLUDED.photo_data
            """,
            user_id,
            log_date,
            meal_type,
            photo_data,
        )


async def get_meal_photos(user_id: int, log_date: str) -> dict:
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT meal_type, photo_data FROM meal_photos WHERE user_id = $1 AND log_date = $2",
            user_id,
            log_date,
        )
    return {r["meal_type"]: r["photo_data"] for r in rows}


async def bulk_delete_entries(user_id: int, entry_ids: list[int]) -> int:
    if not entry_ids:
        return 0
    pool = await get_pool()
    async with pool.acquire() as conn:
        res = await conn.execute(
            "DELETE FROM food_entries WHERE user_id = $1 AND id = ANY($2::int[])",
            user_id,
            entry_ids,
        )
    return int(res.split()[-1])


async def bulk_move_entries(user_id: int, entry_ids: list[int], target_meal_type: str, target_date: Optional[str] = None) -> int:
    if not entry_ids:
        return 0
    pool = await get_pool()
    async with pool.acquire() as conn:
        if target_date:
            res = await conn.execute(
                "UPDATE food_entries SET meal_type = $3, log_date = $4 WHERE user_id = $1 AND id = ANY($2::int[])",
                user_id,
                entry_ids,
                target_meal_type,
                target_date,
            )
        else:
            res = await conn.execute(
                "UPDATE food_entries SET meal_type = $3 WHERE user_id = $1 AND id = ANY($2::int[])",
                user_id,
                entry_ids,
                target_meal_type,
            )
    return int(res.split()[-1])


async def bulk_copy_entries(user_id: int, entry_ids: list[int], target_meal_type: str, target_date: str) -> int:
    if not entry_ids:
        return 0
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT * FROM food_entries WHERE user_id = $1 AND id = ANY($2::int[])",
            user_id,
            entry_ids,
        )
        for r in rows:
            await conn.execute(
                """
                INSERT INTO food_entries
                (user_id, log_date, meal_type, name, portion_label, grams, kcal, protein, carbs, fat, fiber, sugar, salt, source, photo_data, micros_json)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16)
                """,
                user_id,
                target_date,
                target_meal_type,
                r["name"],
                r["portion_label"],
                r["grams"],
                r["kcal"],
                r["protein"],
                r["carbs"],
                r["fat"],
                r["fiber"],
                r["sugar"],
                r["salt"],
                r["source"],
                r["photo_data"],
                r["micros_json"],
            )
    return len(rows)


async def bulk_save_to_my_dishes(user_id: int, entry_ids: list[int]) -> int:
    if not entry_ids:
        return 0
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT * FROM food_entries WHERE user_id = $1 AND id = ANY($2::int[])",
            user_id,
            entry_ids,
        )
    for r in rows:
        g = float(r["grams"] or 100) or 100.0
        scale = 100.0 / g
        await upsert_catalog_food({
            "name": r["name"],
            "category": "dish",
            "kcal": round(float(r["kcal"] or 0) * scale, 1),
            "protein": round(float(r["protein"] or 0) * scale, 1),
            "carbs": round(float(r["carbs"] or 0) * scale, 1),
            "fat": round(float(r["fat"] or 0) * scale, 1),
            "fiber": round(float(r["fiber"] or 0) * scale, 1),
            "sugar": round(float(r["sugar"] or 0) * scale, 1),
            "salt": round(float(r["salt"] or 0) * scale, 2),
            "source": "user_dish",
        })
    return len(rows)


async def add_activity(user_id: int, log_date: str, title: str, minutes: int, kcal_burned: float) -> int:
    await ensure_user(user_id)
    pool = await get_pool()
    async with pool.acquire() as conn:
        row_id = await conn.fetchval(
            "INSERT INTO activities (user_id, log_date, title, minutes, kcal_burned) VALUES ($1, $2, $3, $4, $5) RETURNING id",
            user_id,
            log_date,
            title,
            int(minutes),
            float(kcal_burned),
        )
    return int(row_id)


async def add_water(user_id: int, log_date: str, delta_ml: int) -> int:
    await ensure_user(user_id)
    pool = await get_pool()
    async with pool.acquire() as conn:
        new_val = await conn.fetchval(
            """
            INSERT INTO water_logs (user_id, log_date, water_ml)
            VALUES ($1, $2, GREATEST(0, $3))
            ON CONFLICT (user_id, log_date) DO UPDATE
            SET water_ml = GREATEST(0, water_logs.water_ml + $3)
            RETURNING water_ml
            """,
            user_id,
            log_date,
            int(delta_ml),
        )
    return int(new_val or 0)


async def save_user_metrics(user_id: int, data: dict):
    await ensure_user(user_id)
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO user_metrics
            (user_id, log_date, weight, chest, waist, hips, fat_pct, neck, belly, visceral_fat, muscle_pct, water_pct, thigh, calf, arm)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15)
            ON CONFLICT (user_id, log_date) DO UPDATE SET
                weight = COALESCE(EXCLUDED.weight, user_metrics.weight),
                chest = COALESCE(EXCLUDED.chest, user_metrics.chest),
                waist = COALESCE(EXCLUDED.waist, user_metrics.waist),
                hips = COALESCE(EXCLUDED.hips, user_metrics.hips),
                fat_pct = COALESCE(EXCLUDED.fat_pct, user_metrics.fat_pct),
                neck = COALESCE(EXCLUDED.neck, user_metrics.neck),
                belly = COALESCE(EXCLUDED.belly, user_metrics.belly),
                visceral_fat = COALESCE(EXCLUDED.visceral_fat, user_metrics.visceral_fat),
                muscle_pct = COALESCE(EXCLUDED.muscle_pct, user_metrics.muscle_pct),
                water_pct = COALESCE(EXCLUDED.water_pct, user_metrics.water_pct),
                thigh = COALESCE(EXCLUDED.thigh, user_metrics.thigh),
                calf = COALESCE(EXCLUDED.calf, user_metrics.calf),
                arm = COALESCE(EXCLUDED.arm, user_metrics.arm)
            """,
            user_id,
            data.get("log_date", date.today().isoformat()),
            data.get("weight"),
            data.get("chest"),
            data.get("waist"),
            data.get("hips"),
            data.get("fat_pct"),
            data.get("neck"),
            data.get("belly"),
            data.get("visceral_fat"),
            data.get("muscle_pct"),
            data.get("water_pct"),
            data.get("thigh"),
            data.get("calf"),
            data.get("arm"),
        )


async def get_user_metrics(user_id: int) -> list[dict]:
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT * FROM user_metrics WHERE user_id = $1 ORDER BY log_date ASC",
            user_id,
        )
    return [dict(r) for r in rows]


async def delete_user_metrics(user_id: int, log_date: str):
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "DELETE FROM user_metrics WHERE user_id = $1 AND log_date = $2",
            user_id,
            log_date,
        )


async def save_user_profile(user_id: int, country: str = "ua", goal: str = "deficit"):
    await ensure_user(user_id)
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO user_profiles (user_id, country, goal)
            VALUES ($1, $2, $3)
            ON CONFLICT (user_id) DO UPDATE SET
                country = EXCLUDED.country,
                goal = EXCLUDED.goal
            """,
            user_id,
            country,
            goal,
        )


async def get_user_profile(user_id: int) -> dict:
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM user_profiles WHERE user_id = $1", user_id)
    if row:
        return dict(row)
    return {"user_id": user_id, "country": "ua", "goal": "deficit", "height": 175.0, "age": 30, "activity_factor": 1.25}


def estimate_macros_fallback(text: str) -> dict:
    return {
        "title": text.strip() or "Страва",
        "grams": 100,
        "calories": 120,
        "protein": 5.0,
        "fat": 4.0,
        "carbs": 15.0,
        "fiber": 1.0,
        "sugar": 2.0,
        "salt": 0.3,
        "advice": "Додано з базовою оцінкою (AI недоступний).",
    }
