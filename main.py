import asyncio
import os
from contextlib import asynccontextmanager
from typing import Optional

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

load_dotenv()

from ai_nutrition import analyze_food_photo_ai, analyze_food_text_ai
from bot import bot, dp
from database import (
    add_food_entry,
    add_water,
    delete_food_entry,
    get_day_state,
    init_db,
    search_foods,
    set_daily_goal,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    polling_task = asyncio.create_task(dp.start_polling(bot))
    yield
    polling_task.cancel()
    await bot.session.close()


app = FastAPI(title="CaloLaba", lifespan=lifespan)


class AiEstimateRequest(BaseModel):
    text: str


class GoalRequest(BaseModel):
    user_id: int
    daily_goal: int


class WaterRequest(BaseModel):
    user_id: int
    ml: int = 250
    log_date: Optional[str] = None


class FoodCreateRequest(BaseModel):
    user_id: int
    title: str
    meal_type: str = "breakfast"
    grams: float = 100
    calories: float = 0
    protein: float = 0
    fat: float = 0
    carbs: float = 0
    log_date: Optional[str] = None


@app.get("/")
async def index():
    for path in ("static/index.html", "index.html"):
        if os.path.exists(path):
            return FileResponse(path)
    return HTMLResponse("<h1>index.html not found</h1>")


@app.get("/api/state")
async def api_state(user_id: int = 1001, date: Optional[str] = None):
    return await get_day_state(user_id, date)


@app.get("/api/search")
async def api_search(q: str = ""):
    return {"items": search_foods(q)}


@app.post("/api/ai/estimate")
async def api_ai_estimate(req: AiEstimateRequest):
    return await analyze_food_text_ai(req.text)


@app.post("/api/ai/photo")
async def api_ai_photo(user_id: int = Form(...), caption: str = Form(""), file: UploadFile = File(...)):
    st = await get_day_state(user_id)
    if not st["is_pro"]:
        return {"ok": False, "error": "pro_required"}
    content = await file.read()
    data = await analyze_food_photo_ai(content, caption)
    await add_food_entry(user_id, data)
    return {"ok": True, "item": data}


@app.post("/api/food")
async def api_add_food(req: FoodCreateRequest):
    ok, payload = await add_food_entry(req.user_id, req.model_dump())
    return {"ok": ok, "item": payload}


@app.delete("/api/food/{entry_id}")
async def api_delete_food(entry_id: int, user_id: int = 1001):
    deleted = await delete_food_entry(user_id, entry_id)
    return {"ok": deleted}


@app.post("/api/water")
async def api_add_water(req: WaterRequest):
    total = await add_water(req.user_id, req.ml, req.log_date)
    return {"ok": True, "water_ml": total}


@app.post("/api/goal")
async def api_set_goal(req: GoalRequest):
    goal = await set_daily_goal(req.user_id, req.daily_goal)
    return {"ok": True, "daily_goal": goal}


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
