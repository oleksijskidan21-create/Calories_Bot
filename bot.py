import os
from datetime import date, datetime
from io import BytesIO
from aiogram import Bot, Dispatcher, F, types
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    LabeledPrice,
    PreCheckoutQuery,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from ai_assistant import analyze_food_photo, parse_text_meal
from database import (
    activate_premium,
    add_food_log,
    add_sleep_log,
    calculate_kbju,
    can_add_entry,
    get_or_create_user,
    update_user_profile,
)
from locales import t

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://example.com")
STARS_PRICE_MONTH = int(os.getenv("STARS_PRICE_MONTH", "350"))
STARS_PRICE_YEAR = int(os.getenv("STARS_PRICE_YEAR", "2500"))

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())


class OnboardingFSM(StatesGroup):
    gender = State()
    age = State()
    height = State()
    weight = State()
    activity = State()
    goal = State()
    diet = State()


def _detect_meal_type() -> str:
    hour = datetime.now().hour
    if 5 <= hour < 12:
        return "breakfast"
    if 12 <= hour < 17:
        return "lunch"
    if 17 <= hour < 22:
        return "dinner"
    return "snack"


def main_menu_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_open_app"), web_app=WebAppInfo(url=WEBAPP_URL))],
            [KeyboardButton(text=t(lang, "btn_sleep")), KeyboardButton(text=t(lang, "btn_premium"))],
            [KeyboardButton(text=t(lang, "btn_lang")), KeyboardButton(text=t(lang, "btn_recalc"))],
        ],
        resize_keyboard=True,
    )


@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    user = await get_or_create_user(
        message.from_user.id,
        message.from_user.username or "",
        message.from_user.language_code or "uk",
    )
    lang = user["lang"]
    if user["onboarded"]:
        await state.clear()
        await message.answer(
            t(
                lang,
                "profile_ready",
                calories=user["target_calories"],
                protein=user["target_protein"],
                fat=user["target_fat"],
                carbs=user["target_carbs"],
            ),
            reply_markup=main_menu_kb(lang),
        )
        return

    await start_onboarding(message, state, lang)


async def start_onboarding(message: types.Message, state: FSMContext, lang: str):
    await state.set_state(OnboardingFSM.gender)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=t(lang, "gender_m"), callback_data="onb_gender:m"),
                InlineKeyboardButton(text=t(lang, "gender_f"), callback_data="onb_gender:f"),
            ],
            [InlineKeyboardButton(text="🌐 UK / EN", callback_data="toggle_lang")],
        ]
    )
    await message.answer(t(lang, "welcome"), reply_markup=kb)


@dp.callback_query(F.data == "toggle_lang")
async def cb_toggle_lang(callback: types.CallbackQuery, state: FSMContext):
    user = await get_or_create_user(callback.from_user.id)
    new_lang = "en" if user["lang"] == "uk" else "uk"
    await update_user_profile(callback.from_user.id, lang=new_lang)
    await callback.answer(t(new_lang, "lang_saved"))
    await start_onboarding(callback.message, state, new_lang)


@dp.message(F.text.in_(["🌐 Мова (UK/EN)", "🌐 Language (UK/EN)"]))
async def msg_toggle_lang(message: types.Message):
    user = await get_or_create_user(message.from_user.id)
    new_lang = "en" if user["lang"] == "uk" else "uk"
    await update_user_profile(message.from_user.id, lang=new_lang)
    await message.answer(t(new_lang, "lang_saved"), reply_markup=main_menu_kb(new_lang))


@dp.message(F.text.in_(["🔄 Перерахувати норму", "🔄 Recalculate Targets"]))
async def msg_recalc(message: types.Message, state: FSMContext):
    user = await get_or_create_user(message.from_user.id)
    await start_onboarding(message, state, user["lang"])


@dp.callback_query(OnboardingFSM.gender, F.data.startswith("onb_gender:"))
async def onb_gender(callback: types.CallbackQuery, state: FSMContext):
    gender = callback.data.split(":")[1]
    await state.update_data(gender=gender)
    user = await get_or_create_user(callback.from_user.id)
    await state.set_state(OnboardingFSM.age)
    await callback.message.edit_text(t(user["lang"], "ask_age"))


@dp.message(OnboardingFSM.age)
async def onb_age(message: types.Message, state: FSMContext):
    user = await get_or_create_user(message.from_user.id)
    try:
        age = int(message.text.strip())
        if not (12 <= age <= 100):
            raise ValueError
    except ValueError:
        await message.answer(t(user["lang"], "invalid_number"))
        return
    await state.update_data(age=age)
    await state.set_state(OnboardingFSM.height)
    await message.answer(t(user["lang"], "ask_height"))


@dp.message(OnboardingFSM.height)
async def onb_height(message: types.Message, state: FSMContext):
    user = await get_or_create_user(message.from_user.id)
    try:
        height = float(message.text.replace(",", ".").strip())
        if not (120 <= height <= 240):
            raise ValueError
    except ValueError:
        await message.answer(t(user["lang"], "invalid_number"))
        return
    await state.update_data(height=height)
    await state.set_state(OnboardingFSM.weight)
    await message.answer(t(user["lang"], "ask_weight"))


@dp.message(OnboardingFSM.weight)
async def onb_weight(message: types.Message, state: FSMContext):
    user = await get_or_create_user(message.from_user.id)
    try:
        weight = float(message.text.replace(",", ".").strip())
        if not (35 <= weight <= 300):
            raise ValueError
    except ValueError:
        await message.answer(t(user["lang"], "invalid_number"))
        return
    await state.update_data(weight=weight)
    await state.set_state(OnboardingFSM.activity)
    lang = user["lang"]
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "act_low"), callback_data="onb_act:low")],
            [InlineKeyboardButton(text=t(lang, "act_light"), callback_data="onb_act:light")],
            [InlineKeyboardButton(text=t(lang, "act_med"), callback_data="onb_act:med")],
            [InlineKeyboardButton(text=t(lang, "act_high"), callback_data="onb_act:high")],
        ]
    )
    await message.answer(t(lang, "ask_activity"), reply_markup=kb)


@dp.callback_query(OnboardingFSM.activity, F.data.startswith("onb_act:"))
async def onb_activity(callback: types.CallbackQuery, state: FSMContext):
    activity = callback.data.split(":")[1]
    await state.update_data(activity=activity)
    user = await get_or_create_user(callback.from_user.id)
    lang = user["lang"]
    await state.set_state(OnboardingFSM.goal)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "goal_lose"), callback_data="onb_goal:lose")],
            [InlineKeyboardButton(text=t(lang, "goal_keep"), callback_data="onb_goal:keep")],
            [InlineKeyboardButton(text=t(lang, "goal_gain"), callback_data="onb_goal:gain")],
        ]
    )
    await callback.message.edit_text(t(lang, "ask_goal"), reply_markup=kb)


@dp.callback_query(OnboardingFSM.goal, F.data.startswith("onb_goal:"))
async def onb_goal(callback: types.CallbackQuery, state: FSMContext):
    goal = callback.data.split(":")[1]
    await state.update_data(goal=goal)
    user = await get_or_create_user(callback.from_user.id)
    lang = user["lang"]
    await state.set_state(OnboardingFSM.diet)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "diet_std"), callback_data="onb_diet:std")],
            [InlineKeyboardButton(text=t(lang, "diet_hp"), callback_data="onb_diet:hp")],
            [InlineKeyboardButton(text=t(lang, "diet_keto"), callback_data="onb_diet:keto")],
        ]
    )
    await callback.message.edit_text(t(lang, "ask_diet"), reply_markup=kb)


@dp.callback_query(OnboardingFSM.diet, F.data.startswith("onb_diet:"))
async def onb_diet(callback: types.CallbackQuery, state: FSMContext):
    diet = callback.data.split(":")[1]
    data = await state.get_data()
    user = await get_or_create_user(callback.from_user.id)
    lang = user["lang"]

    kbju = calculate_kbju(
        gender=data["gender"],
        age=data["age"],
        height=data["height"],
        weight=data["weight"],
        activity=data["activity"],
        goal=data["goal"],
        diet=diet,
    )
    await update_user_profile(
        callback.from_user.id,
        gender=data["gender"],
        age=data["age"],
        height=data["height"],
        weight=data["weight"],
        activity=data["activity"],
        goal=data["goal"],
        diet=diet,
        onboarded=1,
        **kbju,
    )
    await state.clear()
    await callback.message.delete()
    await callback.message.answer(
        t(
            lang,
            "profile_ready",
            calories=kbju["target_calories"],
            protein=kbju["target_protein"],
            fat=kbju["target_fat"],
            carbs=kbju["target_carbs"],
        ),
        reply_markup=main_menu_kb(lang),
    )


# --- СОН ---
@dp.message(F.text.in_(["😴 Записати сон", "😴 Log Sleep"]))
async def msg_sleep(message: types.Message):
    user = await get_or_create_user(message.from_user.id)
    lang = user["lang"]
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="5.5 год / h", callback_data="sleep:5.5"),
                InlineKeyboardButton(text="6.5 год / h", callback_data="sleep:6.5"),
                InlineKeyboardButton(text="7.5 год / h", callback_data="sleep:7.5"),
                InlineKeyboardButton(text="8.5 год / h", callback_data="sleep:8.5"),
            ]
        ]
    )
    await message.answer(t(lang, "sleep_ask"), reply_markup=kb)


@dp.callback_query(F.data.startswith("sleep:"))
async def cb_sleep(callback: types.CallbackQuery):
    hours = float(callback.data.split(":")[1])
    user = await get_or_create_user(callback.from_user.id)
    await add_sleep_log(callback.from_user.id, date.today().isoformat(), hours)
    await callback.message.edit_text(t(user["lang"], "sleep_saved", hours=hours))


# --- ПРЕМІУМ ЗА TELEGRAM STARS ---
@dp.message(F.text.in_(["👑 Преміум", "👑 Premium"]))
async def msg_premium(message: types.Message):
    user = await get_or_create_user(message.from_user.id)
    lang = user["lang"]
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "buy_month", price=STARS_PRICE_MONTH), callback_data="buy_prem:month")],
            [InlineKeyboardButton(text=t(lang, "buy_year", price=STARS_PRICE_YEAR), callback_data="buy_prem:year")],
        ]
    )
    await message.answer(t(lang, "premium_offer"), reply_markup=kb)


@dp.callback_query(F.data.startswith("buy_prem:"))
async def cb_buy_prem(callback: types.CallbackQuery):
    plan = callback.data.split(":")[1]
    is_year = plan == "year"
    amount = STARS_PRICE_YEAR if is_year else STARS_PRICE_MONTH
    title = "Premium (1 Year)" if is_year else "Premium (1 Month)"
    await callback.message.answer_invoice(
        title=title,
        description="Unlimited entries, micronutrients (Ca, Mg, Salt, Sugar), AI photo recognition",
        payload=f"premium_{plan}",
        currency="XTR",
        prices=[LabeledPrice(label=title, amount=amount)],
    )
    await callback.answer()


@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@dp.message(F.successful_payment)
async def on_successful_payment(message: types.Message):
    payload = message.successful_payment.invoice_payload
    days = 365 if "year" in payload else 30
    await activate_premium(message.from_user.id, days)
    user = await get_or_create_user(message.from_user.id)
    await message.answer(t(user["lang"], "premium_success"), reply_markup=main_menu_kb(user["lang"]))


# --- ФОТО СТРАВИ (ПРЕМІУМ: GEMINI / GROQ VISION) ---
@dp.message(F.photo)
async def handle_food_photo(message: types.Message):
    user = await get_or_create_user(message.from_user.id)
    lang = user["lang"]
    if not user["is_premium"]:
        await message.answer(t(lang, "photo_prem_only"))
        return

    allowed, _ = await can_add_entry(message.from_user.id)
    if not allowed:
        await message.answer(t(lang, "limit_reached"))
        return

    wait_msg = await message.answer(t(lang, "photo_processing"))
    photo = message.photo[-1]
    buf = BytesIO()
    await bot.download(photo, destination=buf)
    result = await analyze_food_photo(buf.getvalue(), mime_type="image/jpeg")

    _, entry = await add_food_log(
        user_id=message.from_user.id,
        log_date=date.today().isoformat(),
        meal_type=_detect_meal_type(),
        name_uk=result["name_uk"],
        name_en=result["name_en"],
        grams=result["grams"],
        per100=result["per100"],
    )
    await wait_msg.delete()
    name = entry["name_uk"] if lang == "uk" else entry["name_en"]
    await message.answer(
        t(
            lang,
            "photo_recognized",
            name=name,
            grams=entry["grams"],
            kcal=entry["calories"],
            p=entry["protein"],
            f=entry["fat"],
            c=entry["carbs"],
        )
    )


# --- ВІЛЬНИЙ ТЕКСТОВИЙ ВВІД ПРИЙОМУ ЇЖІ (GROQ / GEMINI) ---
@dp.message(F.text)
async def handle_free_text_meal(message: types.Message):
    user = await get_or_create_user(message.from_user.id)
    lang = user["lang"]
    if not user["onboarded"]:
        return

    allowed, _ = await can_add_entry(message.from_user.id)
    if not allowed:
        await message.answer(t(lang, "limit_reached"))
        return

    parsed = await parse_text_meal(message.text.strip())
    if not parsed:
        await message.answer(t(lang, "text_unknown"), reply_markup=main_menu_kb(lang))
        return

    grams = max(10.0, float(parsed.get("grams") or 150.0))
    per100 = {
        "calories": float(parsed.get("calories_per_100g") or 120.0),
        "protein": float(parsed.get("protein_per_100g") or 8.0),
        "fat": float(parsed.get("fat_per_100g") or 4.0),
        "carbs": float(parsed.get("carbs_per_100g") or 12.0),
        "sugar": float(parsed.get("sugar_per_100g") or 1.0),
        "salt": float(parsed.get("salt_per_100g") or 0.3),
        "calcium": float(parsed.get("calcium_per_100g") or 20.0),
        "magnesium": float(parsed.get("magnesium_per_100g") or 15.0),
    }
    _, entry = await add_food_log(
        user_id=message.from_user.id,
        log_date=date.today().isoformat(),
        meal_type=_detect_meal_type(),
        name_uk=str(parsed.get("name_uk") or message.text[:60]),
        name_en=str(parsed.get("name_en") or message.text[:60]),
        grams=grams,
        per100=per100,
    )
    name = entry["name_uk"] if lang == "uk" else entry["name_en"]
    await message.answer(
        t(
            lang,
            "text_meal_added",
            name=name,
            grams=entry["grams"],
            kcal=entry["calories"],
            p=entry["protein"],
            f=entry["fat"],
            c=entry["carbs"],
        )
    )
