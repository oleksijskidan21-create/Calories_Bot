import asyncio
import os
from contextlib import asynccontextmanager

import httpx
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv()

from bot import bot, dp
from database import (
    add_food_entry,
    add_water,
    delete_food_entry,
    get_day_state,
    init_db,
    is_owner,
    search_foods,
    set_daily_goal,
    set_pro,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    polling_task = asyncio.create_task(dp.start_polling(bot))
    try:
        yield
    finally:
        polling_task.cancel()
        await bot.session.close()


app = FastAPI(title="CaloLaba Mini App", lifespan=lifespan)
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")


class FoodCreate(BaseModel):
    user_id: int
    title: str
    meal_type: str = "breakfast"
    log_date: str | None = None
    grams: float = 100
    calories: float = 0
    protein: float = 0
    fat: float = 0
    carbs: float = 0
    sugar: float = 0
    sodium: float = 0
    calcium: float = 0
    magnesium: float = 0


class WaterReq(BaseModel):
    user_id: int
    ml: int = 250
    log_date: str | None = None


class GoalReq(BaseModel):
    user_id: int
    daily_goal: int


class InvoiceReq(BaseModel):
    user_id: int
    plan: str = "month"  # month | year


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def index():
    for path in ("static/index.html", "index.html"):
        if os.path.exists(path):
            return FileResponse(path)
    return HTMLResponse("<h1>CaloLaba Mini App</h1>", status_code=200)


@app.get("/api/state")
async def api_state(user_id: int, date: str | None = None):
    return await get_day_state(user_id, target_date=date)


@app.get("/api/foods/search")
async def api_foods_search(q: str = Query(default="", max_length=60)):
    return {"items": search_foods(q, limit=10)}


@app.get("/api/foods/barcode/{code}")
async def api_food_barcode(code: str):
    barcode = code.strip()
    if not barcode.isdigit():
        raise HTTPException(status_code=400, detail="Штрих-код має містити лише цифри")
    url = f"https://world.openfoodfacts.org/api/v0/product/{barcode}.json"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                raise HTTPException(status_code=404, detail="Продукт не знайдено")
            data = resp.json()
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=502, detail="Не вдалося зв'язатися з базою штрих-кодів")

    if data.get("status") != 1 or not data.get("product"):
        raise HTTPException(status_code=404, detail="Продукт з таким штрих-кодом не знайдено")

    p = data["product"]
    n = p.get("nutriments") or {}
    title = (p.get("product_name_uk") or p.get("product_name") or p.get("generic_name") or f"Товар {barcode}").strip()
    kcal = n.get("energy-kcal_100g") or (float(n.get("energy_100g") or 0) / 4.184)
    return {
        "barcode": barcode,
        "title": title[:100],
        "calories": round(float(kcal or 0), 1),
        "protein": round(float(n.get("proteins_100g") or 0), 1),
        "fat": round(float(n.get("fat_100g") or 0), 1),
        "carbs": round(float(n.get("carbohydrates_100g") or 0), 1),
        "sugar": round(float(n.get("sugars_100g") or 0), 1),
        "sodium": round(float(n.get("sodium_100g") or 0) * 1000, 1),
        "calcium": round(float(n.get("calcium_100g") or 0) * 1000, 1),
        "magnesium": round(float(n.get("magnesium_100g") or 0) * 1000, 1),
    }


@app.post("/api/food")
async def api_food(req: FoodCreate):
    ok, msg = await add_food_entry(req.user_id, req.model_dump())
    if not ok:
        raise HTTPException(status_code=402, detail=msg)
    return {"status": "ok"}


@app.delete("/api/food/{entry_id}")
async def api_delete_food(entry_id: int, user_id: int):
    deleted = await delete_food_entry(user_id, entry_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Запис не знайдено")
    return {"status": "ok"}


@app.post("/api/water")
async def api_water(req: WaterReq):
    total = await add_water(req.user_id, req.ml, log_date=req.log_date)
    return {"water_ml": total}


@app.post("/api/goal")
async def api_goal(req: GoalReq):
    goal = await set_daily_goal(req.user_id, req.daily_goal)
    return {"daily_goal": goal}


@app.post("/api/payments/create-invoice")
async def api_create_invoice(req: InvoiceReq):
    is_year = req.plan == "year"
    amount = 1800 if is_year else 500
    days = 365 if is_year else 30
    title = "CaloLaba PRO (1 рік)" if is_year else "CaloLaba PRO (1 місяць)"
    payload = f"pro_{days}_{req.user_id}"
    link = await bot.create_invoice_link(
        title=title,
        description="Безліміт записів та мікроелементи",
        payload=payload,
        currency="XTR",
        prices=[{"label": title, "amount": amount}],
    )
    return {"invoice_link": link, "payload": payload}


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
