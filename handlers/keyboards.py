from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from i18n import t

CHANNEL_URL = "https://t.me/your_channel"  # overridden at startup from config


def set_channel_url(url: str):
    global CHANNEL_URL
    CHANNEL_URL = url


def main_menu_kb(lang="ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("btn_stars", lang), callback_data="buy_stars"),
         InlineKeyboardButton(text=t("btn_premium", lang), callback_data="buy_premium")],
        [InlineKeyboardButton(text=t("btn_ads", lang), callback_data="tg_ads")],
        [InlineKeyboardButton(text=t("btn_topup", lang), callback_data="topup")],
        [InlineKeyboardButton(text=t("btn_profile", lang), callback_data="profile"),
         InlineKeyboardButton(text=t("btn_calculator", lang), callback_data="calculator")],
        [InlineKeyboardButton(text=t("btn_lang", lang), callback_data="set_lang")],
        [InlineKeyboardButton(text=t("btn_channel", lang), url=CHANNEL_URL)],
    ])


def buy_kb_with_favs(prefix: str, favs: list[dict] | None = None, lang="ru") -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=t("btn_self", lang), callback_data=f"{prefix}_self")]]
    rows.append([InlineKeyboardButton(text="═══ ⭐ ═══", callback_data="noop")])
    if favs:
        row = []
        for f in favs[:10]:
            label = f.get("label") or f["username"]
            row.append(InlineKeyboardButton(text=f"@{label}", callback_data=f"{prefix}_fav_{f['username']}"))
            if len(row) == 2: rows.append(row); row = []
        if row: rows.append(row)
    else:
        empty = "список пуст" if lang == "ru" else "empty"
        rows.append([InlineKeyboardButton(text=empty, callback_data="noop")])
    rows.append([
        InlineKeyboardButton(text="➕", callback_data=f"fav_add_{prefix}"),
        InlineKeyboardButton(text="➖", callback_data=f"fav_del_{prefix}"),
    ])
    rows.append([InlineKeyboardButton(text=t("btn_back", lang), callback_data="back_main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_kb(cb: str = "back_main", lang="ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("btn_back", lang), callback_data=cb)],
    ])


def premium_duration_kb(prices: dict, lang="ru") -> InlineKeyboardMarkup:
    ml = {3: ("3 месяца","3 months"), 6: ("6 месяцев","6 months"), 12: ("12 месяцев","12 months")}
    buttons = []
    for m in (3, 6, 12):
        usd, rub = prices[m]
        label = ml[m][0] if lang == "ru" else ml[m][1]
        buttons.append([InlineKeyboardButton(text=f"{label} // {usd:.2f}$ (~{rub:.0f}₽)", callback_data=f"premium_dur_{m}")])
    buttons.append([InlineKeyboardButton(text=t("btn_back", lang), callback_data="back_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def confirm_purchase_kb(order_id: int, lang="ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("btn_confirm", lang), callback_data=f"confirm_buy_{order_id}")],
        [InlineKeyboardButton(text=t("btn_back", lang), callback_data="back_main")],
    ])


def profile_kb(lang="ru", has_wallet=False) -> InlineKeyboardMarkup:
    wallet_text = ("💎 Кошелёк: подключён" if lang == "ru" else "💎 Wallet: connected") if has_wallet else ("💎 Подключить кошелёк" if lang == "ru" else "💎 Connect Wallet")
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=wallet_text, callback_data="wallet_manage")],
        [InlineKeyboardButton(text=t("btn_history", lang), callback_data="history")],
        [InlineKeyboardButton(text=t("btn_referral", lang), callback_data="referral")],
        [InlineKeyboardButton(text=t("btn_lang", lang), callback_data="set_lang")],
        [InlineKeyboardButton(text=t("btn_back", lang), callback_data="back_main")],
    ])


def referral_kb(lang="ru") -> InlineKeyboardMarkup:
    ref_list = "📋 Список рефералов" if lang == "ru" else "📋 Referral List"
    ref_wd = "💰 Вывод баланса" if lang == "ru" else "💰 Withdraw"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=ref_list, callback_data="ref_list")],
        [InlineKeyboardButton(text=ref_wd, callback_data="ref_withdraw")],
        [InlineKeyboardButton(text=t("btn_back", lang), callback_data="profile")],
    ])


def topup_kb(lang="ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("btn_yoomoney", lang), callback_data="topup_yoomoney")],
        [InlineKeyboardButton(text=t("btn_crypto", lang), callback_data="topup_crypto")],
        [InlineKeyboardButton(text="💎 TON Direct", callback_data="topup_ton")],
        [InlineKeyboardButton(text=t("btn_back", lang), callback_data="back_main")],
    ])


def lang_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang_ru"),
         InlineKeyboardButton(text="🇬🇧 English", callback_data="lang_en")],
        [InlineKeyboardButton(text="◀️", callback_data="back_main")],
    ])


def tg_ads_amount_kb(lang="ru") -> InlineKeyboardMarkup:
    amounts = [50, 100, 250, 500, 1000, 2500]
    rows = []; row = []
    for a in amounts:
        row.append(InlineKeyboardButton(text=f"⭐ {a}", callback_data=f"ads_amount_{a}"))
        if len(row) == 3: rows.append(row); row = []
    if row: rows.append(row)
    custom = "✏️ Своё количество" if lang == "ru" else "✏️ Custom amount"
    rows.append([InlineKeyboardButton(text=custom, callback_data="ads_custom")])
    rows.append([InlineKeyboardButton(text=t("btn_back", lang), callback_data="back_main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_confirm_kb(order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"admin_confirm_{order_id}"),
         InlineKeyboardButton(text="❌ Отклонить", callback_data=f"admin_reject_{order_id}")],
    ])
