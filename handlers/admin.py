import logging
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from config.settings import Config
from database.db import Database, OrderStatus
from services.orders import OrderService
from services.fragment import FragmentService
from services.rates import get_rates, bal_str
from handlers.menu_helper import MENU_SCREENS, set_photo, del_photo

logger = logging.getLogger(__name__)
router = Router()


class AdminPhotoStates(StatesGroup):
    waiting_photo = State()


class BroadcastStates(StatesGroup):
    waiting_content = State()
    confirm = State()


def _is_admin(user_id: int, config: Config) -> bool:
    return user_id in config.admin_ids


def admin_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm_stats")],
        [InlineKeyboardButton(text="🕐 Ожидающие заказы", callback_data="adm_pending")],
        [InlineKeyboardButton(text="💎 Баланс кошелька", callback_data="adm_wallet")],
        [InlineKeyboardButton(text="💱 Курсы валют", callback_data="adm_rates")],
        [InlineKeyboardButton(text="💰 Заявки на вывод", callback_data="adm_withdrawals")],
        [InlineKeyboardButton(text="🖼 Фото меню", callback_data="adm_photos")],
        [InlineKeyboardButton(text="📢 Рассылка", callback_data="adm_broadcast")],
        [InlineKeyboardButton(text="🛡 Антифрод лог", callback_data="adm_antifraud")],
        [InlineKeyboardButton(text="🗄 Бэкап БД", callback_data="adm_backup")],
        [InlineKeyboardButton(text="🍪 Обновить cookies", callback_data="adm_cookies")],
        [InlineKeyboardButton(text="🌐 Веб-дашборд", callback_data="adm_dashboard")],
        [InlineKeyboardButton(text="🔌 REST API", callback_data="adm_rest_api")],
    ])


# ── /admin ──

@router.message(Command("admin"))
async def cmd_admin(msg: Message, config: Config):
    if not _is_admin(msg.from_user.id, config):
        return
    await msg.answer("🔧 Админ-панель", reply_markup=admin_menu_kb())


@router.callback_query(F.data == "adm_back")
async def adm_back(cb: CallbackQuery, config: Config, state: FSMContext):
    if not _is_admin(cb.from_user.id, config):
        return
    await state.clear()
    await cb.message.edit_text("🔧 Админ-панель", reply_markup=admin_menu_kb())
    await cb.answer()


def _adm_back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад", callback_data="adm_back")]
    ])


# ── Stats ──

@router.callback_query(F.data == "adm_stats")
async def adm_stats(cb: CallbackQuery, db: Database, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    s = await db.get_stats()
    rates = get_rates()

    text = (
        "📊 Статистика бота\n\n"
        f"👤 Пользователей: {s['total_users']}\n"
        f"👥 Из них по рефералам: {s['referred_users']}\n"
        f"✅ Выполнено заказов: {s['completed_orders']}\n"
        f"💰 Выручка: {s['total_revenue']:.2f} ₽\n"
        f"🕐 Ожидают: {s['pending_orders']}"
    )
    await cb.message.edit_text(text, reply_markup=_adm_back_kb())
    await cb.answer()


# ── Pending Orders ──

@router.callback_query(F.data == "adm_pending")
async def adm_pending(cb: CallbackQuery, db: Database, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    orders = await db.get_pending_orders()
    if not orders:
        await cb.message.edit_text("✨ Нет ожидающих заказов", reply_markup=_adm_back_kb())
        await cb.answer()
        return

    lines = ["🕐 Ожидающие заказы:\n"]
    for o in orders:
        item = f"⭐{o['amount']}" if o["order_type"] == "stars" else f"👑{o['duration_months']}м"
        lines.append(f"#{o['id']} | {item} → @{o['target_username']} | {o.get('price_usd',0):.2f}$ | {o['status']}")

    # Add force-process buttons for paid orders
    buttons = []
    for o in orders:
        if o["status"] == "paid":
            buttons.append([InlineKeyboardButton(
                text=f"▶️ Обработать #{o['id']}", callback_data=f"adm_process_{o['id']}",
            )])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="adm_back")])

    await cb.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await cb.answer()


@router.callback_query(F.data.startswith("adm_process_"))
async def adm_process(cb: CallbackQuery, db: Database, order_service: OrderService, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    oid = int(cb.data.split("_")[2])
    await cb.message.edit_text(f"⏳ Обработка #{oid}...")

    result = await order_service.process_paid_order(oid)
    order = await db.get_order(oid)

    if result.success:
        await cb.message.edit_text(
            f"✅ #{oid} выполнен!\nTX: <code>{result.transaction_id}</code>",
            reply_markup=_adm_back_kb(), parse_mode="HTML",
        )
        try:
            await cb.bot.send_message(order["user_id"], f"✅ Заказ #{oid} выполнен! 🎉")
        except Exception:
            pass
    else:
        await cb.message.edit_text(
            f"❌ #{oid} ошибка: {result.error}", reply_markup=_adm_back_kb(),
        )
    await cb.answer()


# ── Wallet Balance ──

@router.callback_query(F.data == "adm_wallet")
async def adm_wallet(cb: CallbackQuery, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return

    lines = ["💎 <b>Баланс кошельков</b>\n"]
    rates = get_rates()

    # Fragment wallet balance
    has_seed = bool(config.fragment.seed)
    has_cookies = bool(config.fragment.cookies)
    has_hash = bool(config.fragment.hash)

    if not has_seed:
        lines.append("🔷 Fragment: ⚠️ FRAGMENT_SEED не задан")
    else:
        fragment = FragmentService(
            config.fragment.api_url, config.fragment.cookies,
            config.fragment.seed, config.fragment.hash,
            proxy=config.bot.proxy,
        )
        try:
            balance = await fragment.get_balance()
        except Exception as e:
            balance = None
            lines.append(f"🔷 Fragment: ❌ ошибка: {str(e)[:80]}")
        finally:
            await fragment.close()

        if balance is not None:
            usd_val = round(balance * rates["ton_usd"], 2)
            lines.append(f"🔷 Fragment: <b>{balance:.4f} TON</b> (~{usd_val:.2f}$)")
        elif "❌ ошибка" not in "\n".join(lines):
            lines.append(f"🔷 Fragment: ❌ API недоступен")
            lines.append(f"    📡 URL: {config.fragment.api_url}")

    lines.append(f"\n🍪 Cookies: {'✅' if has_cookies else '❌'}")
    lines.append(f"🔑 Seed: {'✅' if has_seed else '❌'}")
    lines.append(f"#️⃣ Hash: {'✅' if has_hash else '❌'}")

    # TON monitor wallet (if different or same)
    if config.ton_monitor_wallet:
        from services.ton_monitor import get_cached_balance, get_ton_balance
        cached, ts = get_cached_balance()
        if cached is not None:
            import time as _time
            ago = int(_time.time() - ts) if ts else 0
            usd_mon = round(cached * rates["ton_usd"], 2)
            status = "🟢" if cached >= config.ton_monitor_min else "🔴"
            lines.append(
                f"\n{status} Мониторинг: {cached:.4f} TON (~{usd_mon:.2f}$)"
                f"\n📉 Порог: {config.ton_monitor_min} TON"
                f"\n🕐 Обновлено: {ago}с назад"
            )
        else:
            # First fetch
            live = await get_ton_balance(config.ton_monitor_wallet, config.toncenter_api_key)
            if live is not None:
                usd_live = round(live * rates["ton_usd"], 2)
                status = "🟢" if live >= config.ton_monitor_min else "🔴"
                lines.append(f"\n{status} Мониторинг: {live:.4f} TON (~{usd_live:.2f}$)\n📉 Порог: {config.ton_monitor_min} TON")
            else:
                lines.append("\n⚠️ Мониторинг: не удалось получить баланс")
    else:
        lines.append("\n⚠️ TON_MONITOR_WALLET не задан")

    await cb.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="adm_wallet")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="adm_back")],
    ]), parse_mode="HTML")
    await cb.answer()


# ── Exchange Rates ──

@router.callback_query(F.data == "adm_rates")
async def adm_rates(cb: CallbackQuery, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    rates = get_rates()
    text = (
        "💱 Текущие курсы\n\n"
        f"USD/RUB: {rates['usd_rub']:.2f}\n"
        f"TON/USD: {rates['ton_usd']:.4f}\n"
        f"TON/RUB: {rates['ton_rub']:.2f}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="adm_rates")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="adm_back")],
    ])
    await cb.message.edit_text(text, reply_markup=kb)
    await cb.answer()


# ── Withdrawal Requests ──

@router.callback_query(F.data == "adm_withdrawals")
async def adm_withdrawals(cb: CallbackQuery, db: Database, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    cursor = await db.db.execute(
        "SELECT w.*, u.username FROM referral_withdrawals w JOIN users u ON w.user_id = u.user_id WHERE w.status = 'pending' ORDER BY w.created_at"
    )
    rows = [dict(r) for r in await cursor.fetchall()]

    if not rows:
        await cb.message.edit_text("✨ Нет заявок на вывод", reply_markup=_adm_back_kb())
        await cb.answer()
        return

    lines = ["💰 Заявки на вывод:\n"]
    buttons = []
    for r in rows:
        un = f"@{r['username']}" if r.get("username") else f"ID:{r['user_id']}"
        lines.append(f"#{r['id']} | {un} | {r['amount']:.2f} USD")
        buttons.append([
            InlineKeyboardButton(text=f"✅ #{r['id']}", callback_data=f"adm_wd_ok_{r['id']}"),
            InlineKeyboardButton(text=f"❌ #{r['id']}", callback_data=f"adm_wd_no_{r['id']}"),
        ])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="adm_back")])

    await cb.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await cb.answer()


@router.callback_query(F.data.startswith("adm_wd_ok_"))
async def adm_wd_approve(cb: CallbackQuery, db: Database, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    wid = int(cb.data.split("_")[3])
    await db.db.execute("UPDATE referral_withdrawals SET status = 'completed' WHERE id = ?", (wid,))
    await db.db.commit()
    await cb.answer(f"✅ Заявка #{wid} одобрена")
    await adm_withdrawals(cb, db, config)


@router.callback_query(F.data.startswith("adm_wd_no_"))
async def adm_wd_reject(cb: CallbackQuery, db: Database, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    wid = int(cb.data.split("_")[3])
    # Return balance
    cursor = await db.db.execute("SELECT user_id, amount FROM referral_withdrawals WHERE id = ?", (wid,))
    row = await cursor.fetchone()
    if row:
        await db.db.execute(
            "UPDATE users SET referral_balance = referral_balance + ? WHERE user_id = ?",
            (row["amount"], row["user_id"]),
        )
        await db.db.execute("UPDATE referral_withdrawals SET status = 'rejected' WHERE id = ?", (wid,))
        await db.db.commit()
    await cb.answer(f"❌ Заявка #{wid} отклонена, средства возвращены")
    await adm_withdrawals(cb, db, config)


# ── Broadcast (placeholder) ──


# ── Admin Deposit Confirmation ──

@router.callback_query(F.data.startswith("adm_dep_ok_"))
async def adm_dep_ok(cb: CallbackQuery, db: Database, config: Config):
    if not _is_admin(cb.from_user.id, config): return
    dep_id = int(cb.data.split("_")[3])
    ok = await db.complete_deposit(dep_id)
    if ok:
        dep = await db.get_deposit_by_id(dep_id)
        await cb.message.edit_text(f"✅ Пополнение #{dep_id} подтверждено ({dep['amount_usd']:.2f} USD)")
        try:
            await cb.bot.send_message(dep["user_id"],
                f"✅ Баланс пополнен на {dep['amount_usd']:.2f} USD!", parse_mode="HTML")
        except Exception: pass
    else:
        await cb.message.edit_text(f"⚠️ Пополнение #{dep_id} уже обработано")
    await cb.answer()

@router.callback_query(F.data.startswith("adm_dep_no_"))
async def adm_dep_no(cb: CallbackQuery, db: Database, config: Config):
    if not _is_admin(cb.from_user.id, config): return
    dep_id = int(cb.data.split("_")[3])
    await db.db.execute("UPDATE deposits SET status = 'rejected' WHERE id = ?", (dep_id,))
    await db.db.commit()
    dep = await db.get_deposit_by_id(dep_id)
    await cb.message.edit_text(f"❌ Пополнение #{dep_id} отклонено")
    if dep:
        try:
            await cb.bot.send_message(dep["user_id"], f"❌ Пополнение #{dep_id} отклонено. Обратитесь в поддержку.")
        except Exception: pass
    await cb.answer()

# ── Legacy admin callbacks (from payment confirmation flow) ──

@router.callback_query(F.data.startswith("admin_confirm_"))
async def admin_confirm(cb: CallbackQuery, db: Database, order_service: OrderService, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    oid = int(cb.data.split("_")[2])
    await db.update_order_status(oid, OrderStatus.PAID)
    await cb.message.edit_text(f"⏳ Обработка #{oid}...")
    result = await order_service.process_paid_order(oid)
    order = await db.get_order(oid)
    if result.success:
        await cb.message.edit_text(f"✅ #{oid} выполнен! TX: <code>{result.transaction_id}</code>", parse_mode="HTML")
        try:
            await cb.bot.send_message(order["user_id"], f"✅ Заказ #{oid} выполнен! 🎉")
        except Exception:
            pass
    else:
        await cb.message.edit_text(f"❌ #{oid} ошибка: {result.error}")
    await cb.answer()


@router.callback_query(F.data.startswith("admin_reject_"))
async def admin_reject(cb: CallbackQuery, db: Database, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    oid = int(cb.data.split("_")[2])
    await db.update_order_status(oid, OrderStatus.CANCELLED, error_message="Rejected by admin")
    order = await db.get_order(oid)
    await cb.message.edit_text(f"🚫 #{oid} отклонён")
    if order:
        try:
            await cb.bot.send_message(order["user_id"], f"❌ Заказ #{oid} отклонён.")
        except Exception:
            pass
    await cb.answer()


# ── Antifraud Log ──

@router.callback_query(F.data == "adm_antifraud")
async def adm_antifraud(cb: CallbackQuery, db: Database, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    cursor = await db.db.execute(
        """SELECT af.*, u.username FROM antifraud_log af
           LEFT JOIN users u ON af.user_id = u.user_id
           WHERE af.blocked = 1
           ORDER BY af.created_at DESC LIMIT 15"""
    )
    rows = [dict(r) for r in await cursor.fetchall()]
    if not rows:
        await cb.message.edit_text("🛡 Заблокированных действий нет", reply_markup=_adm_back_kb())
        await cb.answer()
        return
    lines = ["🛡 Антифрод — последние блокировки:\n"]
    for r in rows:
        un = f"@{r['username']}" if r.get("username") else f"ID:{r['user_id']}"
        lines.append(f"• {un} | {r['action']} | {r['reason'] or '—'} | {r['created_at'][:16]}")
    await cb.message.edit_text("\n".join(lines), reply_markup=_adm_back_kb())
    await cb.answer()


# ── DB Backup ──

@router.callback_query(F.data == "adm_backup")
async def adm_backup(cb: CallbackQuery, db: Database, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    from services.backup import send_backup
    await cb.message.edit_text("🗄 Создаю бэкап...")
    ok = await send_backup(cb.bot, config.db_path, cb.from_user.id)
    if ok:
        await cb.message.edit_text("✅ Бэкап отправлен!", reply_markup=_adm_back_kb())
    else:
        await cb.message.edit_text("❌ Ошибка создания бэкапа", reply_markup=_adm_back_kb())
    await cb.answer()


# ── Cookie Refresh ──

class AdminCookieStates(StatesGroup):
    waiting_cookies = State()

@router.callback_query(F.data == "adm_cookies")
async def adm_cookies(cb: CallbackQuery, config: Config):
    if not _is_admin(cb.from_user.id, config): return
    has_cookies = bool(config.fragment.cookies)
    status = "✅ Cookies установлены" if has_cookies else "❌ Cookies не установлены"
    await cb.message.edit_text(
        f"🍪 Fragment Cookies\n\n{status}\n\nВыберите действие:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📋 Вставить cookies", callback_data="adm_cookie_paste")],
            [InlineKeyboardButton(text="🔄 Обновить (Playwright)", callback_data="adm_cookie_refresh")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="adm_back")],
        ]))
    await cb.answer()

@router.callback_query(F.data == "adm_cookie_paste")
async def adm_cookie_paste(cb: CallbackQuery, state: FSMContext, config: Config):
    if not _is_admin(cb.from_user.id, config): return
    await state.set_state(AdminCookieStates.waiting_cookies)
    await cb.message.edit_text(
        "📋 Вставка cookies\n\n"
        "Инструкция:\n"
        "1. Откройте fragment.com в Chrome\n"
        "2. F12 → Network → обновите страницу\n"
        "3. Кликните на любой запрос к fragment.com\n"
        "4. Найдите заголовок cookie:\n"
        "5. Скопируйте всё значение после cookie:\n\n"
        "Отправьте сюда строку cookies целиком\n"
        "(начинается с stel_ssid=...)",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Отмена", callback_data="adm_cookies")],
        ]))
    await cb.answer()

@router.message(AdminCookieStates.waiting_cookies)
async def adm_cookie_received(msg: Message, state: FSMContext, db: Database, config: Config):
    if not _is_admin(msg.from_user.id, config): return
    text = msg.text.strip()
    if "stel_" not in text:
        await msg.answer("❌ Не похоже на cookies Fragment.\nДолжно содержать stel_ssid, stel_token и т.д.")
        return

    # Save cookies
    config.fragment.cookies = text
    await db.set_setting("fragment_cookies", text)

    # Also write to file for Playwright refresh
    from services.cookies import _cookies_path
    with open(_cookies_path(), "w") as f:
        f.write(text)

    await state.clear()
    await msg.delete()  # delete message with cookies for security
    await msg.answer("✅ Cookies сохранены и применены!\n\nТеперь Fragment API будет использовать новые cookies.", reply_markup=_adm_back_kb())

@router.callback_query(F.data == "adm_cookie_refresh")
async def adm_cookie_refresh(cb: CallbackQuery, config: Config, db: Database):
    if not _is_admin(cb.from_user.id, config): return
    from services.cookies import has_saved_state, refresh_and_update_config
    if not has_saved_state():
        await cb.answer("Нет сохранённого состояния Playwright. Используйте 'Вставить cookies'.", show_alert=True)
        return
    await cb.message.edit_text("🔄 Обновляю cookies через Playwright..."); await cb.answer()
    ok = await refresh_and_update_config(config, db)
    if ok:
        await cb.message.edit_text("✅ Cookies обновлены!", reply_markup=_adm_back_kb())
    else:
        await cb.message.edit_text("❌ Сессия истекла. Используйте 'Вставить cookies'.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📋 Вставить cookies", callback_data="adm_cookie_paste")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="adm_back")]]))


# ── Photo Management ──

@router.callback_query(F.data == "adm_photos")
async def adm_photos(cb: CallbackQuery, db: Database, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    photos = await db.get_all_photos()
    lines = ["🖼 <b>Фото для экранов меню</b>\n"]
    buttons = []

    for key, label in MENU_SCREENS.items():
        has = f"photo_{key}" in photos
        status = "✅" if has else "❌"
        lines.append(f"{status} {label}")
        row = [InlineKeyboardButton(text=f"📷 {label}", callback_data=f"adm_photo_set_{key}")]
        if has:
            row.append(InlineKeyboardButton(text="🗑", callback_data=f"adm_photo_del_{key}"))
        buttons.append(row)

    buttons.append([InlineKeyboardButton(text="🖼 Одно фото на ВСЕ экраны", callback_data="adm_photo_set___all__")])
    buttons.append([InlineKeyboardButton(text="🗑 Удалить все фото", callback_data="adm_photo_del___all__")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="adm_back")])
    await cb.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="HTML")
    await cb.answer()


@router.callback_query(F.data.startswith("adm_photo_set_"))
async def adm_photo_set(cb: CallbackQuery, state: FSMContext, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    screen = cb.data[len("adm_photo_set_"):]
    label = "ВСЕ экраны" if screen == "__all__" else MENU_SCREENS.get(screen, screen)
    await state.set_state(AdminPhotoStates.waiting_photo)
    await state.update_data(photo_screen=screen)
    await cb.message.edit_text(
        f"🖼 Установка фото для: <b>{label}</b>\n\n"
        "Отправьте фото (как изображение, не документ).",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="adm_photos")],
        ]),
        parse_mode="HTML",
    )
    await cb.answer()


@router.message(AdminPhotoStates.waiting_photo, F.photo)
async def adm_photo_received(msg: Message, state: FSMContext, db: Database, config: Config):
    if not _is_admin(msg.from_user.id, config):
        return
    data = await state.get_data()
    screen = data.get("photo_screen")
    await state.clear()
    if not screen:
        await msg.answer("Ошибка — экран не выбран."); return

    file_id = msg.photo[-1].file_id

    if screen == "__all__":
        for key in MENU_SCREENS:
            await db.set_setting(f"photo_{key}", file_id)
            set_photo(key, file_id)
        await msg.answer(f"✅ Фото установлено на все {len(MENU_SCREENS)} экранов!", parse_mode="HTML")
    else:
        await db.set_setting(f"photo_{screen}", file_id)
        set_photo(screen, file_id)
        label = MENU_SCREENS.get(screen, screen)
        await msg.answer(f"✅ Фото для <b>{label}</b> установлено!", parse_mode="HTML")


@router.message(AdminPhotoStates.waiting_photo)
async def adm_photo_wrong_type(msg: Message):
    await msg.answer("❌ Отправьте именно фото (не документ, не файл).")


@router.callback_query(F.data.startswith("adm_photo_del_"))
async def adm_photo_del(cb: CallbackQuery, db: Database, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    screen = cb.data[len("adm_photo_del_"):]
    if screen == "__all__":
        for key in MENU_SCREENS:
            await db.del_setting(f"photo_{key}")
            del_photo(key)
        await cb.answer("🗑 Все фото удалены")
    else:
        await db.del_setting(f"photo_{screen}")
        del_photo(screen)
        await cb.answer(f"🗑 Фото для {MENU_SCREENS.get(screen, screen)} удалено")
    await adm_photos(cb, db, config)


# ── Broadcast (full) ──

@router.callback_query(F.data == "adm_broadcast")
async def adm_broadcast_start(cb: CallbackQuery, state: FSMContext, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    await state.set_state(BroadcastStates.waiting_content)
    await cb.message.edit_text(
        "📢 Рассылка\n\n"
        "Отправьте сообщение для рассылки:\n"
        "• Текст\n"
        "• Фото с подписью\n\n"
        "Поддерживается HTML-форматирование.",
        reply_markup=_adm_back_kb(),
    )
    await cb.answer()


@router.message(BroadcastStates.waiting_content, F.photo)
async def adm_broadcast_photo(msg: Message, state: FSMContext, config: Config, db: Database):
    if not _is_admin(msg.from_user.id, config):
        return
    photo_id = msg.photo[-1].file_id
    caption = msg.caption or ""
    await state.update_data(bc_text=caption, bc_photo=photo_id)

    cursor = await db.db.execute("SELECT COUNT(*) as cnt FROM users")
    row = await cursor.fetchone()

    await state.set_state(BroadcastStates.confirm)
    await msg.answer(
        f"📢 Предпросмотр рассылки:\n\n"
        f"📷 Фото + текст ({len(caption)} символов)\n"
        f"👥 Получателей: {row['cnt']}\n\n"
        "Подтвердите отправку:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Отправить", callback_data="bc_confirm")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="adm_back")],
        ]),
    )


@router.message(BroadcastStates.waiting_content, F.text)
async def adm_broadcast_text(msg: Message, state: FSMContext, config: Config, db: Database):
    if not _is_admin(msg.from_user.id, config):
        return
    await state.update_data(bc_text=msg.text, bc_photo=None)

    cursor = await db.db.execute("SELECT COUNT(*) as cnt FROM users")
    row = await cursor.fetchone()

    await state.set_state(BroadcastStates.confirm)
    await msg.answer(
        f"📢 Предпросмотр рассылки:\n\n"
        f"📝 Текст ({len(msg.text)} символов)\n"
        f"👥 Получателей: {row['cnt']}\n\n"
        "Подтвердите отправку:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Отправить", callback_data="bc_confirm")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="adm_back")],
        ]),
    )


@router.callback_query(F.data == "bc_confirm", BroadcastStates.confirm)
async def adm_broadcast_confirm(cb: CallbackQuery, state: FSMContext, config: Config, db: Database):
    if not _is_admin(cb.from_user.id, config):
        return
    data = await state.get_data()
    await state.clear()

    await cb.message.edit_text("📢 Рассылка запущена...")

    from services.broadcast import broadcast
    result = await broadcast(cb.bot, db, data.get("bc_text", ""), data.get("bc_photo"))

    await cb.message.edit_text(
        f"✅ Рассылка завершена!\n\n"
        f"📨 Отправлено: {result['sent']}\n"
        f"🚫 Заблокировали: {result['blocked']}\n"
        f"❌ Ошибки: {result['failed']}",
        reply_markup=_adm_back_kb(),
    )
    await cb.answer()


# ── Web Dashboard (real) ──

@router.callback_query(F.data == "adm_dashboard")
async def adm_dashboard(cb: CallbackQuery, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return

    port = getattr(config, "dashboard_port", 8080)
    secret = getattr(config, "dashboard_secret", "")

    if not secret:
        await cb.message.edit_text(
            "🌐 Веб-дашборд\n\n"
            "⚠️ Не настроен DASHBOARD_SECRET в .env\n"
            "Добавьте и перезапустите бота.",
            reply_markup=_adm_back_kb(),
        )
        await cb.answer()
        return

    url = f"http://YOUR_SERVER_IP:{port}/dashboard?token={secret}"
    await cb.message.edit_text(
        "🌐 Веб-дашборд\n\n"
        f"🔗 Ссылка: {url}\n\n"
        "⚠️ Замените YOUR_SERVER_IP на IP вашего сервера.\n"
        "Дашборд защищён секретным токеном.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔗 Открыть", url=url)],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="adm_back")],
        ]),
    )
    await cb.answer()


# ── REST API (stub) ──

@router.callback_query(F.data == "adm_rest_api")
async def adm_rest_api(cb: CallbackQuery, config: Config):
    if not _is_admin(cb.from_user.id, config):
        return
    await cb.message.edit_text(
        "🔌 REST API для реселлеров\n\n"
        "🚧 В разработке.\n\n"
        "Планируемые эндпоинты:\n"
        "• POST /api/order/stars\n"
        "• POST /api/order/premium\n"
        "• POST /api/order/gift\n"
        "• GET /api/rates\n"
        "• GET /api/balance\n\n"
        "API будет защищён ключами с лимитами запросов.",
        reply_markup=_adm_back_kb(),
    )
    await cb.answer()