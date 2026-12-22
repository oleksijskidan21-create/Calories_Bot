import asyncio
import base64
import json
import os
import re
from datetime import date, datetime
from typing import Optional
import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand,
    BotCommandScopeDefault,
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    KeyboardButton,
    PreCheckoutQuery,
)
from database import (
    init_db,
    ensure_user,
    get_day_summary,
    get_user_metrics,
    get_user_profile,
    add_food_entry,
    add_water,
    bulk_delete_entries,
    set_user_pro,
    save_user_metrics,
    save_user_profile,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

GEMINI_MODELS = list(dict.fromkeys([
    m for m in [
        os.getenv("GEMINI_MODEL", "").strip(),
        "gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-1.5-flash",
    ] if m
]))
GROQ_TEXT_MODEL = os.getenv("GROQ_TEXT_MODEL", "openai/gpt-oss-20b").strip()
GROQ_WHISPER_MODEL = os.getenv("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo").strip()
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct").strip()

# In-memory language cache synced with DB if available
_USER_LANG_CACHE: dict[int, str] = {}

I18N = {
    "uk": {
        "btn_summary": "📊 Підсумок дня",
        "btn_settings": "⚙️ Налаштування",
        "btn_premium": "👑 ПРЕМІУМ",
        "btn_profile": "👤 Профіль",
        "btn_lang": "🌐 Мова",
        "btn_update_profile": "🔄 Оновити профіль",
        "btn_update_weight": "⚖️ Оновити вагу",
        "btn_back": "⬅️ Назад",
        "btn_help": "❓ Довідка",
        "settings_title": "⚙️ <b>Налаштування</b>\n\nОбери розділ:",
        "choose_lang": "🌐 Обери мову / Choose language / Wybierz język:",
        "lang_saved": "✅ Мову змінено на українську!",
        "profile_title": (
            "👤 <b>Профіль</b>\n\n"
            "📏 Зріст: {height} см • ⚖️ Вага: {weight} кг\n"
            "🔥 Денна норма: {kcal} ккал\n"
            "🥩 Б: {p} г • 🥑 Ж: {f} г • 🍞 В: {c} г"
        ),
        "ask_new_weight": "⚖️ Введи нову вагу в кг (наприклад, 110.5):",
        "weight_updated": "✅ Вагу оновлено: {weight} кг!",
        "invalid_number": "⚠️ Введи коректне число.",
        "summary_title": "📊 Підсумок за сьогодні ({date}):",
        "kcal": "Ккал",
        "kcal_u": "ккал",
        "g_u": "г",
        "p_s": "Б",
        "f_s": "Ж",
        "c_s": "В",
        "protein": "Білки",
        "fat": "Жири",
        "carbs": "Вугл",
        "water": "Вода",
        "meal_saved": "✅ Прийом їжі записано!",
        "meal_total": "🍽 Підсумок прийому:",
        "day_overview": "📊 Огляд за день:",
        "recognizing_voice": "🎤 Розпізнаю голосове повідомлення...",
        "recognizing_photo": "📷 Аналізую фото страви через AI...",
        "recognizing_text": "⏳ Рахую кожен продукт окремо через AI...",
        "err_voice": "⚠️ Не вдалося розпізнати голос.",
        "err_photo": "⚠️ Не вдалося розпізнати фото.",
        "err_text": "⚠️ Не вдалося розпізнати продукти.",
        "retry": "Спробуй ще раз.",
        "pro_info": (
            "👑 <b>CaloLaba ПРЕМІУМ</b>\n\n"
            "• Відстеження Цукру та Солі\n"
            "• Голосовий та фото-сканер без лімітів\n"
            "• Розширений аналіз раціону\n\n"
            "Оформити підписку можна всередині Mini App (кнопка <b>Menu</b> → 👑 ПРЕМІУМ)."
        ),
        "help_text": (
            "ℹ️ <b>Як користуватися CaloLaba:</b>\n\n"
            "• Напиши, що з'їв — можна списком через кому.\n"
            "• Надішли голосове повідомлення 🎤.\n"
            "• Надішли фото страви 📷.\n\n"
            "Швидкі команди:\n"
            "/settings — налаштування та профіль\n"
            "/summary — підсумок за день\n"
            "/water — додати +250 мл води\n"
            "/cancel_lm — скасувати останній запис\n"
            "/pro — інформація про ПРЕМІУМ"
        ),
        "water_added": "💧 Додано +250 мл води!\nСьогодні випито: {ml} мл.",
        "cancel_empty": "За сьогодні немає записів для скасування.",
        "cancel_done": "↩️ Скасовано останній запис: {name} ({portion}, {kcal} ккал).",
        "welcome_back": (
            "👋 З поверненням до CaloLaba!\n\n"
            "⚖️ Поточна вага: {weight} кг\n"
            "🔥 Сьогодні: {kcal} / {goal} ккал\n"
            "💧 Вода: {water} мл\n\n"
            "Надішли фото, текст або голосове повідомлення!"
        ),
        "onb_gender": "⚙️ Налаштування профілю\n\nОбери свою стать:",
        "gender_m": "👨 Чоловік",
        "gender_f": "👩 Жінка",
        "ask_year": "Введи свій рік народження (наприклад, 1991):",
        "ask_height": "Рік народження: {year} ({age} років)\n\nТепер введи свій зріст у см (наприклад, 180):",
        "ask_weight": "📏 Зріст: {h} см\n\nВведи свою поточну вагу в кг (наприклад, 111.5):",
        "ask_activity": "⚖️ Вага: {w} кг\n\nОбери свій рівень активності:",
        "act_1": "🪑 Малоактивний",
        "act_2": "🚶 Легка (1-3 рази/тиж)",
        "act_3": "🏃 Середня (3-5 разів/тиж)",
        "act_4": "🏋️ Висока (щодня)",
        "onb_done": (
            "✅ Профіль налаштовано!\n\n"
            "Денна норма:\n"
            "⚡ Калорії: {kcal} ккал\n"
            "🥩 Білки: {p} г\n"
            "🥑 Жири: {f} г\n"
            "🍞 Вуглеводи: {c} г\n\n"
            "Надішли мені, що ти з'їв — фото, текст або голосове повідомлення 🎤!"
        ),
    },
    "en": {
        "btn_summary": "📊 Daily summary",
        "btn_settings": "⚙️ Settings",
        "btn_premium": "👑 PREMIUM",
        "btn_profile": "👤 Profile",
        "btn_lang": "🌐 Language",
        "btn_update_profile": "🔄 Update profile",
        "btn_update_weight": "⚖️ Update weight",
        "btn_back": "⬅️ Back",
        "btn_help": "❓ Help",
        "settings_title": "⚙️ <b>Settings</b>\n\nChoose an option:",
        "choose_lang": "🌐 Choose language / Обери мову / Wybierz język:",
        "lang_saved": "✅ Language switched to English!",
        "profile_title": (
            "👤 <b>Profile</b>\n\n"
            "📏 Height: {height} cm • ⚖️ Weight: {weight} kg\n"
            "🔥 Daily target: {kcal} kcal\n"
            "🥩 P: {p} g • 🥑 F: {f} g • 🍞 C: {c} g"
        ),
        "ask_new_weight": "⚖️ Enter your new weight in kg (e.g. 82.5):",
        "weight_updated": "✅ Weight updated: {weight} kg!",
        "invalid_number": "⚠️ Please enter a valid number.",
        "summary_title": "📊 Today's summary ({date}):",
        "kcal": "Kcal",
        "kcal_u": "kcal",
        "g_u": "g",
        "p_s": "P",
        "f_s": "F",
        "c_s": "C",
        "protein": "Protein",
        "fat": "Fat",
        "carbs": "Carbs",
        "water": "Water",
        "meal_saved": "✅ Meal logged!",
        "meal_total": "🍽 Meal total:",
        "day_overview": "📊 Day overview:",
        "recognizing_voice": "🎤 Recognizing voice message...",
        "recognizing_photo": "📷 Analyzing meal photo with AI...",
        "recognizing_text": "⏳ Calculating each item with AI...",
        "err_voice": "⚠️ Could not recognize voice.",
        "err_photo": "⚠️ Could not recognize photo.",
        "err_text": "⚠️ Could not recognize food items.",
        "retry": "Please try again.",
        "pro_info": (
            "👑 <b>CaloLaba PREMIUM</b>\n\n"
            "• Sugar & Salt tracking\n"
            "• Unlimited Voice & Photo AI scanner\n"
            "• Advanced nutrition analytics\n\n"
            "Subscribe inside the Mini App (tap <b>Menu</b> → 👑 PREMIUM)."
        ),
        "help_text": (
            "ℹ️ <b>How to use CaloLaba:</b>\n\n"
            "• Type what you ate (comma-separated list works).\n"
            "• Send a voice message 🎤.\n"
            "• Send a meal photo 📷.\n\n"
            "Commands:\n"
            "/settings — settings & profile\n"
            "/summary — daily summary\n"
            "/water — add +250 ml water\n"
            "/cancel_lm — undo last entry\n"
            "/pro — PREMIUM info"
        ),
        "water_added": "💧 Added +250 ml of water!\nTotal today: {ml} ml.",
        "cancel_empty": "No entries today to undo.",
        "cancel_done": "↩️ Removed last entry: {name} ({portion}, {kcal} kcal).",
        "welcome_back": (
            "👋 Welcome back to CaloLaba!\n\n"
            "⚖️ Current weight: {weight} kg\n"
            "🔥 Today: {kcal} / {goal} kcal\n"
            "💧 Water: {water} ml\n\n"
            "Send a photo, text, or voice message to log your meal!"
        ),
        "onb_gender": "⚙️ Profile setup\n\nSelect your gender:",
        "gender_m": "👨 Male",
        "gender_f": "👩 Female",
        "ask_year": "Enter your birth year (e.g. 1991):",
        "ask_height": "Birth year: {year} ({age} y.o.)\n\nEnter your height in cm (e.g. 180):",
        "ask_weight": "📏 Height: {h} cm\n\nEnter your current weight in kg (e.g. 82.5):",
        "ask_activity": "⚖️ Weight: {w} kg\n\nSelect your activity level:",
        "act_1": "🪑 Sedentary",
        "act_2": "🚶 Light (1-3 times/wk)",
        "act_3": "🏃 Moderate (3-5 times/wk)",
        "act_4": "🏋️ High (daily)",
        "onb_done": (
            "✅ Profile ready!\n\n"
            "Daily target:\n"
            "⚡ Calories: {kcal} kcal\n"
            "🥩 Protein: {p} g\n"
            "🥑 Fat: {f} g\n"
            "🍞 Carbs: {c} g\n\n"
            "Send what you ate — photo, text, or voice message 🎤!"
        ),
    },
    "pl": {
        "btn_summary": "📊 Podsumowanie dnia",
        "btn_settings": "⚙️ Ustawienia",
        "btn_premium": "👑 PREMIUM",
        "btn_profile": "👤 Profil",
        "btn_lang": "🌐 Język",
        "btn_update_profile": "🔄 Zaktualizuj profil",
        "btn_update_weight": "⚖️ Zaktualizuj wagę",
        "btn_back": "⬅️ Wstecz",
        "btn_help": "❓ Pomoc",
        "settings_title": "⚙️ <b>Ustawienia</b>\n\nWybierz opcję:",
        "choose_lang": "🌐 Wybierz język / Choose language / Обери мову:",
        "lang_saved": "✅ Język zmieniony na polski!",
        "profile_title": (
            "👤 <b>Profil</b>\n\n"
            "📏 Wzrost: {height} cm • ⚖️ Waga: {weight} kg\n"
            "🔥 Cel dzienny: {kcal} kcal\n"
            "🥩 B: {p} g • 🥑 T: {f} g • 🍞 W: {c} g"
        ),
        "ask_new_weight": "⚖️ Wpisz nową wagę w kg (np. 82.5):",
        "weight_updated": "✅ Waga zaktualizowana: {weight} kg!",
        "invalid_number": "⚠️ Wpisz poprawną liczbę.",
        "summary_title": "📊 Podsumowanie na dziś ({date}):",
        "kcal": "Kcal",
        "kcal_u": "kcal",
        "g_u": "g",
        "p_s": "B",
        "f_s": "T",
        "c_s": "W",
        "protein": "Białko",
        "fat": "Tłuszcze",
        "carbs": "Węgl.",
        "water": "Woda",
        "meal_saved": "✅ Posiłek zapisany!",
        "meal_total": "🍽 Podsumowanie posiłku:",
        "day_overview": "📊 Podgląd dnia:",
        "recognizing_voice": "🎤 Rozpoznaję wiadomość głosową...",
        "recognizing_photo": "📷 Analizuję zdjęcie posiłku przez AI...",
        "recognizing_text": "⏳ Liczę każdy produkt osobno przez AI...",
        "err_voice": "⚠️ Nie udało się rozpoznać głosu.",
        "err_photo": "⚠️ Nie udało się rozpoznać zdjęcia.",
        "err_text": "⚠️ Nie udało się rozpoznać produktów.",
        "retry": "Spróbuj ponownie.",
        "pro_info": (
            "👑 <b>CaloLaba PREMIUM</b>\n\n"
            "• Śledzenie Cukru i Soli\n"
            "• Nielimitowany skaner głosowy i foto AI\n"
            "• Rozszerzona analiza diety\n\n"
            "Subskrypcję aktywujesz w Mini App (przycisk <b>Menu</b> → 👑 PREMIUM)."
        ),
        "help_text": (
            "ℹ️ <b>Jak korzystać z CaloLaba:</b>\n\n"
            "• Napisz, co zjadłeś (można po przecinku).\n"
            "• Wyślij wiadomość głosową 🎤.\n"
            "• Wyślij zdjęcie posiłku 📷.\n\n"
            "Komendy:\n"
            "/settings — ustawienia i profil\n"
            "/summary — podsumowanie dnia\n"
            "/water — dodaj +250 ml wody\n"
            "/cancel_lm — cofnij ostatni wpis\n"
            "/pro — informacje o PREMIUM"
        ),
        "water_added": "💧 Dodano +250 ml wody!\nŁącznie dziś: {ml} ml.",
        "cancel_empty": "Brak wpisów z dzisiaj do cofnięcia.",
        "cancel_done": "↩️ Usunięto ostatni wpis: {name} ({portion}, {kcal} kcal).",
        "welcome_back": (
            "👋 Witaj ponownie w CaloLaba!\n\n"
            "⚖️ Obecna waga: {weight} kg\n"
            "🔥 Dziś: {kcal} / {goal} kcal\n"
            "💧 Woda: {water} ml\n\n"
            "Wyślij zdjęcie, tekst lub wiadomość głosową!"
        ),
        "onb_gender": "⚙️ Konfiguracja profilu\n\nWybierz płeć:",
        "gender_m": "👨 Mężczyzna",
        "gender_f": "👩 Kobieta",
        "ask_year": "Wpisz rok urodzenia (np. 1991):",
        "ask_height": "Rok urodzenia: {year} ({age} lat)\n\nWpisz wzrost w cm (np. 180):",
        "ask_weight": "📏 Wzrost: {h} cm\n\nWpisz aktualną wagę w kg (np. 82.5):",
        "ask_activity": "⚖️ Waga: {w} kg\n\nWybierz poziom aktywności:",
        "act_1": "🪑 Siedzący",
        "act_2": "🚶 Lekka (1-3 razy/tydz)",
        "act_3": "🏃 Średnia (3-5 razy/tydz)",
        "act_4": "🏋️ Wysoka (codziennie)",
        "onb_done": (
            "✅ Profil gotowy!\n\n"
            "Cel dzienny:\n"
            "⚡ Kalorie: {kcal} kcal\n"
            "🥩 Białko: {p} g\n"
            "🥑 Tłuszcze: {f} g\n"
            "🍞 Węglowodany: {c} g\n\n"
            "Wyślij, co zjadłeś — zdjęcie, tekst lub głosówkę 🎤!"
        ),
    },
}


def get_lang(user_id: int) -> str:
    return _USER_LANG_CACHE.get(user_id, "uk")


def tr(user_id: int, key: str, **kwargs) -> str:
    lang = get_lang(user_id)
    text = I18N.get(lang, I18N["uk"]).get(key, I18N["uk"].get(key, key))
    return text.format(**kwargs) if kwargs else text


def main_reply_kb(user_id: int) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=tr(user_id, "btn_summary")), KeyboardButton(text=tr(user_id, "btn_settings"))],
            [KeyboardButton(text=tr(user_id, "btn_premium"))],
        ],
        resize_keyboard=True,
    )


def settings_inline_kb(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(user_id, "btn_profile"), callback_data="set:profile")],
        [InlineKeyboardButton(text=tr(user_id, "btn_lang"), callback_data="set:lang")],
        [InlineKeyboardButton(text=tr(user_id, "btn_update_weight"), callback_data="set:weight")],
        [InlineKeyboardButton(text=tr(user_id, "btn_help"), callback_data="set:help")],
    ])


def lang_inline_kb(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇺🇦 Українська", callback_data="lang:uk")],
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="lang:en")],
        [InlineKeyboardButton(text="🇵🇱 Polski", callback_data="lang:pl")],
        [InlineKeyboardButton(text=tr(user_id, "btn_back"), callback_data="set:menu")],
    ])


bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


class Onboarding(StatesGroup):
    gender = State()
    birth_year = State()
    height = State()
    weight = State()
    activity = State()
    quick_weight = State()


def make_color_bar(val: float, goal: float, length: int = 10) -> str:
    if goal <= 0:
        return "⬜" * length
    ratio = val / goal
    filled = int(round(min(1.0, max(0.0, ratio)) * length))
    char = "🟥" if ratio > 1.05 else ("🟩" if ratio >= 0.75 else "🟨")
    return (char * filled) + ("⬜" * (length - filled))


def calc_daily_norms(gender: str, age: int, height: float, weight: float, factor: float) -> dict:
    s = 5 if gender == "m" else -161
    bmr = 10 * weight + 6.25 * height - 5 * age + s
    tdee = bmr * factor
    kcal = round(max(1400, tdee - 500))
    protein = round(weight * 1.5)
    fat = round(weight * 0.65)
    carbs = round(max(50, (kcal - protein * 4 - fat * 9) / 4))
    return {"kcal": kcal, "protein": protein, "fat": fat, "carbs": carbs}


def _extract_json(raw: str) -> Optional[dict]:
    if not raw:
        return None
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


async def transcribe_audio_groq(audio_bytes: bytes, lang: str = "uk", filename: str = "voice.ogg", mime_type: str = "audio/ogg") -> Optional[str]:
    if not GROQ_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
                files={"file": (filename, audio_bytes, mime_type)},
                data={"model": GROQ_WHISPER_MODEL, "language": lang},
            )
            if resp.status_code == 200:
                return (resp.json().get("text") or "").strip() or None
            print(f"[groq-whisper] {resp.status_code}: {resp.text[:200]}")
    except Exception as e:
        print(f"[groq-whisper] {e}")
    return None


async def parse_food_items_groq(text: str, lang: str = "uk") -> Optional[dict]:
    if not GROQ_API_KEY or not text.strip():
        return None
    lang_name = {"uk": "Ukrainian", "en": "English", "pl": "Polish"}.get(lang, "Ukrainian")
    prompt = (
        f"You are a nutritionist. Split the user's food log into SEPARATE food items. Respond in {lang_name}. "
        "If weight is specified, use it. Otherwise estimate a standard portion. "
        "Return ONLY valid JSON without markdown: "
        '{"transcript": "...", "items": [{"title": "Name", "grams": number, "calories": number, '
        '"protein": number, "carbs": number, "fat": number, "fiber": number, "sugar": number, "salt": number}]}. '
        f"User message: {text}"
    )
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
                json={"model": GROQ_TEXT_MODEL, "temperature": 0.2, "messages": [{"role": "user", "content": prompt}]},
            )
            if resp.status_code == 200:
                data = _extract_json(resp.json()["choices"][0]["message"]["content"])
                if isinstance(data, dict) and isinstance(data.get("items"), list) and data["items"]:
                    return data
            print(f"[groq-text] {resp.status_code}: {resp.text[:200]}")
    except Exception as e:
        print(f"[groq-text] {e}")
    return None


async def analyze_photo_groq(image_bytes: bytes, lang: str = "uk", mime_type: str = "image/jpeg", caption: str = "") -> Optional[dict]:
    if not GROQ_API_KEY:
        return None
    lang_name = {"uk": "Ukrainian", "en": "English", "pl": "Polish"}.get(lang, "Ukrainian")
    b64 = base64.b64encode(image_bytes).decode("utf-8")
    prompt = (
        f"Analyze this food photo and split it into SEPARATE items. Respond in {lang_name}. "
        f"Comment: {caption}. "
        "Return ONLY valid JSON without markdown: "
        '{"items": [{"title": "Name", "grams": number, "calories": number, '
        '"protein": number, "carbs": number, "fat": number, "fiber": number, "sugar": number, "salt": number}]}.'
    )
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
                json={
                    "model": GROQ_VISION_MODEL,
                    "temperature": 0.2,
                    "messages": [{
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                        ],
                    }],
                },
            )
            if resp.status_code == 200:
                data = _extract_json(resp.json()["choices"][0]["message"]["content"])
                if isinstance(data, dict) and isinstance(data.get("items"), list) and data["items"]:
                    return data
            print(f"[groq-vision] {resp.status_code}: {resp.text[:200]}")
    except Exception as e:
        print(f"[groq-vision] {e}")
    return None


async def parse_food_items_ai(
    user_id: int,
    text: str = "",
    audio_bytes: Optional[bytes] = None,
    image_bytes: Optional[bytes] = None,
    mime_type: str = "audio/ogg",
    caption: str = "",
) -> tuple[Optional[dict], str]:
    lang = get_lang(user_id)
    errors = []

    if GROQ_API_KEY:
        if audio_bytes:
            transcript = await transcribe_audio_groq(audio_bytes, lang=lang, mime_type=mime_type)
            if transcript:
                data = await parse_food_items_groq(transcript, lang=lang)
                if data:
                    data["transcript"] = transcript
                    return data, ""
            errors.append("Groq Whisper")
        elif image_bytes:
            data = await analyze_photo_groq(image_bytes, lang=lang, mime_type=mime_type, caption=caption)
            if data:
                return data, ""
            errors.append("Groq Vision")
        elif text:
            data = await parse_food_items_groq(text, lang=lang)
            if data:
                return data, ""
            errors.append("Groq Text")

    if GEMINI_API_KEY:
        lang_name = {"uk": "Ukrainian", "en": "English", "pl": "Polish"}.get(lang, "Ukrainian")
        prompt = (
            f"Nutritionist task. Split food into SEPARATE items. Respond in {lang_name}. "
            'Return ONLY valid JSON: {"transcript": "...", "items": [{"title": "...", "grams": 0, '
            '"calories": 0, "protein": 0, "carbs": 0, "fat": 0, "fiber": 0, "sugar": 0, "salt": 0}]}.'
        )
        parts = [{"text": prompt}]
        if text:
            parts.append({"text": f"Food: {text}"})
        if caption:
            parts.append({"text": f"Caption: {caption}"})
        if audio_bytes:
            parts.append({"inline_data": {"mime_type": mime_type, "data": base64.b64encode(audio_bytes).decode("utf-8")}})
        if image_bytes:
            parts.append({"inline_data": {"mime_type": mime_type, "data": base64.b64encode(image_bytes).decode("utf-8")}})
        payload = {"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json"}}
        async with httpx.AsyncClient(timeout=25.0) as client:
            for model in GEMINI_MODELS:
                try:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
                    resp = await client.post(url, json=payload)
                    if resp.status_code != 200:
                        errors.append(f"Gemini {model}: {resp.status_code}")
                        continue
                    data = _extract_json(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
                    if isinstance(data, dict) and isinstance(data.get("items"), list) and data["items"]:
                        return data, ""
                except Exception as e:
                    errors.append(f"Gemini {model}: {type(e).__name__}")

    return None, "; ".join(errors[:3]) or "No AI keys configured"


async def format_multi_meal_response(user_id: int, entries: list[dict], transcript: str = "") -> str:
    today_str = date.today().isoformat()
    summary = await get_day_summary(user_id, today_str)
    totals = summary["totals"]
    user = summary["user"]
    k_goal = float(user.get("daily_kcal_goal") or 2150)
    p_goal = float(user.get("protein_goal") or 140)
    f_goal = float(user.get("fat_goal") or 70)
    c_goal = float(user.get("carbs_goal") or 220)
    k_pct = round((totals["kcal"] / k_goal) * 100) if k_goal else 0
    p_pct = round((totals["protein"] / p_goal) * 100) if p_goal else 0
    f_pct = round((totals["fat"] / f_goal) * 100) if f_goal else 0
    c_pct = round((totals["carbs"] / c_goal) * 100) if c_goal else 0

    lines = []
    if transcript:
        lines.append(f"«{transcript}»\n")
    lines.append(f"{tr(user_id, 'meal_saved')}\n")
    mk = mp = mf = mc = 0.0
    for e in entries:
        lines.append(
            f"• {e['name']} ({e['portion_label']}) — {round(e['kcal'])} {tr(user_id,'kcal_u')} | "
            f"{tr(user_id,'p_s')}: {e['protein']:.1f} {tr(user_id,'g_u')} • "
            f"{tr(user_id,'f_s')}: {e['fat']:.1f} {tr(user_id,'g_u')} • "
            f"{tr(user_id,'c_s')}: {e['carbs']:.1f} {tr(user_id,'g_u')}"
        )
        mk += e["kcal"]; mp += e["protein"]; mf += e["fat"]; mc += e["carbs"]

    lines.append(
        f"\n{tr(user_id, 'meal_total')}\n"
        f"🔥 {round(mk)} {tr(user_id,'kcal_u')} | {tr(user_id,'protein')}: {mp:.1f} {tr(user_id,'g_u')} • {tr(user_id,'fat')}: {mf:.1f} {tr(user_id,'g_u')} • {tr(user_id,'carbs')}: {mc:.1f} {tr(user_id,'g_u')}\n\n"
        f"{tr(user_id, 'day_overview')}\n"
        f"🔥 {tr(user_id,'kcal')}: [{make_color_bar(totals['kcal'], k_goal)}] {round(totals['kcal'])}/{round(k_goal)} ({k_pct}%)\n"
        f"🥩 {tr(user_id,'protein')}: [{make_color_bar(totals['protein'], p_goal)}] {round(totals['protein'])}/{round(p_goal)} ({p_pct}%)\n"
        f"🥑 {tr(user_id,'fat')}: [{make_color_bar(totals['fat'], f_goal)}] {round(totals['fat'])}/{round(f_goal)} ({f_pct}%)\n"
        f"🍞 {tr(user_id,'carbs')}: [{make_color_bar(totals['carbs'], c_goal)}] {round(totals['carbs'])}/{round(c_goal)} ({c_pct}%)"
    )
    return "\n".join(lines)


async def send_summary_msg(message: Message):
    uid = message.from_user.id
    today_str = date.today().isoformat()
    summary = await get_day_summary(uid, today_str)
    totals = summary["totals"]
    user = summary["user"]
    k_goal = float(user.get("daily_kcal_goal") or 2150)
    p_goal = float(user.get("protein_goal") or 140)
    f_goal = float(user.get("fat_goal") or 70)
    c_goal = float(user.get("carbs_goal") or 220)
    w_ml = totals.get("water_ml", 0)
    w_goal = user.get("water_goal_ml", 2000)
    k_pct = round((totals["kcal"] / k_goal) * 100) if k_goal else 0
    p_pct = round((totals["protein"] / p_goal) * 100) if p_goal else 0
    f_pct = round((totals["fat"] / f_goal) * 100) if f_goal else 0
    c_pct = round((totals["carbs"] / c_goal) * 100) if c_goal else 0
    await message.answer(
        f"{tr(uid, 'summary_title', date=today_str)}\n\n"
        f"🔥 {tr(uid,'kcal')}: [{make_color_bar(totals['kcal'], k_goal)}] {round(totals['kcal'])}/{round(k_goal)} ({k_pct}%)\n"
        f"🥩 {tr(uid,'protein')}: [{make_color_bar(totals['protein'], p_goal)}] {round(totals['protein'])}/{round(p_goal)} ({p_pct}%)\n"
        f"🥑 {tr(uid,'fat')}: [{make_color_bar(totals['fat'], f_goal)}] {round(totals['fat'])}/{round(f_goal)} ({f_pct}%)\n"
        f"🍞 {tr(uid,'carbs')}: [{make_color_bar(totals['carbs'], c_goal)}] {round(totals['carbs'])}/{round(c_goal)} ({c_pct}%)\n"
        f"💧 {tr(uid,'water')}: {w_ml} / {w_goal} ml",
        parse_mode="HTML",
        reply_markup=main_reply_kb(uid),
    )


async def start_onboarding_flow(message_or_cb, state: FSMContext, user_id: int):
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=tr(user_id, "gender_m"), callback_data="gender:m"),
        InlineKeyboardButton(text=tr(user_id, "gender_f"), callback_data="gender:f"),
    ]])
    if isinstance(message_or_cb, CallbackQuery):
        await message_or_cb.message.answer(tr(user_id, "onb_gender"), parse_mode="HTML", reply_markup=kb)
    else:
        await message_or_cb.answer(tr(user_id, "onb_gender"), parse_mode="HTML", reply_markup=kb)
    await state.set_state(Onboarding.gender)


@dp.message(Command("settings"))
@dp.message(F.text.in_({"⚙️ Налаштування", "⚙️ Settings", "⚙️ Ustawienia"}))
async def cmd_settings(message: Message):
    uid = message.from_user.id
    await message.answer(tr(uid, "settings_title"), parse_mode="HTML", reply_markup=settings_inline_kb(uid))


@dp.callback_query(F.data == "set:menu")
async def cb_set_menu(cb: CallbackQuery):
    uid = cb.from_user.id
    await cb.message.edit_text(tr(uid, "settings_title"), parse_mode="HTML", reply_markup=settings_inline_kb(uid))
    await cb.answer()


@dp.callback_query(F.data == "set:lang")
async def cb_set_lang(cb: CallbackQuery):
    uid = cb.from_user.id
    await cb.message.edit_text(tr(uid, "choose_lang"), parse_mode="HTML", reply_markup=lang_inline_kb(uid))
    await cb.answer()


@dp.callback_query(F.data.startswith("lang:"))
async def cb_choose_lang(cb: CallbackQuery):
    uid = cb.from_user.id
    lang = cb.data.split(":")[1]
    if lang not in ("uk", "en", "pl"):
        lang = "uk"
    _USER_LANG_CACHE[uid] = lang
    await cb.message.edit_text(tr(uid, "lang_saved"), parse_mode="HTML", reply_markup=settings_inline_kb(uid))
    await cb.message.answer("👇", reply_markup=main_reply_kb(uid))
    await cb.answer()


@dp.callback_query(F.data == "set:profile")
async def cb_set_profile(cb: CallbackQuery):
    uid = cb.from_user.id
    summary = await get_day_summary(uid, date.today().isoformat())
    user = summary["user"]
    prof = await get_user_profile(uid)
    metrics = await get_user_metrics(uid)
    w = next((m["weight"] for m in reversed(metrics) if m.get("weight")), 0)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(uid, "btn_update_profile"), callback_data="edit_profile")],
        [InlineKeyboardButton(text=tr(uid, "btn_update_weight"), callback_data="set:weight")],
        [InlineKeyboardButton(text=tr(uid, "btn_back"), callback_data="set:menu")],
    ])
    await cb.message.edit_text(
        tr(uid, "profile_title",
           height=int(prof.get("height", 175)),
           weight=w,
           kcal=round(float(user.get("daily_kcal_goal") or 2150)),
           p=round(float(user.get("protein_goal") or 140)),
           f=round(float(user.get("fat_goal") or 70)),
           c=round(float(user.get("carbs_goal") or 220))),
        parse_mode="HTML",
        reply_markup=kb,
    )
    await cb.answer()


@dp.callback_query(F.data == "set:weight")
async def cb_set_weight(cb: CallbackQuery, state: FSMContext):
    uid = cb.from_user.id
    await cb.message.answer(tr(uid, "ask_new_weight"), parse_mode="HTML")
    await state.set_state(Onboarding.quick_weight)
    await cb.answer()


@dp.message(Onboarding.quick_weight)
async def msg_quick_weight(message: Message, state: FSMContext):
    uid = message.from_user.id
    try:
        w = float((message.text or "").replace(",", ".").strip())
        if w < 30 or w > 300:
            raise ValueError()
    except ValueError:
        await message.answer(tr(uid, "invalid_number"))
        return
    await save_user_metrics(uid, {"log_date": date.today().isoformat(), "weight": w})
    await state.clear()
    await message.answer(tr(uid, "weight_updated", weight=f"{w:g}"), parse_mode="HTML", reply_markup=main_reply_kb(uid))


@dp.callback_query(F.data == "set:help")
async def cb_set_help(cb: CallbackQuery):
    uid = cb.from_user.id
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(uid, "btn_back"), callback_data="set:menu")]])
    await cb.message.edit_text(tr(uid, "help_text"), parse_mode="HTML", reply_markup=kb)
    await cb.answer()


@dp.message(Command("summary"))
@dp.message(F.text.in_({"📊 Підсумок дня", "📊 Daily summary", "📊 Podsumowanie dnia"}))
@dp.message(F.text.casefold().contains("підсумок дня"))
@dp.message(F.text.casefold().contains("daily summary"))
@dp.message(F.text.casefold().contains("podsumowanie dnia"))
async def cmd_summary(message: Message):
    await send_summary_msg(message)


@dp.message(Command("water"))
async def cmd_water(message: Message):
    uid = message.from_user.id
    new_ml = await add_water(uid, date.today().isoformat(), 250)
    await message.answer(tr(uid, "water_added", ml=new_ml), parse_mode="HTML")


@dp.message(Command("cancel_lm"))
async def cmd_cancel_last_meal(message: Message):
    uid = message.from_user.id
    summary = await get_day_summary(uid, date.today().isoformat())
    all_entries = [item for meal_items in summary["meals"].values() for item in meal_items]
    if not all_entries:
        await message.answer(tr(uid, "cancel_empty"))
        return
    last_entry = max(all_entries, key=lambda x: x["id"])
    await bulk_delete_entries(uid, [last_entry["id"]])
    await message.answer(tr(uid, "cancel_done", name=last_entry["name"], portion=last_entry["portion_label"], kcal=round(last_entry["kcal"])), parse_mode="HTML")


@dp.message(Command("pro"))
@dp.message(F.text.casefold().contains("преміум"))
@dp.message(F.text.casefold().contains("premium"))
async def cmd_pro(message: Message):
    uid = message.from_user.id
    await message.answer(tr(uid, "pro_info"), parse_mode="HTML", reply_markup=main_reply_kb(uid))


@dp.message(Command("help"))
async def cmd_help(message: Message):
    uid = message.from_user.id
    await message.answer(tr(uid, "help_text"), parse_mode="HTML", reply_markup=main_reply_kb(uid))


@dp.message(Command("profile"))
async def cmd_profile(message: Message, state: FSMContext):
    uid = message.from_user.id
    await ensure_user(uid)
    await start_onboarding_flow(message, state, uid)


@dp.callback_query(F.data == "edit_profile")
async def cb_edit_profile(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await start_onboarding_flow(cb, state, cb.from_user.id)


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    uid = message.from_user.id
    await ensure_user(uid)
    await state.clear()
    metrics = await get_user_metrics(uid)
    if metrics and any(m.get("weight") for m in metrics):
        last_w = next((m["weight"] for m in reversed(metrics) if m.get("weight")), 0)
        summary = await get_day_summary(uid, date.today().isoformat())
        totals = summary["totals"]
        k_goal = float(summary["user"].get("daily_kcal_goal") or 2150)
        await message.answer(
            tr(uid, "welcome_back", weight=f"{last_w:g}", kcal=round(totals["kcal"]), goal=round(k_goal), water=totals.get("water_ml", 0)),
            parse_mode="HTML",
            reply_markup=main_reply_kb(uid),
        )
    else:
        await start_onboarding_flow(message, state, uid)


@dp.callback_query(Onboarding.gender, F.data.startswith("gender:"))
async def cb_gender(cb: CallbackQuery, state: FSMContext):
    uid = cb.from_user.id
    g = cb.data.split(":")[1]
    await state.update_data(gender=g)
    await cb.message.edit_text(tr(uid, "gender_m") if g == "m" else tr(uid, "gender_f"), parse_mode="HTML")
    await cb.message.answer(tr(uid, "ask_year"), parse_mode="HTML")
    await state.set_state(Onboarding.birth_year)
    await cb.answer()


@dp.message(Onboarding.birth_year)
async def msg_birth_year(message: Message, state: FSMContext):
    uid = message.from_user.id
    try:
        year = int((message.text or "").strip())
        if year < 1920 or year > datetime.now().year - 10:
            raise ValueError()
    except ValueError:
        await message.answer(tr(uid, "invalid_number"))
        return
    age = datetime.now().year - year
    await state.update_data(age=age, birth_year=year)
    await message.answer(tr(uid, "ask_height", year=year, age=age), parse_mode="HTML")
    await state.set_state(Onboarding.height)


@dp.message(Onboarding.height)
async def msg_height(message: Message, state: FSMContext):
    uid = message.from_user.id
    try:
        h = float((message.text or "").replace(",", ".").strip())
        if h < 100 or h > 250:
            raise ValueError()
    except ValueError:
        await message.answer(tr(uid, "invalid_number"))
        return
    await state.update_data(height=h)
    await message.answer(tr(uid, "ask_weight", h=f"{h:g}"), parse_mode="HTML")
    await state.set_state(Onboarding.weight)


@dp.message(Onboarding.weight)
async def msg_weight(message: Message, state: FSMContext):
    uid = message.from_user.id
    try:
        w = float((message.text or "").replace(",", ".").strip())
        if w < 30 or w > 300:
            raise ValueError()
    except ValueError:
        await message.answer(tr(uid, "invalid_number"))
        return
    await state.update_data(weight=w)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(uid, "act_1"), callback_data="act:1.25")],
        [InlineKeyboardButton(text=tr(uid, "act_2"), callback_data="act:1.375")],
        [InlineKeyboardButton(text=tr(uid, "act_3"), callback_data="act:1.55")],
        [InlineKeyboardButton(text=tr(uid, "act_4"), callback_data="act:1.725")],
    ])
    await message.answer(tr(uid, "ask_activity", w=f"{w:g}"), parse_mode="HTML", reply_markup=kb)
    await state.set_state(Onboarding.activity)


@dp.callback_query(Onboarding.activity, F.data.startswith("act:"))
async def cb_activity(cb: CallbackQuery, state: FSMContext):
    uid = cb.from_user.id
    factor = float(cb.data.split(":")[1])
    data = await state.get_data()
    norms = calc_daily_norms(
        data.get("gender", "m"),
        int(data.get("age", 30)),
        float(data.get("height", 175)),
        float(data.get("weight", 80)),
        factor,
    )
    country = "pl" if get_lang(uid) == "pl" else ("us" if get_lang(uid) == "en" else "ua")
    await save_user_profile(uid, country=country, goal="deficit")
    await save_user_metrics(uid, {"log_date": date.today().isoformat(), "weight": float(data.get("weight", 80))})
    await state.clear()
    await cb.message.edit_text(
        tr(uid, "onb_done", kcal=norms["kcal"], p=norms["protein"], f=norms["fat"], c=norms["carbs"]),
        parse_mode="HTML",
    )
    await cb.message.answer("👇", reply_markup=main_reply_kb(uid))
    await cb.answer()


@dp.message(F.voice)
async def handle_voice(message: Message):
    uid = message.from_user.id
    wait_msg = await message.answer(tr(uid, "recognizing_voice"))
    file_info = await bot.get_file(message.voice.file_id)
    file_bytes = await bot.download_file(file_info.file_path)
    parsed, err = await parse_food_items_ai(uid, audio_bytes=file_bytes.read(), mime_type="audio/ogg")
    if not parsed:
        await wait_msg.edit_text(f"{tr(uid, 'err_voice')}\n<code>{err}</code>\n{tr(uid, 'retry')}", parse_mode="HTML")
        return
    entries = []
    for item in parsed["items"]:
        entry = {
            "log_date": date.today().isoformat(),
            "meal_type": "snack1",
            "name": str(item.get("title") or "Food"),
            "portion_label": f"{int(round(float(item.get('grams', 100))))} {tr(uid, 'g_u')}",
            "grams": float(item.get("grams", 100)),
            "kcal": float(item.get("calories", 0)),
            "protein": float(item.get("protein", 0)),
            "carbs": float(item.get("carbs", 0)),
            "fat": float(item.get("fat", 0)),
            "fiber": float(item.get("fiber", 0)),
            "sugar": float(item.get("sugar", 0)),
            "salt": float(item.get("salt", 0)),
            "source": "ai_voice",
        }
        await add_food_entry(uid, entry)
        entries.append(entry)
    await wait_msg.edit_text(await format_multi_meal_response(uid, entries, transcript=(parsed.get("transcript") or "").strip()), parse_mode="HTML")


@dp.message(F.photo)
async def handle_photo(message: Message):
    uid = message.from_user.id
    wait_msg = await message.answer(tr(uid, "recognizing_photo"))
    file_info = await bot.get_file(message.photo[-1].file_id)
    file_bytes = await bot.download_file(file_info.file_path)
    parsed, err = await parse_food_items_ai(uid, image_bytes=file_bytes.read(), mime_type="image/jpeg", caption=message.caption or "")
    if not parsed:
        await wait_msg.edit_text(f"{tr(uid, 'err_photo')}\n<code>{err}</code>\n{tr(uid, 'retry')}", parse_mode="HTML")
        return
    entries = []
    for item in parsed["items"]:
        entry = {
            "log_date": date.today().isoformat(),
            "meal_type": "lunch",
            "name": str(item.get("title") or "Meal"),
            "portion_label": f"{int(round(float(item.get('grams', 100))))} {tr(uid, 'g_u')}",
            "grams": float(item.get("grams", 100)),
            "kcal": float(item.get("calories", 0)),
            "protein": float(item.get("protein", 0)),
            "carbs": float(item.get("carbs", 0)),
            "fat": float(item.get("fat", 0)),
            "fiber": float(item.get("fiber", 0)),
            "sugar": float(item.get("sugar", 0)),
            "salt": float(item.get("salt", 0)),
            "source": "ai_photo",
        }
        await add_food_entry(uid, entry)
        entries.append(entry)
    await wait_msg.edit_text(await format_multi_meal_response(uid, entries), parse_mode="HTML")


@dp.message(F.text & ~F.text.startswith("/"))
async def handle_text(message: Message):
    uid = message.from_user.id
    wait_msg = await message.answer(tr(uid, "recognizing_text"))
    parsed, err = await parse_food_items_ai(uid, text=message.text)
    if not parsed:
        await wait_msg.edit_text(f"{tr(uid, 'err_text')}\n<code>{err}</code>\n{tr(uid, 'retry')}", parse_mode="HTML")
        return
    entries = []
    for item in parsed["items"]:
        entry = {
            "log_date": date.today().isoformat(),
            "meal_type": "snack1",
            "name": str(item.get("title") or "Food"),
            "portion_label": f"{int(round(float(item.get('grams', 100))))} {tr(uid, 'g_u')}",
            "grams": float(item.get("grams", 100)),
            "kcal": float(item.get("calories", 0)),
            "protein": float(item.get("protein", 0)),
            "carbs": float(item.get("carbs", 0)),
            "fat": float(item.get("fat", 0)),
            "fiber": float(item.get("fiber", 0)),
            "sugar": float(item.get("sugar", 0)),
            "salt": float(item.get("salt", 0)),
            "source": "ai_text",
        }
        await add_food_entry(uid, entry)
        entries.append(entry)
    await wait_msg.edit_text(await format_multi_meal_response(uid, entries), parse_mode="HTML")


@dp.pre_checkout_query()
async def process_pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@dp.message(F.successful_payment)
async def process_successful_payment(message: Message):
    await set_user_pro(message.from_user.id, True)
    await message.answer("🎉 CaloLaba PRO!", parse_mode="HTML")


async def setup_bot_commands():
    commands = [
        BotCommand(command="settings", description="Налаштування / Settings / Ustawienia"),
        BotCommand(command="summary", description="Підсумок / Summary / Podsumowanie"),
        BotCommand(command="water", description="+250 ml water"),
        BotCommand(command="cancel_lm", description="Undo last meal"),
        BotCommand(command="profile", description="Edit profile"),
        BotCommand(command="pro", description="PREMIUM"),
        BotCommand(command="start", description="Start / Menu"),
        BotCommand(command="help", description="Help / Pomoc"),
    ]
    await bot.set_my_commands(commands, scope=BotCommandScopeDefault())


async def main():
    await init_db()
    await setup_bot_commands()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
