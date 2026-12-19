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


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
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


class WaterReq(BaseModel):
    user_id: int = 1001
    log_date: Optional[str] = None
    delta_ml: int = 250


class InvoiceReq(BaseModel):
    user_id: int
    plan: str = "month"  # "month" | "year"


async def _fetch_openfoodfacts(query: str) -> list[dict]:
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
                    "https://ua.openfoodfacts.org/cgi/search.pl",
                    params={
                        "search_terms": q,
                        "search_simple": 1,
                        "action": "process",
                        "json": 1,
                        "page_size": 25,
                        "lc": "uk",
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
async def api_search_foods(q: str = "", category: str = "all"):
    items = await search_foods_db(q, category, limit=30)
    if q.strip() and len(items) < 15:
        off_items = await _fetch_openfoodfacts(q)
        existing_names = {x["name"].lower() for x in items}
        for o in off_items:
            if o["name"].lower() not in existing_names:
                items.append(o)
                existing_names.add(o["name"].lower())
    return {"items": items}


@app.get("/api/day")
async def api_get_day(user_id: int = 1001, log_date: Optional[str] = None):
    d = log_date or date.today().isoformat()
    return await get_day_summary(user_id, d)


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
