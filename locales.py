TEXTS = {
    "uk": {
        "welcome": (
            "Привіт! Я твій розумний лічильник калорій та КБЖУ 🥑\n\n"
            "Давай за 1 хвилину налаштуємо твою персональну норму.\n"
            "Обери свою стать:"
        ),
        "choose_lang": "🌐 Обери мову інтерфейсу / Choose language:",
        "lang_saved": "✅ Мову змінено на українську!",
        "gender_m": "👨 Чоловік",
        "gender_f": "👩 Жінка",
        "ask_age": "Скільки тобі повних років? (Напиши число, наприклад: 28)",
        "ask_height": "Який у тебе зріст у см? (Наприклад: 175)",
        "ask_weight": "Яка твоя поточна вага у кг? (Наприклад: 74.5)",
        "invalid_number": "⚠️ Введи, будь ласка, коректне число.",
        "ask_activity": "Який у тебе рівень фізичної активності?",
        "act_low": "🪑 Сидячий (офіс, мінімум спорту)",
        "act_light": "🚶 Легка (1–3 тренування/тиждень)",
        "act_med": "🏃 Середня (3–5 тренувань/тиждень)",
        "act_high": "🔥 Висока (щоденні навантаження)",
        "ask_goal": "Яка твоя головна ціль зараз?",
        "goal_lose": "📉 Схуднути",
        "goal_keep": "⚖️ Утримати вагу",
        "goal_gain": "💪 Набрати м'язову масу",
        "ask_diet": "Який тип харчування тобі ближчий?",
        "diet_std": "🥗 Збалансований",
        "diet_hp": "🥩 Високобілковий",
        "diet_keto": "🥑 Низьковуглеводний / Кето",
        "profile_ready": (
            "🎉 <b>Твій профіль готовий!</b>\n\n"
            "🔥 Денна норма: <b>{calories} ккал</b>\n"
            "🥩 Білки: <b>{protein} г</b>\n"
            "🥑 Жири: <b>{fat} г</b>\n"
            "🌾 Вуглеводи: <b>{carbs} г</b>\n\n"
            "Відкривай <b>Mini App</b>, щоб додавати страви, сканувати штрихкоди та стежити за прогресом, "
            "або просто напиши в чат, що ти з'їв (наприклад: <i>вівсянка 150 г і банан 100 г</i>)!"
        ),
        "btn_open_app": "📱 Відкрити Mini App",
        "btn_premium": "👑 Преміум",
        "btn_sleep": "😴 Записати сон",
        "btn_lang": "🌐 Мова (UK/EN)",
        "btn_recalc": "🔄 Перерахувати норму",
        "limit_reached": (
            "🔒 <b>Вичерпано безкоштовний ліміт!</b>\n\n"
            "На базовому тарифі доступно до <b>10 записів на тиждень</b>.\n"
            "Оформи <b>Преміум</b>, щоб зняти обмеження, бачити кальцій, магній, сіль і цукор та розпізнавати страви по фото!"
        ),
        "premium_offer": (
            "👑 <b>Преміум-доступ</b>\n\n"
            "✅ Безлімітні записи в щоденнику щодня\n"
            "✅ Точний контроль: Кальцій, Магній, Сіль, Цукор\n"
            "✅ Розпізнавання страв і ваги по фото (Gemini / Groq AI)\n"
            "✅ Розширений контроль режиму сну\n\n"
            "Обери тариф у Telegram Stars:"
        ),
        "buy_month": "⭐ Місяць — {price} Stars",
        "buy_year": "🌟 Рік — {price} Stars (вигідно)",
        "premium_success": "🎉 Дякуємо! <b>Преміум-підписка активована!</b> Усі функції вже відкриті в Mini App.",
        "sleep_ask": "😴 Скільки годин ти спав(ла) минулої ночі?",
        "sleep_saved": "✅ Сон записано: <b>{hours} год</b>. Гарного та енергійного дня!",
        "photo_prem_only": "📸 Розпізнавання страв по фото доступне у <b>Преміум-тарифі</b>.",
        "photo_processing": "⏳ Аналізую фото страви за допомогою ШІ...",
        "photo_recognized": (
            "🍽 <b>Розпізнано по фото:</b> {name}\n"
            "⚖️ Порція: {grams} г | 🔥 <b>{kcal} ккал</b>\n"
            "Б: {p} г • Ж: {f} г • В: {c} г\n\n"
            "Запис автоматично додано у твій щоденник!"
        ),
        "text_meal_added": (
            "✅ <b>Записано в щоденник:</b> {name}\n"
            "⚖️ Порція: {grams} г | 🔥 <b>{kcal} ккал</b> (Б: {p} г • Ж: {f} г • В: {c} г)"
        ),
        "text_unknown": "Щоб записати прийом їжі текстом, напиши наприклад: <i>гречка 200 г і куряче філе 150 г</i>, або відкрий <b>Mini App</b>.",
        "rem_breakfast": "🍳 Доброго ранку! Не забудь записати свій <b>сніданок</b>, щоб тримати курс до цілі.",
        "rem_lunch": "🍲 Час обіду! Запиши, що ти поїв(ла), поки не забулося.",
        "rem_dinner": "🥗 Як пройшла <b>вечеря</b>? Додай прийом їжі в щоденник за 10 секунд.",
        "rem_daily": "📊 Сьогодні ти ще не вніс(ла) жодного прийому їжі. Зроби перший запис у Mini App!",
        "rem_upsell": (
            "👑 <b>Підказка дня:</b> з Преміум-доступом ти можеш фотографувати тарілку замість ручного вводу "
            "та контролювати цукор, сіль, кальцій і магній без ліміту в 10 записів на тиждень!"
        ),
    },
    "en": {
        "welcome": (
            "Hi! I am your smart Calorie & Macro Tracker 🥑\n\n"
            "Let's calculate your daily targets in 1 minute.\n"
            "Select your gender:"
        ),
        "choose_lang": "🌐 Choose interface language / Обери мову:",
        "lang_saved": "✅ Language switched to English!",
        "gender_m": "👨 Male",
        "gender_f": "👩 Female",
        "ask_age": "How old are you? (Enter a number, e.g., 28)",
        "ask_height": "What is your height in cm? (e.g., 175)",
        "ask_weight": "What is your current weight in kg? (e.g., 74.5)",
        "invalid_number": "⚠️ Please enter a valid number.",
        "ask_activity": "What is your daily physical activity level?",
        "act_low": "🪑 Sedentary (desk job, minimal exercise)",
        "act_light": "🚶 Light (1–3 workouts/week)",
        "act_med": "🏃 Moderate (3–5 workouts/week)",
        "act_high": "🔥 High (daily intense activity)",
        "ask_goal": "What is your primary goal right now?",
        "goal_lose": "📉 Lose weight",
        "goal_keep": "⚖️ Maintain weight",
        "goal_gain": "💪 Gain muscle",
        "ask_diet": "Which diet style suits you best?",
        "diet_std": "🥗 Balanced",
        "diet_hp": "🥩 High-Protein",
        "diet_keto": "🥑 Low-Carb / Keto",
        "profile_ready": (
            "🎉 <b>Your profile is ready!</b>\n\n"
            "🔥 Daily target: <b>{calories} kcal</b>\n"
            "🥩 Protein: <b>{protein} g</b>\n"
            "🥑 Fat: <b>{fat} g</b>\n"
            "🌾 Carbs: <b>{carbs} g</b>\n\n"
            "Open the <b>Mini App</b> to log meals, scan barcodes, and track your progress, "
            "or simply type what you ate (e.g., <i>oatmeal 150g and banana 100g</i>)!"
        ),
        "btn_open_app": "📱 Open Mini App",
        "btn_premium": "👑 Premium",
        "btn_sleep": "😴 Log Sleep",
        "btn_lang": "🌐 Language (UK/EN)",
        "btn_recalc": "🔄 Recalculate Targets",
        "limit_reached": (
            "🔒 <b>Free weekly limit reached!</b>\n\n"
            "The basic plan includes up to <b>10 entries per week</b>.\n"
            "Upgrade to <b>Premium</b> for unlimited logging, Calcium, Magnesium, Salt & Sugar tracking, and AI photo recognition!"
        ),
        "premium_offer": (
            "👑 <b>Premium Access</b>\n\n"
            "✅ Unlimited daily food logs\n"
            "✅ Precision micronutrients: Calcium, Magnesium, Salt, Sugar\n"
            "✅ AI meal & portion recognition from photos (Gemini / Groq)\n"
            "✅ Advanced sleep & recovery tracking\n\n"
            "Choose your plan via Telegram Stars:"
        ),
        "buy_month": "⭐ 1 Month — {price} Stars",
        "buy_year": "🌟 1 Year — {price} Stars (Best value)",
        "premium_success": "🎉 Thank you! <b>Premium subscription is active!</b> All features are now unlocked in the Mini App.",
        "sleep_ask": "😴 How many hours did you sleep last night?",
        "sleep_saved": "✅ Sleep logged: <b>{hours} h</b>. Have an energized day!",
        "photo_prem_only": "📸 AI meal photo recognition is available on the <b>Premium plan</b>.",
        "photo_processing": "⏳ Analyzing your meal photo with AI...",
        "photo_recognized": (
            "🍽 <b>Recognized from photo:</b> {name}\n"
            "⚖️ Portion: {grams} g | 🔥 <b>{kcal} kcal</b>\n"
            "P: {p} g • F: {f} g • C: {c} g\n\n"
            "Automatically added to your daily log!"
        ),
        "text_meal_added": (
            "✅ <b>Logged to diary:</b> {name}\n"
            "⚖️ Portion: {grams} g | 🔥 <b>{kcal} kcal</b> (P: {p} g • F: {f} g • C: {c} g)"
        ),
        "text_unknown": "To log a meal by text, type something like: <i>buckwheat 200g and chicken breast 150g</i>, or open the <b>Mini App</b>.",
        "rem_breakfast": "🍳 Good morning! Don't forget to log your <b>breakfast</b> to stay on track.",
        "rem_lunch": "🍲 Lunchtime! Log what you ate while it's fresh in mind.",
        "rem_dinner": "🥗 How was <b>dinner</b>? Add your meal to the diary in 10 seconds.",
        "rem_daily": "📊 You haven't logged any meals today yet. Make your first entry in the Mini App!",
        "rem_upsell": (
            "👑 <b>Daily Tip:</b> With Premium, snap a photo of your plate instead of typing "
            "and track sugar, salt, calcium & magnesium without the 10-entry weekly limit!"
        ),
    }
}

def t(lang: str, key: str, **kwargs) -> str:
    lang = lang if lang in TEXTS else "uk"
    text = TEXTS[lang].get(key, TEXTS["uk"].get(key, key))
    return text.format(**kwargs) if kwargs else text
