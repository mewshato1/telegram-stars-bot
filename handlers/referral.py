import logging
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from database.db import Database
from config.settings import Config
from services.rates import get_usd_rub, bal_str
from handlers.keyboards import referral_kb, back_kb
from handlers.menu_helper import safe_edit

logger = logging.getLogger(__name__)
router = Router()


class WithdrawStates(StatesGroup):
    waiting_amount = State()


@router.callback_query(F.data == "referral")
async def referral_menu(cb: CallbackQuery, db: Database, config: Config, lang: str = "ru"):
    uid = cb.from_user.id
    user = await db.get_user(uid)
    stats = await db.get_referral_stats(uid)
    rate = get_usd_rub()
    ref_bal = stats["balance"]

    bot_info = await cb.bot.get_me()
    link = f"https://t.me/{bot_info.username}?start=ref_{uid}"

    r = config.referral
    if lang == "en":
        text = (
            "👥 <b>Referral System</b>\n\n"
            f"🔗 Your referral link:\n<code>{link}</code>\n\n"
            f"• Level 1: <b>{r.lvl1_percent:.0f}%</b> of service profit\n"
            f"• Level 2: <b>{r.lvl2_percent:.0f}%</b> of service profit\n"
            f"• Level 3: <b>{r.lvl3_percent:.0f}%</b> of service profit\n\n"
            f"Invite users and earn up to "
            f"<b>{r.lvl1_percent + r.lvl2_percent + r.lvl3_percent:.0f}%</b> from their purchases!\n\n"
            f"Min. withdrawal: <b>10 USD</b>\n\n"
            f"💰 Referral balance: <b>{bal_str(ref_bal, rate)}</b>\n"
            f"👥 Referrals: <b>{stats['total']}</b>\n"
            f"    🔹 Level 1: {stats['lvl1']}\n"
            f"    🔸 Level 2: {stats['lvl2']}\n"
            f"    🔻 Level 3: {stats['lvl3']}"
        )
    else:
        text = (
            "👥 <b>Реферальная система</b>\n\n"
            f"🔗 Ваша реферальная ссылка:\n<code>{link}</code>\n\n"
            f"• 1 уровень: <b>{r.lvl1_percent:.0f}%</b> от прибыли сервиса\n"
            f"• 2 уровень: <b>{r.lvl2_percent:.0f}%</b> от прибыли сервиса\n"
            f"• 3 уровень: <b>{r.lvl3_percent:.0f}%</b> от прибыли сервиса\n\n"
            "Приглашайте пользователей и получайте до "
            f"<b>{r.lvl1_percent + r.lvl2_percent + r.lvl3_percent:.0f}%</b> от прибыли "
            "сервиса с покупок приглашенных!\n\n"
            "Вывод: криптовалютой или на карту. Мин. вывод: <b>10 USD</b>.\n\n"
            f"💰 Реферальный баланс: <b>{bal_str(ref_bal, rate)}</b>\n"
            f"👥 Рефералы: <b>{stats['total']}</b>\n"
            f"    🔹 1 уровень: {stats['lvl1']}\n"
            f"    🔸 2 уровень: {stats['lvl2']}\n"
            f"    🔻 3 уровень: {stats['lvl3']}"
        )
    await safe_edit(cb, text, reply_markup=referral_kb(lang))


# ── Referral List ──

def _ref_list_kb(level: int, page: int, total: int, per_page: int = 10) -> InlineKeyboardMarkup:
    buttons = []
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"refpage_{level}_{page - 1}"))
    if (page + 1) * per_page < total:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"refpage_{level}_{page + 1}"))
    if nav:
        buttons.append(nav)

    lvl_btns = []
    for lv in (1, 2, 3):
        t = f"{'✅ ' if lv == level else ''}Ур. {lv}"
        lvl_btns.append(InlineKeyboardButton(text=t, callback_data=f"refpage_{lv}_0"))
    buttons.append(lvl_btns)
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="referral")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.callback_query(F.data == "ref_list")
async def ref_list(cb: CallbackQuery, db: Database):
    await _show_ref_page(cb, db, level=1, page=0)


@router.callback_query(F.data.startswith("refpage_"))
async def ref_page(cb: CallbackQuery, db: Database):
    parts = cb.data.split("_")
    level, page = int(parts[1]), int(parts[2])
    await _show_ref_page(cb, db, level, page)


async def _show_ref_page(cb: CallbackQuery, db: Database, level: int, page: int):
    per_page = 10
    items, total = await db.get_referrals_page(cb.from_user.id, level, page * per_page, per_page)

    lvl_name = {1: "1 уровень", 2: "2 уровень", 3: "3 уровень"}
    lines = [f"📋 Список рефералов — {lvl_name[level]} ({total} чел.)\n"]

    if not items:
        lines.append("Пусто")
    else:
        for i, u in enumerate(items, start=page * per_page + 1):
            name = u.get("first_name") or "—"
            un = f"@{u['username']}" if u.get("username") else "no username"
            lines.append(f"{i}. {name} ({un})")

    await safe_edit(cb, "\n".join(lines), reply_markup=_ref_list_kb(level, page, total, per_page))


# ── Withdraw ──

@router.callback_query(F.data == "ref_withdraw")
async def ref_withdraw_start(cb: CallbackQuery, db: Database, state: FSMContext, lang: str = "ru"):
    user = await db.get_user(cb.from_user.id)
    ref_bal = user["referral_balance"] if user else 0.0

    if ref_bal < 10.0:
        txt = f"Мин. вывод 10 USD. Баланс: {ref_bal:.2f} USD" if lang == "ru" else f"Min. withdrawal 10 USD. Balance: {ref_bal:.2f} USD"
        await cb.answer(txt, show_alert=True)
        return

    rate = get_usd_rub()
    await state.set_state(WithdrawStates.waiting_amount)

    all_btn = f"Вывести всё ({ref_bal:.2f} USD)" if lang == "ru" else f"Withdraw all ({ref_bal:.2f} USD)"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=all_btn, callback_data="ref_wd_all")],
        [InlineKeyboardButton(text=back_kb("referral", lang).inline_keyboard[0][0].text, callback_data="referral")],
    ])
    text = (
        f"💰 <b>{'Withdrawal' if lang == 'en' else 'Вывод реферального баланса'}</b>\n\n"
        f"{'Available' if lang == 'en' else 'Доступно'}: <b>{bal_str(ref_bal, rate)}</b>\n\n"
        f"{'Enter amount in USD (min 10):' if lang == 'en' else 'Введите сумму в USD (мин. 10):'}\n"
        f"{'or press the button below:' if lang == 'en' else 'или нажмите кнопку:'}"
    )
    await safe_edit(cb, text, reply_markup=kb)


@router.callback_query(F.data == "ref_wd_all")
async def ref_wd_all(cb: CallbackQuery, db: Database, state: FSMContext, lang: str = "ru"):
    await state.clear()
    user = await db.get_user(cb.from_user.id)
    ref_bal = user["referral_balance"] if user else 0.0
    if ref_bal < 10:
        await cb.answer("Недостаточно" if lang == "ru" else "Insufficient", show_alert=True)
        return
    ok = await db.withdraw_referral(cb.from_user.id, ref_bal)
    if ok:
        text = (
            f"✅ <b>{'Withdrawal request created' if lang == 'en' else 'Заявка на вывод создана'}</b>\n\n"
            f"💰 <b>{ref_bal:.2f} USD</b>\n\n"
            f"{'Admin will process it shortly.' if lang == 'en' else 'Администратор обработает в ближайшее время.'}"
        )
        await safe_edit(cb, text, reply_markup=back_kb("referral", lang))
    else:
        await safe_edit(cb, "❌ " + ("Withdrawal error." if lang == "en" else "Ошибка вывода."), reply_markup=back_kb("referral", lang))


@router.message(WithdrawStates.waiting_amount)
async def ref_wd_amount(msg: Message, state: FSMContext, db: Database):
    try:
        amount = float(msg.text.strip())
    except ValueError:
        await msg.answer("❌ Введите число:")
        return
    if amount < 10:
        await msg.answer("❌ Минимум 10 USD:")
        return

    user = await db.get_user(msg.from_user.id)
    if (user["referral_balance"] if user else 0) < amount:
        await msg.answer("❌ Недостаточно средств на реферальном балансе:")
        return

    await state.clear()
    ok = await db.withdraw_referral(msg.from_user.id, amount)
    if ok:
        await msg.answer(
            f"✅ Заявка на вывод {amount:.2f} USD создана.\nАдминистратор обработает её в ближайшее время.",
            reply_markup=back_kb("referral"),
        )
    else:
        await msg.answer("❌ Ошибка вывода.", reply_markup=back_kb("referral"))
