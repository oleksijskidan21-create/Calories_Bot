import os
from contextlib import asynccontextmanager
from datetime import date
from typing import Optional

import httpx
import uvicorn
from aiogram import Bot
from aiogram.types import LabeledPrice
from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ai_nutrition import analyze_food_text_ai, analyze_activity_ai
from database import (
    init_db,
    search_foods_db,
    upsert_catalog_food,
    get_day_summary,
    add_food_entry,
    bulk_delete_entries,
    bulk_move_entries,
    bulk_copy_entries,
    bulk_save_to_my_dishes,
    add_activity,
    add_water,
    set_user_pro,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS = {
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}

EXTRA_SEED_FOODS = [
    {"name": "Чай з імбиром та лимоном", "category": "product", "kcal": 5, "protein": 0.1, "carbs": 1.1, "fat": 0.0, "fiber": 0.1, "sugar": 0.5, "salt": 0.0},
    {"name": "Чай з імбиром, лимоном та медом", "category": "product", "kcal": 22, "protein": 0.1, "carbs": 5.5, "fat": 0.0, "fiber": 0.1, "sugar": 5.0, "salt": 0.0},
    {"name": "Чай чорний без цукру", "category": "product", "kcal": 1, "protein": 0.0, "carbs": 0.2, "fat": 0.0, "fiber": 0.0, "sugar": 0.0, "salt": 0.0},
    {"name": "Чай зелений без цукру", "category": "product", "kcal": 1, "protein": 0.0, "carbs": 0.0, "fat": 0.0, "fiber": 0.0, "sugar": 0.0, "salt": 0.0},
    {"name": "Чай з лимоном", "category": "product", "kcal": 3, "protein": 0.0, "carbs": 0.7, "fat": 0.0, "fiber": 0.0, "sugar": 0.2, "salt": 0.0},
    {"name": "Кава американо без цукру", "category": "product", "kcal": 2, "protein": 0.1, "carbs": 0.0, "fat": 0.0, "fiber": 0.0, "sugar": 0.0, "salt": 0.0},
    {"name": "Кава лате на молоці", "category": "product", "kcal": 48, "protein": 2.4, "carbs": 4.2, "fat": 2.4, "fiber": 0.0, "sugar": 4.0, "salt": 0.08},
    {"name": "Капучино без цукру", "category": "product", "kcal": 42, "protein": 2.2, "carbs": 3.5, "fat": 2.1, "fiber": 0.0, "sugar": 3.2, "salt": 0.07},
    {"name": "Вода з лимоном", "category": "product", "kcal": 3, "protein": 0.0, "carbs": 0.8, "fat": 0.0, "fiber": 0.1, "sugar": 0.2, "salt": 0.0},
    {"name": "Узвар без цукру", "category": "product", "kcal": 18, "protein": 0.2, "carbs": 4.3, "fat": 0.0, "fiber": 0.3, "sugar": 3.5, "salt": 0.0},
    {"name": "Компот ягідний", "category": "product", "kcal": 35, "protein": 0.1, "carbs": 8.6, "fat": 0.0, "fiber": 0.2, "sugar": 7.8, "salt": 0.0},
    {"name": "Яблуко чемпіон", "category": "product", "kcal": 47, "protein": 0.4, "carbs": 11.8, "fat": 0.4, "fiber": 2.0, "sugar": 9.8, "salt": 0.0},
    {"name": "Яблуко Голден", "category": "product", "kcal": 66, "protein": 0.3, "carbs": 15.0, "fat": 0.2, "fiber": 2.4, "sugar": 10.5, "salt": 0.0},
    {"name": "Яблуко Гала", "category": "product", "kcal": 54, "protein": 0.3, "carbs": 13.0, "fat": 0.2, "fiber": 2.2, "sugar": 10.0, "salt": 0.0},
    {"name": "Мандарин клементина", "category": "product", "kcal": 38, "protein": 0.8, "carbs": 7.5, "fat": 0.2, "fiber": 1.7, "sugar": 6.8, "salt": 0.0},
    {"name": "Банан", "category": "product", "kcal": 89, "protein": 1.1, "carbs": 22.8, "fat": 0.3, "fiber": 2.6, "sugar": 12.2, "salt": 0.0},
    {"name": "Волоські горіхи", "category": "product", "kcal": 718, "protein": 15.2, "carbs": 13.7, "fat": 65.2, "fiber": 6.7, "sugar": 2.6, "salt": 0.01},
    {"name": "Авокадо", "category": "product", "kcal": 160, "protein": 2.0, "carbs": 8.5, "fat": 14.7, "fiber": 6.7, "sugar": 0.7, "salt": 0.02},
    {"name": "Цукерки Метеорит арахісовий з карамеллю", "category": "product", "kcal": 557, "protein": 12.0, "carbs": 47.0, "fat": 35.0, "fiber": 3.5, "sugar": 38.0, "salt": 0.15},
    {"name": "Пташине молоко з ванільно-вершковим смаком", "category": "product", "kcal": 363, "protein": 2.8, "carbs": 57.0, "fat": 14.0, "fiber": 0.5, "sugar": 48.0, "salt": 0.1},
    {"name": "Шоколад молочний з кремовою начинкою", "category": "product", "kcal": 484, "protein": 6.5, "carbs": 56.0, "fat": 26.0, "fiber": 2.0, "sugar": 50.0, "salt": 0.2},
    {"name": "Зефір біло-рожевий", "category": "product", "kcal": 326, "protein": 0.8, "carbs": 79.8, "fat": 0.1, "fiber": 1.0, "sugar": 68.0, "salt": 0.05},
    {"name": "Куряче філе відварене", "category": "product", "kcal": 137, "protein": 29.8, "carbs": 0.0, "fat": 1.8, "fiber": 0.0, "sugar": 0.0, "salt": 0.2},
    {"name": "Яйце куряче варене", "category": "product", "kcal": 155, "protein": 12.6, "carbs": 1.1, "fat": 10.6, "fiber": 0.0, "sugar": 0.6, "salt": 0.35},
    {"name": "Сир кисломолочний 5%", "category": "product", "kcal": 121, "protein": 17.2, "carbs": 1.8, "fat": 5.0, "fiber": 0.0, "sugar": 1.8, "salt": 0.1},
    {"name": "Гречка варена", "category": "product", "kcal": 110, "protein": 4.2, "carbs": 21.3, "fat": 1.1, "fiber": 2.7, "sugar": 0.4, "salt": 0.01},
    {"name": "Рис басматі варений", "category": "product", "kcal": 121, "protein": 3.5, "carbs": 25.2, "fat": 0.4, "fiber": 0.4, "sugar": 0.1, "salt": 0.0},
    {"name": "Вівсянка на воді", "category": "product", "kcal": 88, "protein": 3.0, "carbs": 15.0, "fat": 1.7, "fiber": 2.2, "sugar": 0.5, "salt": 0.01},
    {"name": "Хліб цільнозерновий", "category": "product", "kcal": 247, "protein": 10.5, "carbs": 42.0, "fat": 3.4, "fiber": 6.8, "sugar": 4.0, "salt": 1.1},
    {"name": "Сметана 15%", "category": "product", "kcal": 158, "protein": 2.6, "carbs": 3.6, "fat": 15.0, "fiber": 0.0, "sugar": 3.6, "salt": 0.1},
    {"name": "Йогурт грецький 2%", "category": "product", "kcal": 73, "protein": 9.5, "carbs": 3.8, "fat": 2.0, "fiber": 0.0, "sugar": 3.6, "salt": 0.1},
    {"name": "Курячі стегенця з імбиром та апельсином", "category": "recipe", "kcal": 157, "protein": 13.0, "carbs": 3.0, "fat": 10.0, "fiber": 1.0, "sugar": 2.0, "salt": 0.6},
    {"name": "Курячі гомілки медово-гірчичні", "category": "recipe", "kcal": 185, "protein": 15.0, "carbs": 3.0, "fat": 16.0, "fiber": 0.2, "sugar": 2.5, "salt": 0.7},
    {"name": "Салат з мідіями та апельсинами", "category": "recipe", "kcal": 110, "protein": 6.0, "carbs": 6.0, "fat": 7.0, "fiber": 2.0, "sugar": 3.5, "salt": 0.5},
    {"name": "Салат з гранатом та куркою", "category": "recipe", "kcal": 96, "protein": 9.0, "carbs": 8.0, "fat": 3.0, "fiber": 1.0, "sugar": 5.0, "salt": 0.4},
    {"name": "Швидкі мариновані печериці", "category": "recipe", "kcal": 100, "protein": 4.0, "carbs": 3.0, "fat": 8.0, "fiber": 0.3, "sugar": 1.0, "salt": 0.8},
    {"name": "Конвертики з куркою та помідором", "category": "dish", "kcal": 140, "protein": 14.5, "carbs": 9.5, "fat": 4.8, "fiber": 0.9, "sugar": 1.5, "salt": 0.6},
    {"name": "Куряча грудка з ананасами та сиром", "category": "dish", "kcal": 100, "protein": 16.0, "carbs": 3.5, "fat": 2.4, "fiber": 0.4, "sugar": 2.8, "salt": 0.5},
    {"name": "Курячі білкові вафлі", "category": "dish", "kcal": 99, "protein": 15.2, "carbs": 4.5, "fat": 2.1, "fiber": 0.5, "sugar": 0.8, "salt": 0.5},
    {"name": "М'ясні бомбочки з грибами", "category": "dish", "kcal": 220, "protein": 17.5, "carbs": 4.2, "fat": 14.8, "fiber": 0.8, "sugar": 1.0, "salt": 0.8},
    {"name": "Паштет з курячої грудки і сиру", "category": "dish", "kcal": 194, "protein": 22.0, "carbs": 1.8, "fat": 10.9, "fiber": 0.0, "sugar": 0.5, "salt": 0.7},
    {"name": "ПП салатик з кукурудзою", "category": "dish", "kcal": 84, "protein": 7.5, "carbs": 8.2, "fat": 2.1, "fiber": 1.8, "sugar": 2.5, "salt": 0.4},
    {"name": "Салат з ананасом та креветками", "category": "dish", "kcal": 62, "protein": 9.8, "carbs": 4.2, "fat": 0.8, "fiber": 0.6, "sugar": 3.0, "salt": 0.4},
    {"name": "Борщ український з куркою", "category": "dish", "kcal": 68, "protein": 4.5, "carbs": 6.8, "fat": 2.4, "fiber": 1.8, "sugar": 2.1, "salt": 0.6},
    {"name": "Сирники класичні", "category": "dish", "kcal": 220, "protein": 14.0, "carbs": 18.0, "fat": 10.0, "fiber": 0.6, "sugar": 8.5, "salt": 0.3},
    {"name": "Омлет із 2 яєць з молоком", "category": "dish", "kcal": 142, "protein": 10.5, "carbs": 1.8, "fat": 10.2, "fiber": 0.0, "sugar": 1.2, "salt": 0.45},
    {"name": "Салат Цезар з куркою", "category": "dish", "kcal": 158, "protein": 12.0, "carbs": 5.5, "fat": 9.8, "fiber": 1.2, "sugar": 1.1, "salt": 0.7},
]

USER_METRICS_STORE: dict[int, list[dict]] = {}
USER_PROFILE_STORE: dict[int, dict] = {}


def _calc_kcal_from_weight(
    weight: float,
    height: float = 175.0,
    age: int = 30,
    factor: float = 1.25,
    goal: str = "deficit",
) -> float:
    bmr = 10 * weight + 6.25 * height - 5 * age + 5
    tdee = bmr * factor
    if goal == "deficit":
        return round(max(1400, tdee - 500))
    if goal == "surplus":
        return round(tdee + 300)
    return round(tdee)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    for item in EXTRA_SEED_FOODS:
        try:
            await upsert_catalog_food({**item, "source": "seed"})
        except Exception:
            pass
    yield


app = FastAPI(title="CaloLaba Mini App", lifespan=lifespan)
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")


class FoodEntryReq(BaseModel):
    user_id: int = 1001
    log_date: Optional[str] = None
    meal_type: str = "breakfast"
    name: str
    portion_label: str = "100 г"
    grams: float = 100
    kcal: float = 0
    protein: float = 0
    carbs: float = 0
    fat: float = 0
    fiber: float = 0
    sugar: float = 0
    salt: float = 0
    source: str = "manual"


class BulkActionReq(BaseModel):
    user_id: int = 1001
    entry_ids: list[int]
    target_meal_type: str = "breakfast"
    target_date: Optional[str] = None


class ActivityReq(BaseModel):
    user_id: int = 1001
    log_date: Optional[str] = None
    title: str
    minutes: int = 30
    kcal_burned: float = 0


class ActivityAiReq(BaseModel):
    user_id: int = 1001
    title: str
    minutes: int = 30


class WaterReq(BaseModel):
    user_id: int = 1001
    log_date: Optional[str] = None
    delta_ml: int = 250


class InvoiceReq(BaseModel):
    user_id: int
    plan: str = "month"


class AiLookupReq(BaseModel):
    query: str


class MetricsReq(BaseModel):
    user_id: int = 1001
    log_date: Optional[str] = None
    weight: Optional[float] = None
    chest: Optional[float] = None
    waist: Optional[float] = None
    hips: Optional[float] = None
    fat_pct: Optional[float] = None
    neck: Optional[float] = None
    belly: Optional[float] = None
    visceral_fat: Optional[float] = None
    muscle_pct: Optional[float] = None
    water_pct: Optional[float] = None
    thigh: Optional[float] = None
    calf: Optional[float] = None
    arm: Optional[float] = None


async def _fetch_openfoodfacts(query: str, country: str = "ua") -> list[dict]:
    q = (query or "").strip()
    if len(q) < 2:
        return []
    results = []
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            if q.isdigit() and len(q) >= 8:
                resp = await client.get(f"https://world.openfoodfacts.org/api/v0/product/{q}.json")
                if resp.status_code == 200:
                    data = resp.json()
                    products = [data["product"]] if data.get("status") == 1 and data.get("product") else []
                else:
                    products = []
            else:
                resp = await client.get(
                    f"https://{country if country != 'world' else 'world'}.openfoodfacts.org/cgi/search.pl",
                    params={
                        "search_terms": q,
                        "search_simple": 1,
                        "action": "process",
                        "json": 1,
                        "page_size": 25,
                        "lc": "uk" if country == "ua" else ("pl" if country == "pl" else ("de" if country == "de" else "en")),
                    },
                )
                products = resp.json().get("products", []) if resp.status_code == 200 else []

        for p in products:
            name = (p.get("product_name_uk") or p.get("product_name") or "").strip()
            nut = p.get("nutriments") or {}
            kcal = nut.get("energy-kcal_100g") or nut.get("energy-kcal")
            if not name or kcal is None:
                continue
            item = {
                "name": name,
                "category": "product",
                "barcode": p.get("code"),
                "kcal": round(float(kcal or 0), 1),
                "protein": round(float(nut.get("proteins_100g") or 0), 1),
                "carbs": round(float(nut.get("carbohydrates_100g") or 0), 1),
                "fat": round(float(nut.get("fat_100g") or 0), 1),
                "fiber": round(float(nut.get("fiber_100g") or 0), 1),
                "sugar": round(float(nut.get("sugars_100g") or 0), 1),
                "salt": round(float(nut.get("salt_100g") or 0), 2),
                "source": "off",
            }
            results.append(item)
            await upsert_catalog_food(item)
    except Exception:
        pass
    return results


@app.get("/")
async def index():
    if os.path.exists("static/index.html"):
        return FileResponse("static/index.html")
    if os.path.exists("index.html"):
        return FileResponse("index.html")
    return HTMLResponse("<h1>index.html not found</h1>")


@app.get("/api/foods/search")
async def api_search_foods(q: str = "", category: str = "all", country: str = "ua"):
    items = await search_foods_db(q, category, limit=40)
    ql = q.strip().lower()
    existing_names = {x["name"].lower() for x in items}
    for s in EXTRA_SEED_FOODS:
        if (category == "all" or s["category"] == category) and (not ql or ql in s["name"].lower()):
            if s["name"].lower() not in existing_names:
                items.append({**s, "source": "seed"})
                existing_names.add(s["name"].lower())
    if ql and len(items) < 15:
        off_items = await _fetch_openfoodfacts(q, country)
        for o in off_items:
            if o["name"].lower() not in existing_names:
                items.append(o)
                existing_names.add(o["name"].lower())
    return {"items": items[:40]}


@app.post("/api/foods/ai-lookup")
async def api_ai_lookup(req: AiLookupReq):
    q = (req.query or "").strip()
    if not q:
        return {"ok": False, "error": "Empty query"}
    try:
        data = await analyze_food_text_ai(f"{q} 100 г")
        is_fallback = bool(data.pop("_is_fallback", False))
        grams = float(data.get("grams") or 100) or 100.0
        scale = 100.0 / grams
        item = {
            "name": data.get("title") or q,
            "category": "dish",
            "kcal": round(float(data.get("calories") or 0) * scale, 1),
            "protein": round(float(data.get("protein") or 0) * scale, 1),
            "carbs": round(float(data.get("carbs") or 0) * scale, 1),
            "fat": round(float(data.get("fat") or 0) * scale, 1),
            "fiber": round(float(data.get("fiber") or 0) * scale, 1),
            "sugar": round(float(data.get("sugar") or 0) * scale, 1),
            "salt": round(float(data.get("salt") or 0) * scale, 2),
            "source": "fallback" if is_fallback else "ai",
        }
        if not is_fallback:
            try:
                await upsert_catalog_food(item)
            except Exception:
                pass
        return {"ok": True, "item": item, "is_fallback": is_fallback}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/activity/ai-lookup")
async def api_activity_ai_lookup(req: ActivityAiReq):
    metrics = USER_METRICS_STORE.get(req.user_id, [])
    weight = float(metrics[-1]["weight"]) if (metrics and metrics[-1].get("weight")) else 85.0
    res = await analyze_activity_ai(req.title, req.minutes, weight)
    return {"ok": True, "item": res}



class ProfileReq(BaseModel):
    user_id: int = 1001
    country: str = "ua"
    goal: str = "deficit"


@app.post("/api/profile")
async def api_save_profile(req: ProfileReq):
    prof = USER_PROFILE_STORE.setdefault(req.user_id, {})
    prof["country"] = req.country
    prof["goal"] = req.goal
    return {"status": "ok", "profile": prof}


@app.get("/api/metrics")
async def api_get_metrics(user_id: int = 1001):
    items = USER_METRICS_STORE.get(user_id, [])
    return {"items": items}


@app.post("/api/metrics")
async def api_save_metrics(req: MetricsReq):
    d = req.log_date or date.today().isoformat()
    lst = USER_METRICS_STORE.setdefault(req.user_id, [])
    row = req.model_dump()
    row["log_date"] = d
    idx = next((i for i, x in enumerate(lst) if x.get("log_date") == d), None)
    if idx is not None:
        lst[idx] = row
    else:
        lst.append(row)
        lst.sort(key=lambda x: x["log_date"])
    return {"status": "ok", "items": lst}


@app.get("/api/day")
async def api_get_day(user_id: int = 1001, log_date: Optional[str] = None):
    d = log_date or date.today().isoformat()
    data = await get_day_summary(user_id, d)
    if user_id in ADMIN_IDS:
        data["user"]["is_pro"] = True

    prof = USER_PROFILE_STORE.get(user_id, {})
    goal = prof.get("goal", "deficit")
    height = float(prof.get("height", 175.0))
    age = int(prof.get("age", 30))
    factor = float(prof.get("activity_factor", 1.25))

    metrics = USER_METRICS_STORE.get(user_id, [])
    if metrics:
        last = metrics[-1]
        prev = metrics[-2] if len(metrics) >= 2 else None
        w = last.get("weight")
        delta = round(float(w) - float(prev["weight"]), 1) if (w is not None and prev and prev.get("weight") is not None) else 0.0
        data["user"]["weight"] = w
        data["user"]["weight_delta"] = delta
        if w:
            data["user"]["daily_kcal_goal"] = _calc_kcal_from_weight(float(w), height, age, factor, goal)
    else:
        data["user"]["weight"] = None
        data["user"]["weight_delta"] = 0.0

    data["user"]["goal_type"] = goal
    return data


@app.post("/api/food")
async def api_add_food(req: FoodEntryReq):
    d = req.log_date or date.today().isoformat()
    data = req.model_dump()
    data["log_date"] = d
    entry_id = await add_food_entry(req.user_id, data)
    return {"status": "ok", "id": entry_id}


@app.post("/api/food/bulk/delete")
async def api_bulk_delete(req: BulkActionReq):
    count = await bulk_delete_entries(req.user_id, req.entry_ids)
    return {"status": "ok", "deleted": count}


@app.post("/api/food/bulk/move")
async def api_bulk_move(req: BulkActionReq):
    count = await bulk_move_entries(req.user_id, req.entry_ids, req.target_meal_type, req.target_date)
    return {"status": "ok", "moved": count}


@app.post("/api/food/bulk/copy")
async def api_bulk_copy(req: BulkActionReq):
    d = req.target_date or date.today().isoformat()
    count = await bulk_copy_entries(req.user_id, req.entry_ids, req.target_meal_type, d)
    return {"status": "ok", "copied": count}


@app.post("/api/food/bulk/save-dishes")
async def api_bulk_save_dishes(req: BulkActionReq):
    count = await bulk_save_to_my_dishes(req.user_id, req.entry_ids)
    return {"status": "ok", "saved": count}


@app.post("/api/activity")
async def api_add_activity(req: ActivityReq):
    d = req.log_date or date.today().isoformat()
    aid = await add_activity(req.user_id, d, req.title, req.minutes, req.kcal_burned)
    return {"status": "ok", "id": aid}


@app.post("/api/water")
async def api_add_water(req: WaterReq):
    d = req.log_date or date.today().isoformat()
    new_ml = await add_water(req.user_id, d, req.delta_ml)
    return {"status": "ok", "water_ml": new_ml}


@app.post("/api/payments/create-invoice")
async def api_create_invoice(req: InvoiceReq):
    if not BOT_TOKEN:
        return {"ok": False, "error": "BOT_TOKEN not configured"}
    is_year = req.plan == "year"
    days = 365 if is_year else 30
    amount = 1800 if is_year else 500
    title = "CaloLaba PRO (1 рік)" if is_year else "CaloLaba PRO (1 місяць)"
    bot = Bot(token=BOT_TOKEN)
    try:
        link = await bot.create_invoice_link(
            title=title,
            description="Цукор/сіль, безліміт AI-фотосканера, без реклами та аналіз раціону",
            payload=f"pro_{days}_{req.user_id}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=title, amount=amount)],
        )
        return {"ok": True, "invoice_link": link}
    finally:
        await bot.session.close()


@app.post("/api/pro/toggle")
async def api_toggle_pro(user_id: int = 1001, enable: bool = True):
    await set_user_pro(user_id, enable)
    return {"status": "ok", "is_pro": enable}


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
