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
from database import add_food_entry, get_day_state, init_db, set_pro


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    polling_task = asyncio.create_task(dp.start_polling(bot))
    try:
        yield
    finally:
        polling_task.cancel()
        await bot.session.close()


app = FastAPI(title="Calories Mini App", lifespan=lifespan)
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")


class FoodCreate(BaseModel):
    user_id: int
    title: str
    grams: float = 100
    calories: float
    protein: float = 0
    fat: float = 0
    carbs: float = 0


class InvoiceReq(BaseModel):
    user_id: int
    amount: int = 100
    days: int = 30


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def index():
    for path in ("static/index.html", "index.html"):
        if os.path.exists(path):
            return FileResponse(path)
    return HTMLResponse("<h1>Calories Mini App</h1>", status_code=200)


@app.get("/api/state")
async def api_state(user_id: int):
    return await get_day_state(user_id)


@app.post("/api/food")
async def api_food(req: FoodCreate):
    ok, msg = await add_food_entry(req.user_id, req.model_dump())
    if not ok:
        raise HTTPException(status_code=402, detail=msg)
    return {"status": "ok"}


@app.post("/api/payments/create-invoice")
async def api_create_invoice(req: InvoiceReq):
    link = await bot.create_invoice_link(
        title="Calories PRO",
        description=f"PRO-доступ на {req.days} днів",
        payload=f"pro_{req.days}_{req.user_id}",
        currency="XTR",
        prices=[{"label": "PRO", "amount": req.amount}],
    )
    return {"invoice_link": link}


@app.post("/api/dev/activate-pro")
async def api_dev_pro(user_id: int, days: int = 30):
    await set_pro(user_id, days=days)
    return {"status": "ok"}


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
