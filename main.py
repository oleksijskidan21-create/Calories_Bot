import asyncio
import os
from contextlib import asynccontextmanager
from datetime import date
from typing import List, Optional

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv()

from bot import bot, dp
from database import (
    add_food_log,
    add_sleep_log,
    calculate_kbju,
    create_custom_product,
    delete_food_logs,
    get_day_summary,
    get_or_create_user,
    init_db,
    search_products,
    update_user_profile,
)
from scheduler import setup_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    scheduler = setup_scheduler(bot)
    polling_task = asyncio.create_task(dp.start_polling(bot))
    yield
    polling_task.cancel()
    scheduler.shutdown(wait=False)
    await bot.session.close()


app = FastAPI(title="Calorie & KBJU Mini App", lifespan=lifespan)
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")


class AddLogRequest(BaseModel):
    user_id: int
    log_date: str
    meal_type: str
    name_uk: str
    name_en: Optional[str] = None
    grams: float
    calories: float
    protein: float
    fat: float
    carbs: float
    sugar: float = 0
    salt: float = 0
    calcium: float = 0
    magnesium: float = 0


class DeleteLogsRequest(BaseModel):
    user_id: int
    log_ids: List[int]


class CustomProductRequest(BaseModel):
    user_id: int
    barcode: Optional[str] = None
    name_uk: str
    name_en: Optional[str] = None
    calories: float
    protein: float
    fat: float
    carbs: float
    sugar: float = 0
    salt: float = 0
    calcium: float = 0
    magnesium: float = 0


class SleepRequest(BaseModel):
    user_id: int
    log_date: str
    hours: float
    quality: str = "good"


class ProfileUpdateRequest(BaseModel):
    user_id: int
    lang: Optional[str] = None
    gender: Optional[str] = None
    age: Optional[int] = None
    height: Optional[float] = None
    weight: Optional[float] = None
    activity: Optional[str] = None
    goal: Optional[str] = None
    diet: Optional[str] = None


@app.get("/")
async def index():
    return FileResponse("static/index.html")


@app.get("/api/summary")
async def api_summary(user_id: int, log_date: Optional[str] = None):
    d = log_date or date.today().isoformat()
    return await get_day_summary(user_id, d)


@app.post("/api/logs")
async def api_add_log(req: AddLogRequest):
    ok, entry = await add_food_log(
        user_id=req.user_id,
        log_date=req.log_date,
        meal_type=req.meal_type,
        name_uk=req.name_uk,
        name_en=req.name_en or req.name_uk,
        grams=req.grams,
        per100=req.model_dump(),
    )
    if not ok:
        raise HTTPException(status_code=403, detail="FREE_LIMIT_REACHED")
    return {"status": "ok", "entry": entry}


@app.post("/api/logs/delete")
async def api_delete_logs(req: DeleteLogsRequest):
    await delete_food_logs(req.user_id, req.log_ids)
    return {"status": "ok"}


@app.get("/api/products")
async def api_products(user_id: int = 0, q: str = "", barcode: str = ""):
    items = await search_products(query=q, barcode=barcode, user_id=user_id)
    return {"items": items}


@app.post("/api/products")
async def api_create_product(req: CustomProductRequest):
    prod_id = await create_custom_product(req.user_id, req.model_dump())
    return {"status": "ok", "id": prod_id}


@app.post("/api/sleep")
async def api_sleep(req: SleepRequest):
    await add_sleep_log(req.user_id, req.log_date, req.hours, req.quality)
    return {"status": "ok"}


@app.post("/api/profile")
async def api_profile(req: ProfileUpdateRequest):
    user = await get_or_create_user(req.user_id)
    merged = {**user, **{k: v for k, v in req.model_dump().items() if v is not None and k != "user_id"}}
    kbju = calculate_kbju(
        gender=merged["gender"],
        age=int(merged["age"]),
        height=float(merged["height"]),
        weight=float(merged["weight"]),
        activity=merged["activity"],
        goal=merged["goal"],
        diet=merged["diet"],
    )
    await update_user_profile(
        req.user_id,
        lang=merged["lang"],
        gender=merged["gender"],
        age=merged["age"],
        height=merged["height"],
        weight=merged["weight"],
        activity=merged["activity"],
        goal=merged["goal"],
        diet=merged["diet"],
        onboarded=1,
        **kbju,
    )
    return await get_day_summary(req.user_id, date.today().isoformat())


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
