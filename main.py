import asyncio
import os
from contextlib import asynccontextmanager

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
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
    set_daily_goal,
    set_pro,
)

ADMIN_PRO_CODE = os.getenv("ADMIN_PRO_CODE", "").strip()
ADMIN_IDS = {
    int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
}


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


class GoalReq(BaseModel):
    user_id: int
    daily_goal: int


class AdminProCodeReq(BaseModel):
    user_id: int
    code: str = ""
    days: int = 365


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
async def api_state(user_id: int):
    return await get_day_state(user_id)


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
    total = await add_water(req.user_id, req.ml)
    return {"water_ml": total}


@app.post("/api/goal")
async def api_goal(req: GoalReq):
    goal = await set_daily_goal(req.user_id, req.daily_goal)
    return {"daily_goal": goal}


@app.post("/api/admin/activate-pro")
async def api_admin_activate_pro(req: AdminProCodeReq):
    code = (req.code or "").strip()
    is_admin_id = req.user_id in ADMIN_IDS
    code_ok = bool(ADMIN_PRO_CODE and code == ADMIN_PRO_CODE)
    if not (code_ok or is_admin_id):
        raise HTTPException(status_code=403, detail="Невірний адмін-код або недостатньо прав")
    res = await set_pro(req.user_id, days=req.days)
    return {"ok": True, **res}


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
