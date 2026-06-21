"""
Internationalization: ru/en.
Usage: t = get_text(lang); t("main_menu", bal="10.00 USD")
"""

TEXTS = {
    # ── Main Menu ──
    "main_menu": {
        "ru": "💰 Баланс: <b>{bal}</b>\n\n🛍 Покупайте Stars & Premium по выгодным курсам\n\n👥 Зарабатывайте с реферальной системы (более 50% с прибыли)\n\n📌 Выберите действие",
        "en": "💰 Balance: <b>{bal}</b>\n\n🛍 Buy Stars & Premium at the best rates\n\n👥 Earn with referral system (50%+ of profit)\n\n📌 Choose an action",
    },
    # ── Buttons ──
    "btn_stars": {"ru": "⭐ Звезды", "en": "⭐ Stars"},
    "btn_premium": {"ru": "👑 Премиум", "en": "👑 Premium"},
    "btn_gifts": {"ru": "🎁 Подарки", "en": "🎁 Gifts"},
    "btn_ads": {"ru": "📣 Telegram Ads", "en": "📣 Telegram Ads"},
    "btn_topup": {"ru": "💳 Пополнить баланс", "en": "💳 Top Up Balance"},
    "btn_profile": {"ru": "👤 Профиль", "en": "👤 Profile"},
    "btn_calculator": {"ru": "🔢 Калькулятор", "en": "🔢 Calculator"},
    "btn_channel": {"ru": "📢 Наш канал", "en": "📢 Our Channel"},
    "btn_back": {"ru": "◀️ Назад", "en": "◀️ Back"},
    "btn_self": {"ru": "🙋 Покупаю себе", "en": "🙋 For myself"},
    "btn_favs": {"ru": "⭐ Избранные", "en": "⭐ Favorites"},
    "btn_confirm": {"ru": "✅ Подтвердить покупку", "en": "✅ Confirm Purchase"},
    "btn_history": {"ru": "📜 История", "en": "📜 History"},
    "btn_referral": {"ru": "👥 Реферальная система", "en": "👥 Referral System"},
    "btn_orders": {"ru": "🛒 Заказы", "en": "🛒 Orders"},
    "btn_deposits": {"ru": "💳 Пополнения", "en": "💳 Deposits"},
    "btn_yoomoney": {"ru": "💳 ЮMoney (СБП/Карта)", "en": "💳 YooMoney (Card)"},
    "btn_crypto": {"ru": "💎 Crypto Bot", "en": "💎 Crypto Bot"},
    "btn_pay": {"ru": "💳 Оплатить", "en": "💳 Pay"},
    "btn_check": {"ru": "🔄 Проверить", "en": "🔄 Check"},
    "btn_cancel": {"ru": "❌ Отмена", "en": "❌ Cancel"},
    "btn_lang": {"ru": "🌐 Language", "en": "🌐 Язык"},
    # ── Buy Stars ──
    "stars_enter_user": {
        "ru": "⭐ <b>Покупка Stars</b>\n\n📝 Введите @юзернейм пользователя",
        "en": "⭐ <b>Buy Stars</b>\n\n📝 Enter @username of the recipient",
    },
    "stars_enter_amount": {
        "ru": "⭐ Покупка Telegram-звёзд\n\n👤 Получатель: @{un}\n💰 Баланс: {bal} = {avail} stars\n\n📝 Введите количество (мин. 50):",
        "en": "⭐ Buy Telegram Stars\n\n👤 Recipient: @{un}\n💰 Balance: {bal} = {avail} stars\n\n📝 Enter amount (min 50):",
    },
    "stars_confirm": {
        "ru": "⭐ Подтверждение\n\n📦 #{oid}\n👤 @{un}\n⭐ {amount} Stars\n💰 {price}\n\nПодтвердите:",
        "en": "⭐ Confirmation\n\n📦 #{oid}\n👤 @{un}\n⭐ {amount} Stars\n💰 {price}\n\nConfirm:",
    },
    # ── Buy Premium ──
    "premium_enter_user": {
        "ru": "👑 <b>Покупка Premium</b>\n\n📝 Введите @юзернейм получателя",
        "en": "👑 <b>Buy Premium</b>\n\n📝 Enter @username of the recipient",
    },
    "premium_select": {
        "ru": "👑 Покупка Telegram-премиум\n\n👤 Получатель: @{un}\n💰 Баланс: {bal}\n\n📌 Выберите срок:",
        "en": "👑 Buy Telegram Premium\n\n👤 Recipient: @{un}\n💰 Balance: {bal}\n\n📌 Choose duration:",
    },
    "premium_confirm": {
        "ru": "👑 Подтверждение\n\n📦 #{oid}\n👤 @{un}\n⏳ {dur}\n💰 {price}\n\nПодтвердите:",
        "en": "👑 Confirmation\n\n📦 #{oid}\n👤 @{un}\n⏳ {dur}\n💰 {price}\n\nConfirm:",
    },
    # ── Gifts ──
    "gifts_title": {
        "ru": "🎁 <b>Покупка подарка</b>\n\nАктуальные подарки Telegram — обычные и праздничные.\nКаталог обновляется автоматически.\n\n📌 Выберите подарок:",
        "en": "🎁 <b>Buy Gift</b>\n\nCurrent Telegram gifts — regular and seasonal.\nCatalog updates automatically.\n\n📌 Choose a gift:",
    },
    "gift_confirm": {
        "ru": "🎁 Подтверждение\n\n📦 #{oid}\n{emoji} {stars}⭐\n👤 @{un}\n💰 {price}\n\nПодтвердите:",
        "en": "🎁 Confirmation\n\n📦 #{oid}\n{emoji} {stars}⭐\n👤 @{un}\n💰 {price}\n\nConfirm:",
    },
    # ── TG Ads ──
    "ads_enter_channel": {
        "ru": "📣 Пополнение Telegram Ads\n\nОтправим Stars на ваш канал для запуска рекламы.\nПосле получения: настройки канала → Монетизация → Buy Ads.\n\n💡 Telegram даёт скидку ~30% на рекламу при оплате Stars!\n\n💰 Баланс: {bal}\n\n📝 Введите @юзернейм вашего канала:",
        "en": "📣 Top Up Telegram Ads\n\nWe'll send Stars to your channel for running ads.\nAfter receiving: channel settings → Monetization → Buy Ads.\n\n💡 Telegram gives ~30% discount on ads paid with Stars!\n\n💰 Balance: {bal}\n\n📝 Enter your channel @username:",
    },
    # ── Profile ──
    "profile": {
        "ru": "👤 Профиль\n\n💰 Баланс: {bal}\n🎁 Реферальный: {ref_bal}\n\n⭐ Звезд: {stars_count} ({stars_usd}$)\n👑 Премиум: {prem_months} мес ({prem_usd}$)\n💳 Пополнений: {topup}",
        "en": "👤 Profile\n\n💰 Balance: {bal}\n🎁 Referral: {ref_bal}\n\n⭐ Stars: {stars_count} ({stars_usd}$)\n👑 Premium: {prem_months} mo ({prem_usd}$)\n💳 Top-ups: {topup}",
    },
    # ── Top Up ──
    "topup_menu": {
        "ru": "💳 Пополнить\n\n💰 {bal}\n🔄 Способов: 3",
        "en": "💳 Top Up\n\n💰 {bal}\n🔄 Methods: 3",
    },
    "topup_yoomoney": {
        "ru": "💳 Пополнение через ЮMoney\n\nОплата по СБП или банковской картой.\nМинимум: {min} USD\n\n📝 Введите сумму в USD:",
        "en": "💳 Top Up via YooMoney\n\nPay by card.\nMinimum: {min} USD\n\n📝 Enter amount in USD:",
    },
    "topup_crypto": {
        "ru": "💎 Пополнение через CryptoBot\n\nОплата любой криптовалютой.\nМинимум: {min} USD\n\n📝 Введите сумму в USD:",
        "en": "💎 Top Up via CryptoBot\n\nPay with any crypto.\nMinimum: {min} USD\n\n📝 Enter amount in USD:",
    },
    # ── Calculator ──
    "calc_enter": {
        "ru": "🔢 Калькулятор\n\n📝 Введите кол-во звёзд:",
        "en": "🔢 Calculator\n\n📝 Enter number of stars:",
    },
    "calc_result": {
        "ru": "🔢 <b>Результат</b>\n\n⭐ {n} stars\n💵 1шт: {sp}$\n💰 Итого: {total}",
        "en": "🔢 <b>Result</b>\n\n⭐ {n} stars\n💵 Each: {sp}$\n💰 Total: {total}",
    },
    # ── Common ──
    "new_referral": {"ru": "🎉 Новый реферал: {name}!", "en": "🎉 New referral: {name}!"},
    "processing": {"ru": "⏳ #{oid} обрабатываю...", "en": "⏳ #{oid} processing..."},
    "order_done": {"ru": "✅ #{oid} выполнен! @{un} 🎉", "en": "✅ #{oid} completed! @{un} 🎉"},
    "order_fail": {"ru": "❌ {err}\nВозвращено.", "en": "❌ {err}\nRefunded."},
    "err_no_username": {"ru": "У вас нет username!", "en": "You don't have a username!"},
    "err_bad_username": {"ru": "❌ Некорректный username:", "en": "❌ Invalid username:"},
    "err_number": {"ru": "❌ Введите число:", "en": "❌ Enter a number:"},
    "err_min_stars": {"ru": "❌ Минимум 50:", "en": "❌ Minimum 50:"},
    "err_max_stars": {"ru": "❌ Макс. 10 000 000:", "en": "❌ Max 10,000,000:"},
    "err_low_bal": {"ru": "❌ Недостаточно средств.", "en": "❌ Insufficient funds."},
    "err_not_found": {"ru": "Не найден", "en": "Not found"},
    "err_foreign_order": {"ru": "Чужой заказ", "en": "Not your order"},
    "err_already_done": {"ru": "Заказ уже обработан", "en": "Order already processed"},
    "bal_credited": {"ru": "✅ Баланс пополнен на <b>{amt} USD</b>!", "en": "✅ Balance topped up by <b>{amt} USD</b>!"},
    "dep_cancelled": {"ru": "❌ Пополнение #{dep_id} отменено.", "en": "❌ Top-up #{dep_id} cancelled."},
    "dep_pending": {"ru": "⏳ Оплата ещё не поступила. Она зачислится автоматически.", "en": "⏳ Payment not received yet. It will be credited automatically."},
    "dep_expired": {"ru": "❌ Счёт истёк.", "en": "❌ Invoice expired."},
    "dep_already": {"ru": "✅ Уже зачислено!", "en": "✅ Already credited!"},
    "2fa_prompt": {
        "ru": "🔐 Подтверждение покупки на {price}$\n\nДля безопасности нажмите кнопку с числом <b>{code}</b>:",
        "en": "🔐 Confirm purchase for {price}$\n\nFor security, press the button with number <b>{code}</b>:",
    },
    "2fa_fail": {"ru": "❌ Неверный код. Заказ отменён.", "en": "❌ Wrong code. Order cancelled."},
    "lang_changed": {"ru": "🇷🇺 Язык изменён на русский", "en": "🇬🇧 Language changed to English"},
    "choose_lang": {"ru": "🌐 Выберите язык / Choose language:", "en": "🌐 Выберите язык / Choose language:"},
    "history_title": {"ru": "📜 История:", "en": "📜 History:"},
    "empty_orders": {"ru": "🛒 Пусто.", "en": "🛒 Empty."},
    "empty_deposits": {"ru": "💳 Пусто.", "en": "💳 Empty."},
}

DEFAULT_LANG = "ru"


def apply_branding(brand_name: str = "", brand_emoji: str = "", brand_welcome: str = ""):
    """Override i18n texts with white-label branding."""
    if brand_welcome:
        TEXTS["main_menu"]["ru"] = brand_welcome
        TEXTS["main_menu"]["en"] = brand_welcome


def t(key: str, lang: str = DEFAULT_LANG, **kwargs) -> str:
    """Get translated string. Falls back to ru if key missing for lang."""
    entry = TEXTS.get(key)
    if not entry:
        return key
    text = entry.get(lang, entry.get(DEFAULT_LANG, key))
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError):
            return text
    return text
