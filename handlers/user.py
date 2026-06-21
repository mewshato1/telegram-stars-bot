import logging, random
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart, CommandObject, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from config.settings import Config
from database.db import Database, OrderType, OrderStatus
from services.orders import OrderService
from services.antifraud import AntifraudService
from services.rates import get_usd_rub, bal_str
from handlers.menu_helper import send_menu, safe_edit
from handlers.keyboards import (main_menu_kb, buy_kb_with_favs, back_kb, premium_duration_kb,
    confirm_purchase_kb, profile_kb, topup_kb, tg_ads_amount_kb, lang_kb)
from i18n import t
from middlewares import set_user_lang

logger = logging.getLogger(__name__)
router = Router()

class BuyStarsStates(StatesGroup):
    waiting_username = State()
    waiting_amount = State()
class BuyPremiumStates(StatesGroup):
    waiting_username = State()
class BuyGiftStates(StatesGroup):
    waiting_username = State()
class CalculatorStates(StatesGroup):
    waiting_amount = State()
class TgAdsStates(StatesGroup):
    waiting_channel = State()
    waiting_amount = State()
class FavAddStates(StatesGroup):
    waiting_username = State()
class FavDelStates(StatesGroup):
    waiting_username = State()

# ── Dynamic gift catalog from Telegram API ──

from services.gifts import fetch_gifts, send_gift_to_user, resolve_user_id

async def _gift_kb(bot, page=0, per_page=10) -> InlineKeyboardMarkup:
    gifts = await fetch_gifts(bot)
    start = page * per_page; end = start + per_page
    items = gifts[start:end]
    rows = []
    row = []
    for g in items:
        label = f"{g['emoji']} {g['stars']}⭐"
        if g["limited"] and g["remaining"]:
            label += f" 🔥{g['remaining']}"
        row.append(InlineKeyboardButton(text=label, callback_data=f"gpick_{g['id']}"))
        if len(row) == 3: rows.append(row); row = []
    if row: rows.append(row)
    nav = []
    if page > 0: nav.append(InlineKeyboardButton(text="◀️", callback_data=f"gpage_{page-1}"))
    if end < len(gifts): nav.append(InlineKeyboardButton(text="▶️", callback_data=f"gpage_{page+1}"))
    if nav: rows.append(nav)
    rows.append([InlineKeyboardButton(text="◀️ Назад", callback_data="back_main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def _main_text(bal, lang="ru"):
    return t("main_menu", lang, bal=bal_str(bal))

# ── Start & Menu ──

@router.message(CommandStart())
async def cmd_start(msg: Message, command: CommandObject, db: Database, state: FSMContext, lang: str = "ru"):
    await state.clear()
    ref = None
    if command.args and command.args.startswith("ref_"):
        try:
            rid = int(command.args[4:])
            if rid != msg.from_user.id and not await db.get_user(msg.from_user.id): ref = rid
        except ValueError: pass
    await db.upsert_user(msg.from_user.id, msg.from_user.username, msg.from_user.first_name, ref)
    if ref:
        try: await msg.bot.send_message(ref, t("new_referral", lang, name=msg.from_user.first_name))
        except: pass
    u = await db.get_user(msg.from_user.id)
    lang = u.get("lang", "ru") if u else "ru"
    set_user_lang(msg.from_user.id, lang)
    await send_menu(msg, db, "main_menu", _main_text(u["balance"] if u else 0, lang), reply_markup=main_menu_kb(lang))

@router.message(Command("stars"))
async def cmd_stars(msg: Message, state: FSMContext, db: Database, lang: str = "ru"):
    await state.clear()
    await state.set_state(BuyStarsStates.waiting_username)
    await state.update_data(flow="stars")
    favs = await db.get_favorites(msg.from_user.id)
    await msg.answer(t("stars_enter_user", lang), reply_markup=buy_kb_with_favs("stars", favs, lang))

@router.message(Command("premium"))
async def cmd_premium(msg: Message, state: FSMContext, db: Database, lang: str = "ru"):
    await state.clear()
    await state.set_state(BuyPremiumStates.waiting_username)
    await state.update_data(flow="premium")
    favs = await db.get_favorites(msg.from_user.id)
    await msg.answer(t("premium_enter_user", lang), reply_markup=buy_kb_with_favs("premium", favs, lang))

@router.message(Command("profile"))
async def cmd_profile(msg: Message, state: FSMContext, db: Database, lang: str = "ru"):
    await state.clear()
    u = await db.get_user(msg.from_user.id)
    if not u:
        await msg.answer(t("err_not_found", lang)); return
    has_wallet = bool(u.get("wallet"))
    await msg.answer(t("profile", lang,
        bal=bal_str(u['balance']), ref_bal=bal_str(u['referral_balance']),
        stars_count=u.get('total_stars_bought',0), stars_usd=f"{u.get('total_stars_usd',0):.2f}",
        prem_months=u.get('total_premium_months',0), prem_usd=f"{u.get('total_premium_usd',0):.2f}",
        topup=bal_str(u.get('total_topup_usd',0))), reply_markup=profile_kb(lang, has_wallet))

@router.message(Command("referral"))
async def cmd_referral(msg: Message, state: FSMContext, db: Database, config: Config, lang: str = "ru"):
    await state.clear()
    u = await db.get_user(msg.from_user.id)
    if not u:
        await msg.answer(t("err_not_found", lang)); return
    stats = await db.get_referral_stats(msg.from_user.id)
    from handlers.keyboards import referral_kb
    bot_info = await msg.bot.get_me()
    link = f"https://t.me/{bot_info.username}?start=ref_{msg.from_user.id}"
    r = config.referral
    text = (
        f"👥 {'Referral System' if lang == 'en' else 'Реферальная система'}\n\n"
        f"🔗 {'Your link' if lang == 'en' else 'Ваша ссылка'}:\n<code>{link}</code>\n\n"
        f"💰 {'Referral balance' if lang == 'en' else 'Реферальный баланс'}: {bal_str(stats['balance'])}\n"
        f"👥 {'Referrals' if lang == 'en' else 'Рефералы'}: {stats['total']}"
    )
    await msg.answer(text, reply_markup=referral_kb(lang), parse_mode="HTML")

@router.callback_query(F.data == "back_main")
async def back_main(cb: CallbackQuery, db: Database, state: FSMContext, lang: str = "ru"):
    await state.clear()
    u = await db.get_user(cb.from_user.id)
    await send_menu(cb, db, "main_menu", _main_text(u["balance"] if u else 0, lang), reply_markup=main_menu_kb(lang))

# ── Language Switch ──

@router.callback_query(F.data == "set_lang")
async def set_lang_menu(cb: CallbackQuery):
    await safe_edit(cb, t("choose_lang"), reply_markup=lang_kb())
    await cb.answer()

@router.callback_query(F.data.startswith("lang_"))
async def change_lang(cb: CallbackQuery, db: Database):
    new_lang = cb.data[5:]  # "ru" or "en"
    if new_lang not in ("ru", "en"): new_lang = "ru"
    await db.set_lang(cb.from_user.id, new_lang)
    set_user_lang(cb.from_user.id, new_lang)
    u = await db.get_user(cb.from_user.id)
    await cb.message.edit_text(
        t("lang_changed", new_lang) + "\n\n" + _main_text(u["balance"] if u else 0, new_lang),
        reply_markup=main_menu_kb(new_lang))
    await cb.answer()

@router.callback_query(F.data == "noop")
async def noop(cb: CallbackQuery):
    await cb.answer()

# ── Buy Stars ──

@router.callback_query(F.data == "buy_stars")
async def buy_stars(cb: CallbackQuery, state: FSMContext, db: Database, lang: str = "ru"):
    await state.set_state(BuyStarsStates.waiting_username)
    await state.update_data(flow="stars")
    favs = await db.get_favorites(cb.from_user.id)
    await send_menu(cb, db, "buy_stars", t("stars_enter_user", lang), reply_markup=buy_kb_with_favs("stars", favs, lang))

@router.callback_query(F.data == "stars_self")
async def stars_self(cb: CallbackQuery, state: FSMContext, db: Database, config: Config, lang: str = "ru"):
    if not cb.from_user.username:
        await cb.answer(t("err_no_username", lang), show_alert=True); return
    await _stars_set(cb, state, db, config, cb.from_user.username, lang)

@router.callback_query(F.data.startswith("stars_fav_"))
async def stars_fav(cb: CallbackQuery, state: FSMContext, db: Database, config: Config, lang: str = "ru"):
    un = cb.data[len("stars_fav_"):]
    await _stars_set(cb, state, db, config, un, lang)

@router.message(BuyStarsStates.waiting_username)
async def stars_un(msg: Message, state: FSMContext, db: Database, config: Config, lang: str = "ru"):
    u = msg.text.strip().lstrip("@")
    if not u or len(u) < 3: await msg.answer(t("err_bad_username", lang)); return
    await _stars_set(msg, state, db, config, u, lang)

async def _stars_set(target, state, db, config, username, lang="ru"):
    uid = target.from_user.id
    u = await db.get_user(uid); bal = u["balance"] if u else 0.0
    sp = config.pricing.star_price_usd; avail = int(bal / sp) if sp > 0 else 0
    await state.update_data(target_username=username); await state.set_state(BuyStarsStates.waiting_amount)
    text = (
        f"⭐ <b>{'Buy Stars' if lang == 'en' else 'Покупка Stars'}</b>\n\n"
        f"👤 {'Recipient' if lang == 'en' else 'Получатель'}: <b>@{username}</b>\n"
        f"💰 {'Balance' if lang == 'en' else 'Баланс'}: {bal_str(bal)} = <b>{avail} stars</b>\n\n"
        f"📝 {'Enter amount (min 50):' if lang == 'en' else 'Введите количество (мин. 50):'}"
    )
    await safe_edit(target, text, reply_markup=back_kb("buy_stars", lang))

@router.message(BuyStarsStates.waiting_amount)
async def stars_amt(msg: Message, state: FSMContext, db: Database, config: Config):
    try: amount = int(msg.text.strip())
    except ValueError: await msg.answer("❌ Число:"); return
    if amount < 50: await msg.answer("❌ Мин. 50:"); return
    if amount > 10_000_000: await msg.answer("❌ Макс. 10 000 000:"); return
    d = await state.get_data(); un = d["target_username"]
    pu = round(amount * config.pricing.star_price_usd, 2); pr = round(pu * get_usd_rub(), 2)
    u = await db.get_user(msg.from_user.id)
    if (u["balance"] if u else 0) < pu: await msg.answer(f"❌ Нужно: {bal_str(pu)}", reply_markup=back_kb("buy_stars")); return
    oid = await db.create_order(user_id=msg.from_user.id, order_type=OrderType.STARS, target_username=un, price_rub=pr, price_usd=pu, amount=amount)
    await state.clear()
    await msg.answer(f"⭐ <b>Подтверждение</b>\n\n📦 #{oid}\n👤 <b>@{un}</b>\n⭐ <b>{amount} Stars</b>\n💰 <b>{bal_str(pu)}</b>", reply_markup=confirm_purchase_kb(oid))

# ── Buy Premium ──

@router.callback_query(F.data == "buy_premium")
async def buy_premium(cb: CallbackQuery, state: FSMContext, db: Database, lang: str = "ru"):
    await state.set_state(BuyPremiumStates.waiting_username)
    await state.update_data(flow="premium")
    favs = await db.get_favorites(cb.from_user.id)
    await send_menu(cb, db, "buy_premium",
        t("premium_enter_user", lang),
        reply_markup=buy_kb_with_favs("premium", favs, lang))

@router.callback_query(F.data == "premium_self")
async def prem_self(cb: CallbackQuery, state: FSMContext, db: Database, config: Config, lang: str = "ru"):
    if not cb.from_user.username: await cb.answer(t("err_no_username", lang), show_alert=True); return
    await _prem_set(cb, state, db, config, cb.from_user.username, lang)

@router.callback_query(F.data.startswith("premium_fav_"))
async def prem_fav(cb: CallbackQuery, state: FSMContext, db: Database, config: Config, lang: str = "ru"):
    un = cb.data[len("premium_fav_"):]
    await _prem_set(cb, state, db, config, un, lang)

@router.message(BuyPremiumStates.waiting_username)
async def prem_un(msg: Message, state: FSMContext, db: Database, config: Config, lang: str = "ru"):
    u = msg.text.strip().lstrip("@")
    if not u or len(u) < 3: await msg.answer(t("err_bad_username", lang)); return
    await _prem_set(msg, state, db, config, u, lang)

async def _prem_set(target, state, db, config, username, lang="ru"):
    uid = target.from_user.id
    u = await db.get_user(uid); bal = u["balance"] if u else 0.0; r = get_usd_rub(); p = config.pricing
    prices = {3:(p.premium_3m_usd,round(p.premium_3m_usd*r,0)),6:(p.premium_6m_usd,round(p.premium_6m_usd*r,0)),12:(p.premium_12m_usd,round(p.premium_12m_usd*r,0))}
    await state.update_data(target_username=username)
    text = (
        f"👑 <b>{'Buy Premium' if lang == 'en' else 'Покупка Premium'}</b>\n\n"
        f"👤 {'Recipient' if lang == 'en' else 'Получатель'}: <b>@{username}</b>\n"
        f"💰 {'Balance' if lang == 'en' else 'Баланс'}: {bal_str(bal)}\n\n"
        f"📌 {'Choose duration:' if lang == 'en' else 'Выберите срок:'}"
    )
    await safe_edit(target, text, reply_markup=premium_duration_kb(prices, lang))

@router.callback_query(F.data.startswith("premium_dur_"))
async def prem_dur(cb: CallbackQuery, state: FSMContext, db: Database, config: Config, lang: str = "ru"):
    m = int(cb.data.split("_")[2]); d = await state.get_data(); un = d.get("target_username")
    if not un: await cb.answer("Начните заново" if lang == "ru" else "Start over", show_alert=True); return
    pm = {3:config.pricing.premium_3m_usd,6:config.pricing.premium_6m_usd,12:config.pricing.premium_12m_usd}
    pu = pm[m]; pr = round(pu*get_usd_rub(),2); u = await db.get_user(cb.from_user.id)
    if (u["balance"] if u else 0) < pu: await cb.answer(t("err_low_bal", lang), show_alert=True); return
    oid = await db.create_order(user_id=cb.from_user.id, order_type=OrderType.PREMIUM, target_username=un, price_rub=pr, price_usd=pu, duration_months=m)
    await state.clear()
    ml = {3:"3 мес",6:"6 мес",12:"12 мес"} if lang == "ru" else {3:"3 mo",6:"6 mo",12:"12 mo"}
    await safe_edit(cb, f"👑 <b>{'Confirmation' if lang == 'en' else 'Подтверждение'}</b>\n\n📦 #{oid}\n👤 <b>@{un}</b>\n⏳ {ml[m]}\n💰 <b>{bal_str(pu)}</b>", reply_markup=confirm_purchase_kb(oid, lang))

# ── Buy Gift ──

@router.callback_query(F.data == "buy_gift")
async def buy_gift(cb: CallbackQuery, db: Database, lang: str = "ru"):
    await cb.answer("🔜 Скоро" if lang == "ru" else "🔜 Coming soon", show_alert=True)
    return
    # ── Original logic below (uncomment when ready) ──
    kb = await _gift_kb(cb.bot)
    await send_menu(cb, db, "buy_gift",
        t("gifts_title", lang), reply_markup=kb)

@router.callback_query(F.data.startswith("gpage_"))
async def gift_page(cb: CallbackQuery):
    p = int(cb.data.split("_")[1])
    kb = await _gift_kb(cb.bot, p)
    await cb.message.edit_text(
        "🎁 Покупка подарка\n\n📌 Выберите подарок:", reply_markup=kb)
    await cb.answer()

@router.callback_query(F.data.startswith("gpick_"))
async def gift_pick(cb: CallbackQuery, state: FSMContext, db: Database, config: Config):
    gid = cb.data[len("gpick_"):]
    gifts = await fetch_gifts(cb.bot)
    gift = next((g for g in gifts if g["id"] == gid), None)
    if not gift: await cb.answer("Подарок недоступен", show_alert=True); return

    pu = round(gift["stars"] * config.pricing.star_price_usd, 2)
    limited_text = ""
    if gift["limited"] and gift["remaining"]:
        limited_text = f"\n🔥 Лимитированный! Осталось: {gift['remaining']} из {gift['total']}"

    await state.update_data(gift_id=gid, gift_emoji=gift["emoji"], gift_stars=gift["stars"], gift_usd=pu)
    await state.set_state(BuyGiftStates.waiting_username)
    favs = await db.get_favorites(cb.from_user.id)
    await cb.message.edit_text(
        f"🎁 {gift['emoji']} ({gift['stars']}⭐ ≈ {pu}$){limited_text}\n\n📝 Введите @юзернейм получателя:",
        reply_markup=buy_kb_with_favs("gift", favs))
    await cb.answer()

@router.callback_query(F.data == "gift_self")
async def gift_self(cb: CallbackQuery, state: FSMContext, db: Database, config: Config):
    if not cb.from_user.username: await cb.answer("Нет username!", show_alert=True); return
    await _gift_create_order(cb, state, db, config, cb.from_user.username, cb.from_user.id)

@router.callback_query(F.data.startswith("gift_fav_"))
async def gift_fav(cb: CallbackQuery, state: FSMContext, db: Database, config: Config):
    un = cb.data[len("gift_fav_"):]
    await _gift_create_order(cb, state, db, config, un, None)

@router.message(BuyGiftStates.waiting_username)
async def gift_un(msg: Message, state: FSMContext, db: Database, config: Config):
    un = msg.text.strip().lstrip("@")
    if not un or len(un) < 3: await msg.answer("❌ Некорректный username:"); return
    d = await state.get_data()
    pu = d.get("gift_usd", 0)
    u = await db.get_user(msg.from_user.id)
    if (u["balance"] if u else 0) < pu: await msg.answer(f"❌ Нужно: {bal_str(pu)}", reply_markup=back_kb("buy_gift")); return
    pr = round(pu * get_usd_rub(), 2)
    oid = await db.create_order(user_id=msg.from_user.id, order_type=OrderType.STARS, target_username=un, price_rub=pr, price_usd=pu, amount=d.get("gift_stars", 0))
    # Store gift_id in order for sendGift
    await db.update_order_gift_id(oid, d.get("gift_id", ""))
    await state.clear()
    await msg.answer(
        f"🎁 Подтверждение\n\n📦 #{oid}\n{d.get('gift_emoji','🎁')} {d.get('gift_stars',0)}⭐\n👤 @{un}\n💰 {bal_str(pu)}\n\nПодтвердите:",
        reply_markup=confirm_purchase_kb(oid))

async def _gift_create_order(cb, state, db, config, username, user_id_hint):
    d = await state.get_data()
    pu = d.get("gift_usd", 0)
    u = await db.get_user(cb.from_user.id)
    if (u["balance"] if u else 0) < pu: await cb.answer(f"Мало ({pu:.2f}$)", show_alert=True); return
    pr = round(pu * get_usd_rub(), 2)
    oid = await db.create_order(user_id=cb.from_user.id, order_type=OrderType.STARS, target_username=username, price_rub=pr, price_usd=pu, amount=d.get("gift_stars", 0))
    await db.update_order_gift_id(oid, d.get("gift_id", ""))
    await state.clear()
    await cb.message.edit_text(
        f"🎁 Подтверждение\n\n📦 #{oid}\n{d.get('gift_emoji','🎁')} {d.get('gift_stars',0)}⭐\n👤 @{username}\n💰 {bal_str(pu)}\n\nПодтвердите:",
        reply_markup=confirm_purchase_kb(oid))
    await cb.answer()

# ── Telegram Ads ──

@router.callback_query(F.data == "tg_ads")
async def tg_ads(cb: CallbackQuery, state: FSMContext, db: Database, lang: str = "ru"):
    u = await db.get_user(cb.from_user.id)
    await state.set_state(TgAdsStates.waiting_channel)
    await send_menu(cb, db, "tg_ads",
        "📣 Пополнение Telegram Ads\n\n"
        "Отправим Stars на ваш канал для запуска рекламы.\n"
        "После получения: настройки канала → Монетизация → Buy Ads.\n\n"
        "💡 Telegram даёт скидку ~30% на рекламу при оплате Stars!\n\n"
        f"💰 Баланс: {bal_str(u['balance'] if u else 0)}\n\n"
        "📝 Введите @юзернейм вашего канала:", reply_markup=back_kb())

@router.message(TgAdsStates.waiting_channel)
async def ads_channel(msg: Message, state: FSMContext, db: Database, config: Config):
    ch = msg.text.strip().lstrip("@")
    if not ch or len(ch) < 3: await msg.answer("❌ Некорректный юзернейм:"); return
    u = await db.get_user(msg.from_user.id); bal = u["balance"] if u else 0.0
    sp = config.pricing.star_price_usd; avail = int(bal / sp) if sp > 0 else 0
    await state.update_data(ads_channel=ch)
    await state.set_state(TgAdsStates.waiting_amount)
    await msg.answer(
        f"📣 Telegram Ads → @{ch}\n\n💰 Баланс: {bal_str(bal)} = {avail} stars\n\n"
        "📝 Введите кол-во Stars (мин. 50) или выберите:", reply_markup=tg_ads_amount_kb())

@router.callback_query(F.data.startswith("ads_amount_"))
async def ads_amt(cb: CallbackQuery, state: FSMContext, db: Database, config: Config):
    stars = int(cb.data.split("_")[2]); d = await state.get_data(); ch = d.get("ads_channel")
    if not ch: await cb.answer("Укажите канал", show_alert=True); return
    pu = round(stars * config.pricing.star_price_usd, 2); u = await db.get_user(cb.from_user.id)
    if (u["balance"] if u else 0) < pu: await cb.answer(f"Мало ({pu:.2f}$)", show_alert=True); return
    pr = round(pu * get_usd_rub(), 2)
    oid = await db.create_order(user_id=cb.from_user.id, order_type=OrderType.STARS, target_username=ch, price_rub=pr, price_usd=pu, amount=stars)
    await state.clear()
    await cb.message.edit_text(
        f"📣 Подтверждение\n\n📦 #{oid}\n📺 Канал: @{ch}\n⭐ {stars} Stars\n💰 {bal_str(pu)}\n\nПодтвердите:", reply_markup=confirm_purchase_kb(oid))
    await cb.answer()

@router.callback_query(F.data == "ads_custom")
async def ads_custom(cb: CallbackQuery, state: FSMContext):
    d = await state.get_data()
    if not d.get("ads_channel"): await cb.answer("Сначала укажите канал", show_alert=True); return
    await cb.message.edit_text("📣 Введите кол-во Stars (мин. 50):", reply_markup=back_kb("tg_ads")); await cb.answer()

@router.message(TgAdsStates.waiting_amount)
async def ads_amt_txt(msg: Message, state: FSMContext, db: Database, config: Config):
    try: stars = int(msg.text.strip())
    except ValueError: await msg.answer("❌ Введите число:"); return
    if stars < 50: await msg.answer("❌ Минимум 50:"); return
    d = await state.get_data(); ch = d.get("ads_channel")
    if not ch: await msg.answer("Ошибка, начните заново.", reply_markup=back_kb()); return
    pu = round(stars * config.pricing.star_price_usd, 2); u = await db.get_user(msg.from_user.id)
    if (u["balance"] if u else 0) < pu: await msg.answer(f"❌ Нужно: {bal_str(pu)}", reply_markup=back_kb("tg_ads")); return
    pr = round(pu * get_usd_rub(), 2)
    oid = await db.create_order(user_id=msg.from_user.id, order_type=OrderType.STARS, target_username=ch, price_rub=pr, price_usd=pu, amount=stars)
    await state.clear()
    await msg.answer(f"📣 Подтверждение\n\n📦 #{oid}\n📺 @{ch}\n⭐ {stars} Stars\n💰 {bal_str(pu)}\n\nПодтвердите:", reply_markup=confirm_purchase_kb(oid))

# ── Confirm Purchase ──

TWO_FA_THRESHOLD_USD = 50.0  # 2FA for purchases above this amount

@router.callback_query(F.data.startswith("confirm_buy_"))
async def confirm_buy(cb: CallbackQuery, db: Database, order_service: OrderService, antifraud: AntifraudService):
    oid = int(cb.data.split("_")[2]); o = await db.get_order(oid)
    if not o: await cb.answer("Не найден", show_alert=True); return
    if o["user_id"] != cb.from_user.id: await cb.answer("Чужой заказ", show_alert=True); return
    if o["status"] != "pending": await cb.answer("Заказ уже обработан", show_alert=True); return
    u = await db.get_user(cb.from_user.id); pu = o.get("price_usd") or 0
    if (u["balance"] if u else 0) < pu: await cb.answer("Мало средств!", show_alert=True); return
    if antifraud:
        af = await antifraud.check_order(cb.from_user.id, pu)
        if not af.allowed: await cb.answer(f"🛡 {af.reason}", show_alert=True); return

    # 2FA for large purchases
    if pu >= TWO_FA_THRESHOLD_USD:
        code = random.randint(100, 999)
        wrong1 = random.randint(100, 999)
        wrong2 = random.randint(100, 999)
        while wrong1 == code: wrong1 = random.randint(100, 999)
        while wrong2 == code or wrong2 == wrong1: wrong2 = random.randint(100, 999)
        buttons = [code, wrong1, wrong2]
        random.shuffle(buttons)
        await cb.message.edit_text(
            f"🔐 Подтверждение покупки на {pu:.2f}$\n\nДля безопасности нажмите кнопку с числом <b>{code}</b>:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=str(b), callback_data=f"2fa_{oid}_{code}_{b}") for b in buttons],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="back_main")],
            ]), parse_mode="HTML")
        await cb.answer(); return

    await _execute_purchase(cb, db, order_service, oid, o, pu)

@router.callback_query(F.data.startswith("2fa_"))
async def confirm_2fa(cb: CallbackQuery, db: Database, order_service: OrderService):
    parts = cb.data.split("_")  # 2fa_OID_CORRECT_PRESSED
    oid = int(parts[1]); correct = parts[2]; pressed = parts[3]
    if pressed != correct:
        await cb.answer("❌ Неверный код! Попробуйте снова.", show_alert=True)
        await cb.message.edit_text("❌ <b>Неверный код.</b> Заказ отменён.", reply_markup=main_menu_kb())
        return
    o = await db.get_order(oid)
    if not o: await cb.answer("Не найден", show_alert=True); return
    if o["user_id"] != cb.from_user.id: await cb.answer("Чужой заказ", show_alert=True); return
    if o["status"] != "pending": await cb.answer("Уже обработан", show_alert=True); return
    pu = o.get("price_usd") or 0
    await _execute_purchase(cb, db, order_service, oid, o, pu)

async def _execute_purchase(cb, db, order_service, oid, o, pu):
    ok = await db.deduct_balance(cb.from_user.id, pu)
    if not ok: await cb.answer("Мало средств!", show_alert=True); return
    await db.update_order_status(oid, OrderStatus.PAID)
    await cb.message.edit_text(f"⏳ <b>#{oid}</b> обрабатываю...")

    # Gift order → sendGift via Bot API
    if o.get("gift_id"):
        recipient_id = await resolve_user_id(cb.bot, o["target_username"])
        if not recipient_id:
            # Try our DB
            db_user = await db.get_user_by_username(o["target_username"])
            recipient_id = db_user["user_id"] if db_user else None
        if not recipient_id:
            await db.add_balance(cb.from_user.id, pu)
            await db.update_order_status(oid, OrderStatus.FAILED, error_message="Не удалось найти получателя")
            await cb.message.edit_text(f"❌ Получатель @{o['target_username']} не найден.\nСредства возвращены.", reply_markup=main_menu_kb())
            await cb.answer(); return

        res = await send_gift_to_user(cb.bot, recipient_id, o["gift_id"])
        if res["success"]:
            await db.update_order_status(oid, OrderStatus.COMPLETED)
            await db.update_user_stats(cb.from_user.id, pu)
            await cb.message.edit_text(f"✅ <b>#{oid}</b> Подарок отправлен <b>@{o['target_username']}</b>! 🎉", reply_markup=main_menu_kb())
        else:
            await db.add_balance(cb.from_user.id, pu)
            await db.update_order_status(oid, OrderStatus.FAILED, error_message=res["error"])
            await cb.message.edit_text(f"❌ {res['error']}\nСредства возвращены.", reply_markup=main_menu_kb())
    else:
        # Stars/Premium → Fragment API
        res = await order_service.process_paid_order(oid)
        if res.success: await cb.message.edit_text(f"✅ <b>#{oid} выполнен!</b> @{o['target_username']} 🎉", reply_markup=main_menu_kb())
        else: await db.add_balance(cb.from_user.id, pu); await cb.message.edit_text(f"❌ {res.error}\nВозвращено.", reply_markup=main_menu_kb())
    await cb.answer()

# ── Inline Favorites (add/delete) ──

@router.callback_query(F.data.startswith("fav_add_"))
async def fav_add(cb: CallbackQuery, state: FSMContext, lang: str = "ru"):
    flow = cb.data[len("fav_add_"):]
    await state.update_data(fav_flow=flow)
    await state.set_state(FavAddStates.waiting_username)
    text = (
        "➕ <b>Добавление в избранное</b>\n\n"
        "Отправьте @юзернейм пользователя,\n"
        "которого хотите добавить в избранное.\n\n"
        "💡 Это позволит быстро выбирать получателя\n"
        "при следующих покупках."
    ) if lang == "ru" else (
        "➕ <b>Add to Favorites</b>\n\n"
        "Send the @username of the person\n"
        "you want to add to favorites.\n\n"
        "💡 This allows quick recipient selection\n"
        "for future purchases."
    )
    await safe_edit(cb, text, reply_markup=back_kb(f"buy_{flow}", lang))

@router.message(FavAddStates.waiting_username)
async def fav_add_un(msg: Message, state: FSMContext, db: Database, lang: str = "ru"):
    un = msg.text.strip().lstrip("@")
    if not un or len(un) < 3: await msg.answer(t("err_bad_username", lang)); return
    ok = await db.add_favorite(msg.from_user.id, un)
    d = await state.get_data(); flow = d.get("fav_flow", "stars"); await state.clear()
    if ok:
        await msg.answer(f"✅ <b>@{un}</b> {'добавлен в избранное!' if lang == 'ru' else 'added to favorites!'}", reply_markup=back_kb(f"buy_{flow}", lang), parse_mode="HTML")
    else:
        await msg.answer(f"⚠️ <b>@{un}</b> {'уже в избранном.' if lang == 'ru' else 'already in favorites.'}", reply_markup=back_kb(f"buy_{flow}", lang), parse_mode="HTML")

@router.callback_query(F.data.startswith("fav_del_"))
async def fav_del_start(cb: CallbackQuery, state: FSMContext, db: Database, lang: str = "ru"):
    flow = cb.data[len("fav_del_"):]
    favs = await db.get_favorites(cb.from_user.id)
    if not favs:
        await cb.answer("Список пуст" if lang == "ru" else "List is empty", show_alert=True); return
    rows = []
    for f in favs:
        rows.append([InlineKeyboardButton(text=f"🗑 @{f['username']}", callback_data=f"favrm_{flow}_{f['username']}")])
    rows.append([InlineKeyboardButton(text=t("btn_back", lang), callback_data=f"buy_{flow}")])
    text = (
        "➖ <b>Удаление из избранного</b>\n\n"
        "Нажмите на пользователя, чтобы удалить:"
    ) if lang == "ru" else (
        "➖ <b>Remove from Favorites</b>\n\n"
        "Tap on a user to remove:"
    )
    await safe_edit(cb, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

@router.callback_query(F.data.startswith("favrm_"))
async def fav_rm(cb: CallbackQuery, db: Database, lang: str = "ru"):
    parts = cb.data.split("_", 2); flow = parts[1]; un = parts[2]
    await db.remove_favorite(cb.from_user.id, un)
    await cb.answer(f"🗑 @{un} {'удалён' if lang == 'ru' else 'removed'}")
    # Refresh list
    favs = await db.get_favorites(cb.from_user.id)
    if favs:
        rows = [[InlineKeyboardButton(text=f"🗑 @{f['username']}", callback_data=f"favrm_{flow}_{f['username']}")] for f in favs]
        rows.append([InlineKeyboardButton(text=t("btn_back", lang), callback_data=f"buy_{flow}")])
        text = ("➖ <b>Удаление из избранного</b>\n\nНажмите на пользователя:" if lang == "ru"
                else "➖ <b>Remove from Favorites</b>\n\nTap to remove:")
        await safe_edit(cb, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    else:
        text = t("stars_enter_user" if flow == "stars" else "premium_enter_user", lang)
        await safe_edit(cb, text, reply_markup=buy_kb_with_favs(flow, [], lang))

# ── Profile ──

@router.callback_query(F.data == "profile")
async def profile(cb: CallbackQuery, db: Database, lang: str = "ru"):
    u = await db.get_user(cb.from_user.id)
    if not u: await cb.answer(t("err_not_found", lang), show_alert=True); return
    has_wallet = bool(u.get("wallet"))
    await send_menu(cb, db, "profile", t("profile", lang,
        bal=bal_str(u['balance']), ref_bal=bal_str(u['referral_balance']),
        stars_count=u.get('total_stars_bought',0), stars_usd=f"{u.get('total_stars_usd',0):.2f}",
        prem_months=u.get('total_premium_months',0), prem_usd=f"{u.get('total_premium_usd',0):.2f}",
        topup=bal_str(u.get('total_topup_usd',0))), reply_markup=profile_kb(lang, has_wallet))

# ── Wallet Management ──

class WalletStates(StatesGroup):
    waiting_address = State()

@router.callback_query(F.data == "wallet_manage")
async def wallet_manage(cb: CallbackQuery, db: Database, state: FSMContext, lang: str = "ru"):
    u = await db.get_user(cb.from_user.id)
    wallet = u.get("wallet") if u else None
    if wallet:
        short = wallet[:6] + "..." + wallet[-6:]
        text = f"💎 TON Wallet\n\n📋 Адрес: <code>{wallet}</code>\n\n" + ("Кошелёк привязан." if lang == "ru" else "Wallet connected.")
        await cb.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Сменить" if lang == "ru" else "🔄 Change", callback_data="wallet_change")],
            [InlineKeyboardButton(text="🗑 Отвязать" if lang == "ru" else "🗑 Disconnect", callback_data="wallet_remove")],
            [InlineKeyboardButton(text=t("btn_back", lang), callback_data="profile")],
        ]), parse_mode="HTML")
    else:
        text = ("💎 TON Wallet\n\n"
            + ("Подключите TON-кошелёк для быстрого пополнения.\n\n"
               "🔜 Интеграция с TON Connect уже скоро!\n"
               "Пока можно привязать адрес вручную.\n\n"
               "📝 Отправьте адрес вашего TON-кошелька:" if lang == "ru"
            else "Connect your TON wallet for quick top-ups.\n\n"
               "🔜 TON Connect integration coming soon!\n"
               "For now, you can link your address manually.\n\n"
               "📝 Send your TON wallet address:"))
        await state.set_state(WalletStates.waiting_address)
        await cb.message.edit_text(text, reply_markup=back_kb("profile", lang), parse_mode="HTML")
    await cb.answer()

@router.callback_query(F.data == "wallet_change")
async def wallet_change(cb: CallbackQuery, state: FSMContext, lang: str = "ru"):
    await state.set_state(WalletStates.waiting_address)
    text = "📝 " + ("Отправьте новый адрес TON-кошелька:" if lang == "ru" else "Send new TON wallet address:")
    await cb.message.edit_text(text, reply_markup=back_kb("wallet_manage", lang))
    await cb.answer()

@router.callback_query(F.data == "wallet_remove")
async def wallet_remove(cb: CallbackQuery, db: Database, lang: str = "ru"):
    await db.set_wallet(cb.from_user.id, None)
    msg = "✅ Кошелёк отвязан." if lang == "ru" else "✅ Wallet disconnected."
    await cb.answer(msg, show_alert=True)
    u = await db.get_user(cb.from_user.id)
    await send_menu(cb, db, "profile", t("profile", lang,
        bal=bal_str(u['balance']), ref_bal=bal_str(u['referral_balance']),
        stars_count=u.get('total_stars_bought',0), stars_usd=f"{u.get('total_stars_usd',0):.2f}",
        prem_months=u.get('total_premium_months',0), prem_usd=f"{u.get('total_premium_usd',0):.2f}",
        topup=bal_str(u.get('total_topup_usd',0))), reply_markup=profile_kb(lang, False))

@router.message(WalletStates.waiting_address)
async def wallet_save(msg: Message, state: FSMContext, db: Database, lang: str = "ru"):
    addr = msg.text.strip()
    # Basic TON address validation (48 chars base64 or UQ/EQ prefix)
    if len(addr) < 40 or not any(addr.startswith(p) for p in ("UQ", "EQ", "kQ", "0Q", "-1:", "0:")):
        await msg.answer("❌ " + ("Некорректный TON-адрес. Пример: UQxxx..." if lang == "ru" else "Invalid TON address. Example: UQxxx..."))
        return
    await db.set_wallet(msg.from_user.id, addr)
    await state.clear()
    await msg.answer("✅ " + ("Кошелёк привязан!" if lang == "ru" else "Wallet connected!") + f"\n\n<code>{addr}</code>",
        reply_markup=main_menu_kb(lang), parse_mode="HTML")

@router.callback_query(F.data == "history")
async def history(cb: CallbackQuery, db: Database, lang: str = "ru"):
    await send_menu(cb, db, "history", t("history_title", lang), reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("btn_orders", lang), callback_data="hist_orders")],
        [InlineKeyboardButton(text=t("btn_deposits", lang), callback_data="hist_deposits")],
        [InlineKeyboardButton(text=t("btn_back", lang), callback_data="profile")]]))

@router.callback_query(F.data == "hist_orders")
async def hist_orders(cb: CallbackQuery, db: Database, lang: str = "ru"):
    orders = await db.get_user_orders(cb.from_user.id, 10)
    if not orders: await cb.message.edit_text(t("empty_orders", lang), reply_markup=back_kb("history", lang)); await cb.answer(); return
    se={"pending":"🕐","paid":"💰","processing":"⏳","completed":"✅","failed":"❌","refunded":"↩️","cancelled":"🚫"}
    lines=["🛒 Заказы:\n"]+[f"{se.get(o['status'],'❓')} #{o['id']}|{'⭐'+str(o['amount']) if o['order_type']=='stars' else '👑'+str(o['duration_months'])+'м'}→@{o['target_username']}|{o.get('price_usd',0):.2f}$" for o in orders]
    await cb.message.edit_text("\n".join(lines), reply_markup=back_kb("history")); await cb.answer()

@router.callback_query(F.data == "hist_deposits")
async def hist_deps(cb: CallbackQuery, db: Database):
    deps = await db.get_user_deposits(cb.from_user.id, 10)
    if not deps: await cb.message.edit_text("💳 Пусто.", reply_markup=back_kb("history")); await cb.answer(); return
    lines=["💳 Пополнения:\n"]+[f"{'✅' if d['status']=='completed' else '🕐'} #{d['id']}|{d['amount_usd']:.2f}$|{d['method']}" for d in deps]
    await cb.message.edit_text("\n".join(lines), reply_markup=back_kb("history")); await cb.answer()

# ── Top Up / Calc ──

@router.callback_query(F.data == "topup")
async def topup(cb: CallbackQuery, db: Database, lang: str = "ru"):
    u = await db.get_user(cb.from_user.id)
    await send_menu(cb, db, "topup", t("topup_menu", lang, bal=bal_str(u["balance"] if u else 0)), reply_markup=topup_kb(lang))

class TopupStates(StatesGroup):
    waiting_amount_yoomoney = State()
    waiting_amount_crypto = State()
    waiting_amount_ton = State()

@router.callback_query(F.data == "topup_ton")
async def topup_ton(cb: CallbackQuery, state: FSMContext, config: Config, lang: str = "ru"):
    if not config.ton_monitor_wallet:
        await cb.answer("TON not configured" if lang == "en" else "TON не настроен", show_alert=True); return
    await state.set_state(TopupStates.waiting_amount_ton)
    text = ("💎 Top Up via TON\n\nDirect transfer to our wallet.\nMinimum: {min} USD\n\n📝 Enter amount in USD:" if lang == "en" else
            "💎 Пополнение через TON\n\nПрямой перевод на кошелёк.\nМинимум: {min} USD\n\n📝 Введите сумму в USD:")
    await cb.message.edit_text(text.format(min=config.payment.min_topup_usd), reply_markup=back_kb("topup", lang))
    await cb.answer()

@router.message(TopupStates.waiting_amount_ton)
async def topup_ton_amount(msg: Message, state: FSMContext, db: Database, config: Config, lang: str = "ru"):
    try: amt = float(msg.text.strip())
    except ValueError: await msg.answer(t("err_number", lang)); return
    if amt < config.payment.min_topup_usd: await msg.answer(f"❌ Min {config.payment.min_topup_usd} USD"); return
    from services.rates import get_ton_usd
    ton_rate = get_ton_usd()
    ton_amount = round(amt / ton_rate, 4) if ton_rate > 0 else 0
    dep_id = await db.create_deposit(msg.from_user.id, amt, "ton")
    memo = f"dep_{dep_id}"
    await state.clear()

    from services.tonconnect import TonConnectManager
    tc = TonConnectManager(config.ton_monitor_wallet, config.toncenter_api_key)
    pay_link = tc.get_tonkeeper_link(ton_amount, memo)
    ton_link = tc.get_payment_link(ton_amount, memo)

    paid_text = "Paid" if lang == "en" else "Я оплатил"
    check_text = "Check" if lang == "en" else "Проверить"
    await msg.answer(
        f"💎 {'Top-up' if lang=='en' else 'Пополнение'} #{dep_id}\n\n"
        f"💰 {amt:.2f} USD ≈ {ton_amount} TON\n\n"
        f"{'Send' if lang=='en' else 'Отправьте'} <b>{ton_amount} TON</b>\n"
        f"{'Wallet' if lang=='en' else 'Кошелёк'}: <code>{config.ton_monitor_wallet}</code>\n"
        f"Memo: <code>{memo}</code>\n\n"
        f"{'Or use the button below' if lang=='en' else 'Или нажмите кнопку'}:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💎 Tonkeeper", url=pay_link)],
            [InlineKeyboardButton(text=f"🔄 {check_text}", callback_data=f"dep_check_ton_{dep_id}_{ton_amount}")],
            [InlineKeyboardButton(text=t("btn_cancel", lang), callback_data=f"dep_cancel_{dep_id}")],
        ]), parse_mode="HTML")

@router.callback_query(F.data == "topup_yoomoney")
async def topup_yoomoney(cb: CallbackQuery, state: FSMContext, config: Config, lang: str = "ru"):
    # Temporarily disabled in UI — code remains intact
    await cb.answer("🔜 Скоро" if lang == "ru" else "🔜 Coming soon", show_alert=True)
    return
    # ── Original logic below (uncomment when ready) ──
    if not config.payment.yoomoney_wallet:
        await cb.answer("ЮMoney не настроен", show_alert=True); return
    await state.set_state(TopupStates.waiting_amount_yoomoney)
    await cb.message.edit_text(
        f"💳 Пополнение через ЮMoney\n\n"
        f"Оплата по СБП или банковской картой.\n"
        f"Минимум: {config.payment.min_topup_usd} USD\n\n"
        f"📝 Введите сумму в USD:",
        reply_markup=back_kb("topup"))
    await cb.answer()

@router.message(TopupStates.waiting_amount_yoomoney)
async def topup_yoomoney_amount(msg: Message, state: FSMContext, db: Database, config: Config):
    try: amt = float(msg.text.strip())
    except ValueError: await msg.answer("❌ Введите число:"); return
    if amt < config.payment.min_topup_usd: await msg.answer(f"❌ Минимум {config.payment.min_topup_usd} USD"); return
    rub = round(amt * get_usd_rub(), 0)
    dep_id = await db.create_deposit(msg.from_user.id, amt, "yoomoney")
    await state.clear()

    from services.yoomoney import create_payment_url
    pay_url = create_payment_url(config.payment.yoomoney_wallet, rub, dep_id)

    await msg.answer(
        f"💳 Пополнение #{dep_id}\n\n"
        f"💰 Сумма: {amt:.2f} USD (~{rub:.0f} ₽)\n\n"
        "Нажмите кнопку для оплаты.\n"
        "Баланс зачислится автоматически после оплаты.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить", url=pay_url)],
            [InlineKeyboardButton(text="🔄 Проверить", callback_data=f"dep_check_ym_{dep_id}")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data=f"dep_cancel_{dep_id}")],
        ]), parse_mode="HTML")

@router.callback_query(F.data == "topup_crypto")
async def topup_crypto(cb: CallbackQuery, state: FSMContext, config: Config):
    await state.set_state(TopupStates.waiting_amount_crypto)
    await cb.message.edit_text(
        f"💎 Пополнение через CryptoBot\n\nОплата любой криптовалютой.\nМинимум: {config.payment.min_topup_usd} USD\n\n📝 Введите сумму в USD:",
        reply_markup=back_kb("topup"))
    await cb.answer()

@router.message(TopupStates.waiting_amount_crypto)
async def topup_crypto_amount(msg: Message, state: FSMContext, db: Database, config: Config, crypto):
    try: amt = float(msg.text.strip())
    except ValueError: await msg.answer("❌ Введите число:"); return
    if amt < config.payment.min_topup_usd: await msg.answer(f"❌ Минимум {config.payment.min_topup_usd} USD"); return
    if not crypto:
        await msg.answer("❌ CryptoBot не подключен.", reply_markup=back_kb("topup")); return
    dep_id = await db.create_deposit(msg.from_user.id, amt, "crypto")
    invoice = await crypto.create_invoice_usd(amt, dep_id, f"Пополнение {amt:.2f} USD")
    if not invoice:
        await msg.answer("❌ Не удалось создать счёт.", reply_markup=back_kb("topup")); return
    await db.db.execute("UPDATE deposits SET payment_id = ? WHERE id = ?", (str(invoice.invoice_id), dep_id))
    await db.db.commit()
    await state.clear()
    await msg.answer(
        f"💎 Пополнение #{dep_id}\n\n💰 {amt:.2f} USD\n\nОплата подтвердится автоматически.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💎 Оплатить", url=invoice.bot_invoice_url)],
            [InlineKeyboardButton(text="🔄 Проверить", callback_data=f"dep_check_crypto_{dep_id}")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data=f"dep_cancel_{dep_id}")],
        ]))

# ── Deposit callbacks ──

@router.callback_query(F.data.startswith("dep_check_ym_"))
async def dep_check_ym(cb: CallbackQuery, db: Database):
    dep_id = int(cb.data.split("_")[3])
    dep = await db.get_deposit_by_id(dep_id)
    if not dep or dep["user_id"] != cb.from_user.id: await cb.answer("Не найден", show_alert=True); return
    if dep["status"] == "completed": await cb.answer("✅ Уже зачислено!", show_alert=True); return
    await cb.answer("⏳ Оплата ещё не поступила. Она зачислится автоматически.", show_alert=True)

@router.callback_query(F.data.startswith("dep_check_crypto_"))
async def dep_check_crypto(cb: CallbackQuery, db: Database, crypto):
    dep_id = int(cb.data.split("_")[3])
    dep = await db.get_deposit_by_id(dep_id)
    if not dep or dep["user_id"] != cb.from_user.id: await cb.answer("Не найден", show_alert=True); return
    if dep["status"] == "completed": await cb.answer("✅ Уже зачислено!", show_alert=True); return
    if not crypto or not dep.get("payment_id"): await cb.answer("Проверка невозможна", show_alert=True); return
    status = await crypto.check_invoice(int(dep["payment_id"]))
    if status == "paid":
        await db.complete_deposit(dep_id)
        await cb.message.edit_text(f"✅ Пополнение #{dep_id} на {dep['amount_usd']:.2f} USD зачислено!", reply_markup=main_menu_kb())
    elif status == "expired":
        await db.db.execute("UPDATE deposits SET status = 'expired' WHERE id = ?", (dep_id,)); await db.db.commit()
        await cb.message.edit_text(f"❌ Счёт истёк.", reply_markup=back_kb("topup"))
    else:
        await cb.answer("⏳ Оплата ещё не получена", show_alert=True)

@router.callback_query(F.data.startswith("dep_check_ton_"))
async def dep_check_ton(cb: CallbackQuery, db: Database, config: Config, lang: str = "ru"):
    # dep_check_ton_ID_AMOUNT → parts: ['dep','check','ton','ID','AMOUNT']
    parts = cb.data.split("_")
    dep_id = int(parts[3])
    expected_ton = float(parts[4])
    dep = await db.get_deposit_by_id(dep_id)
    if not dep or dep["user_id"] != cb.from_user.id: await cb.answer(t("err_not_found", lang), show_alert=True); return
    if dep["status"] == "completed": await cb.answer(t("dep_already", lang), show_alert=True); return

    from services.tonconnect import TonConnectManager
    tc = TonConnectManager(config.ton_monitor_wallet, config.toncenter_api_key)
    result = await tc.verify_payment(f"dep_{dep_id}", expected_ton)

    if result:
        await db.complete_deposit(dep_id)
        await cb.message.edit_text(
            t("bal_credited", lang, amt=f"{dep['amount_usd']:.2f}") + f"\n💎 {result['amount_ton']:.4f} TON",
            reply_markup=main_menu_kb(lang))
    else:
        await cb.answer(t("dep_pending", lang), show_alert=True)

@router.callback_query(F.data.startswith("dep_cancel_"))
async def dep_cancel(cb: CallbackQuery, db: Database):
    dep_id = int(cb.data.split("_")[2])
    dep = await db.get_deposit_by_id(dep_id)
    if not dep or dep["user_id"] != cb.from_user.id: await cb.answer("Не найден", show_alert=True); return
    if dep["status"] != "pending": await cb.answer("Нельзя отменить", show_alert=True); return
    await db.db.execute("UPDATE deposits SET status = 'cancelled' WHERE id = ?", (dep_id,))
    await db.db.commit()
    await cb.message.edit_text(f"❌ Пополнение #{dep_id} отменено.", reply_markup=back_kb("topup"))
    await cb.answer()

@router.callback_query(F.data == "calculator")
async def calc(cb: CallbackQuery, state: FSMContext, db: Database, lang: str = "ru"):
    await state.set_state(CalculatorStates.waiting_amount)
    await send_menu(cb, db, "calculator", t("calc_enter", lang), reply_markup=back_kb())

@router.message(CalculatorStates.waiting_amount)
async def calc_res(msg: Message, state: FSMContext, config: Config):
    try: n=int(msg.text.strip())
    except ValueError: await msg.answer("❌ Число:"); return
    if n<1: await msg.answer("❌ >0:"); return
    await state.clear(); sp=config.pricing.star_price_usd; t=round(n*sp,2)
    await msg.answer(f"🔢 Результат\n\n⭐ {n} stars\n💵 1шт: {sp:.4f}$\n💰 Итого: {bal_str(t)}", reply_markup=main_menu_kb())
