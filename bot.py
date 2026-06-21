import asyncio, logging, os, sys
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from config.settings import load_config
from database.db import Database, OrderStatus
from services.fragment import FragmentService
from services.orders import OrderService
from services.cryptopay import CryptoPayService
from handlers.user import router as user_router
from handlers.admin import router as admin_router
from handlers.referral import router as referral_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler("bot.log", encoding="utf-8")],
)
logger = logging.getLogger(__name__)


async def crypto_polling_task(
    bot: Bot, db: Database, crypto: CryptoPayService, order_service: OrderService, interval: int = 15
):
    """Background task: poll CryptoBot for paid invoices (orders + deposits)."""
    logger.info(f"Crypto polling started (every {interval}s)")
    while True:
        try:
            # ── Poll orders ──
            orders = await db.get_orders_by_status_and_method(OrderStatus.PENDING, "crypto")
            for order in orders:
                payment_id = order.get("payment_id")
                if not payment_id: continue
                status = await crypto.check_invoice(int(payment_id))
                if status == "paid":
                    logger.info(f"Crypto order #{order['id']} paid")
                    await db.update_order_status(order["id"], OrderStatus.PAID)
                    result = await order_service.process_paid_order(order["id"])
                    try:
                        if result.success:
                            await bot.send_message(order["user_id"], f"✅ Заказ #{order['id']} выполнен! 🎉")
                        else:
                            await bot.send_message(order["user_id"], f"⚠️ Заказ #{order['id']}: ошибка доставки. Оператор разберётся.")
                    except Exception: pass
                elif status == "expired":
                    await db.update_order_status(order["id"], OrderStatus.CANCELLED, error_message="Invoice expired")

            # ── Poll deposits ──
            deposits = await db.get_pending_crypto_deposits()
            for dep in deposits:
                pid = dep.get("payment_id")
                if not pid: continue
                status = await crypto.check_invoice(int(pid))
                if status == "paid":
                    logger.info(f"Crypto deposit #{dep['id']} paid ({dep['amount_usd']} USD)")
                    await db.complete_deposit(dep["id"])
                    try:
                        await bot.send_message(dep["user_id"], f"✅ Баланс пополнен на {dep['amount_usd']:.2f} USD!")
                    except Exception: pass
                elif status == "expired":
                    await db.db.execute("UPDATE deposits SET status = 'expired' WHERE id = ?", (dep["id"],))
                    await db.db.commit()

        except asyncio.CancelledError:
            logger.info("Crypto polling stopped"); return
        except Exception as e:
            logger.error(f"Crypto polling error: {e}")
        await asyncio.sleep(interval)


async def main():
    config = load_config()
    if not config.bot.token:
        logger.error("BOT_TOKEN is not set!")
        sys.exit(1)

    os.makedirs(os.path.dirname(config.db_path) or ".", exist_ok=True)
    db = Database(config.db_path)
    await db.connect()

    fragment = FragmentService(
        api_url=config.fragment.api_url,
        cookies=config.fragment.cookies,
        seed=config.fragment.seed,
        account_hash=config.fragment.hash,
        proxy=config.bot.proxy,
    )
    order_service = OrderService(
        db=db, fragment=fragment,
        referral_percents=(config.referral.lvl1_percent, config.referral.lvl2_percent, config.referral.lvl3_percent),
    )

    # Init CryptoBot (optional — works without it, falls back to manual)
    crypto = None
    if config.cryptopay.token:
        crypto = CryptoPayService(token=config.cryptopay.token, testnet=config.cryptopay.testnet)
        me = await crypto.get_me()
        if me:
            logger.info(f"CryptoBot connected: {me.get('name', '?')}")
        else:
            logger.warning("CryptoBot token set but connection failed — crypto payments disabled")
            await crypto.close()
            crypto = None

    # Init antifraud
    from services.antifraud import AntifraudService
    antifraud = AntifraudService(db)

    # Init bot with optional proxy
    if config.bot.proxy:
        from aiogram.client.session.aiohttp import AiohttpSession
        session = AiohttpSession(proxy=config.bot.proxy)
        bot = Bot(token=config.bot.token, default=DefaultBotProperties(parse_mode=ParseMode.HTML), session=session)
        logger.info(f"Using proxy: {config.bot.proxy}")
    else:
        bot = Bot(token=config.bot.token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())

    # Register middlewares
    from middlewares import CallbackErrorMiddleware, LanguageMiddleware
    dp.message.middleware(LanguageMiddleware())
    dp.callback_query.middleware(LanguageMiddleware())
    dp.callback_query.middleware(CallbackErrorMiddleware())

    # Apply white-label branding
    from handlers.keyboards import set_channel_url
    set_channel_url(config.brand_channel)
    if config.brand_welcome:
        from i18n import apply_branding
        apply_branding(config.brand_name, config.brand_emoji, config.brand_welcome)

    dp.include_router(user_router)
    dp.include_router(admin_router)
    dp.include_router(referral_router)

    dp["config"] = config
    dp["db"] = db
    dp["fragment"] = fragment
    dp["order_service"] = order_service
    dp["crypto"] = crypto  # None if not configured
    dp["antifraud"] = antifraud

    polling_task = None
    backup_task_ref = None
    dashboard_runner = None
    yoomoney_runner = None
    crypto_webhook_runner = None

    async def on_startup():
        nonlocal polling_task, backup_task_ref, dashboard_runner, yoomoney_runner, crypto_webhook_runner
        info = await bot.get_me()
        logger.info(f"Bot started: @{info.username}")

        # Register bot commands in Telegram menu
        from aiogram.types import BotCommand
        await bot.set_my_commands([
            BotCommand(command="start", description="Главное меню"),
            BotCommand(command="stars", description="⭐ Купить звезды"),
            BotCommand(command="premium", description="👑 Купить премиум"),
            BotCommand(command="profile", description="👤 Профиль"),
            BotCommand(command="referral", description="👥 Реферальная программа"),
        ])

        # Preload exchange rates + start background refresh
        from services.rates import preload as preload_rates, rate_refresh_task
        await preload_rates()
        asyncio.create_task(rate_refresh_task(300))

        # Load photo cache
        from handlers.menu_helper import load_photos
        await load_photos(db)

        # Preload gifts catalog
        from services.gifts import fetch_gifts, gifts_refresh_task
        await fetch_gifts(bot)
        asyncio.create_task(gifts_refresh_task(bot, 300))

        # Stars balance monitor
        from services.stars_monitor import stars_monitor_task, update_balance_from_db
        await update_balance_from_db(db)
        asyncio.create_task(stars_monitor_task(
            bot, db, min_balance=config.stars_monitor_min,
            admin_ids=config.admin_ids, interval=config.stars_monitor_interval,
        ))

        # Auto price recalculation on TON/USD change
        if config.auto_price:
            from services.rates import on_rate_change
            base_ton = config.auto_price_base_ton
            base_star = config.pricing.star_price_usd
            base_3m = config.pricing.premium_3m_usd
            base_6m = config.pricing.premium_6m_usd
            base_12m = config.pricing.premium_12m_usd

            async def _recalc_prices(rates: dict):
                ton_now = rates["ton_usd"]
                if base_ton <= 0 or ton_now <= 0:
                    return
                # Fragment cost in TON is fixed → USD cost changes with TON price
                # ratio > 1 means TON went up → our cost went up → raise prices
                ratio = ton_now / base_ton
                config.pricing.star_price_usd = round(base_star * ratio, 6)
                config.pricing.premium_3m_usd = round(base_3m * ratio, 2)
                config.pricing.premium_6m_usd = round(base_6m * ratio, 2)
                config.pricing.premium_12m_usd = round(base_12m * ratio, 2)
                logger.info(
                    f"Auto-price: TON {base_ton:.2f}→{ton_now:.2f} (×{ratio:.3f}), "
                    f"star={config.pricing.star_price_usd}, 3m={config.pricing.premium_3m_usd}"
                )

            on_rate_change(_recalc_prices)
            logger.info(f"Auto-price enabled: base TON/USD={base_ton}")

        # Load saved Fragment cookies (from DB first, then file)
        from services.cookies import get_saved_cookies, cookie_refresh_task as _cookie_task
        db_cookies = await db.get_setting("fragment_cookies")
        file_cookies = get_saved_cookies()
        saved = db_cookies or file_cookies
        if saved and not config.fragment.cookies:
            config.fragment.cookies = saved
            logger.info("Fragment cookies loaded from saved state")
        if config.fragment.cookies:
            asyncio.create_task(_cookie_task(config, db, bot, config.admin_ids, interval_hours=6))

        # Start YooMoney webhook for auto-payment verification
        if config.payment.yoomoney_secret:
            from services.yoomoney import run_yoomoney_webhook

            async def on_yoomoney_payment(dep_id: int, amount: float, sender: str):
                dep = await db.get_deposit_by_id(dep_id)
                if not dep or dep["status"] != "pending":
                    return
                await db.complete_deposit(dep_id)
                logger.info(f"YooMoney deposit #{dep_id} auto-confirmed ({amount} RUB)")
                try:
                    await bot.send_message(dep["user_id"],
                        f"✅ Баланс пополнен на {dep['amount_usd']:.2f} USD!\nОплата через ЮMoney подтверждена автоматически.")
                except Exception:
                    pass

            yoomoney_runner = await run_yoomoney_webhook(
                config.payment.yoomoney_secret, on_yoomoney_payment, config.payment.yoomoney_port
            )

        # Start CryptoBot: webhook (preferred) or polling (fallback)
        if crypto:
            async def _on_crypto_paid(invoice_id: int, custom_payload: str, amount: str, asset: str):
                """Handle paid invoice from webhook — orders and deposits."""
                # Deposit: payload = "dep_N"
                if custom_payload.startswith("dep_"):
                    try:
                        dep_id = int(custom_payload[4:])
                    except ValueError:
                        return
                    dep = await db.get_deposit_by_id(dep_id)
                    if not dep or dep["status"] != "pending":
                        return
                    await db.complete_deposit(dep_id)
                    logger.info(f"Crypto deposit #{dep_id} confirmed via webhook ({amount} {asset})")
                    try:
                        await bot.send_message(dep["user_id"], f"✅ Баланс пополнен на {dep['amount_usd']:.2f} USD!")
                    except Exception:
                        pass
                    return

                # Order: payload = order_id as string
                try:
                    order_id = int(custom_payload)
                except ValueError:
                    return
                order = await db.get_order(order_id)
                if not order or order["status"] not in ("pending",):
                    return
                await db.update_order_status(order_id, OrderStatus.PAID)
                result = await order_service.process_paid_order(order_id)
                try:
                    if result.success:
                        await bot.send_message(order["user_id"], f"✅ Заказ #{order_id} выполнен! 🎉")
                    else:
                        await bot.send_message(order["user_id"], f"⚠️ Заказ #{order_id}: ошибка доставки. Оператор разберётся.")
                except Exception:
                    pass

            if config.cryptopay.webhook_port:
                from services.webhook import run_crypto_webhook
                crypto_webhook_runner = await run_crypto_webhook(
                    config.cryptopay.token, _on_crypto_paid, config.cryptopay.webhook_port
                )
            else:
                # Fallback: polling
                polling_task = asyncio.create_task(
                    crypto_polling_task(bot, db, crypto, order_service)
                )

        # Start periodic DB backup (every 6 hours)
        if config.admin_ids:
            from services.backup import backup_task
            backup_task_ref = asyncio.create_task(
                backup_task(bot, config.db_path, config.admin_ids[0], interval_hours=6)
            )

        # Start web dashboard
        if config.dashboard_secret:
            from services.dashboard import run_dashboard
            dashboard_runner = await run_dashboard(db, config.dashboard_secret, config.dashboard_port)

        # Start TON balance monitor
        if config.ton_monitor_wallet:
            from services.ton_monitor import monitor_task as ton_monitor
            asyncio.create_task(ton_monitor(
                wallet=config.ton_monitor_wallet,
                min_balance=config.ton_monitor_min,
                bot=bot, admin_ids=config.admin_ids, db=db,
                api_key=config.toncenter_api_key,
                interval=config.ton_monitor_interval,
            ))

        for aid in config.admin_ids:
            try:
                status = "🟢 Бот запущен!"
                if crypto:
                    status += " | 💎 CryptoBot"
                if config.dashboard_secret:
                    status += f" | 🌐 Dashboard :{config.dashboard_port}"
                if config.ton_monitor_wallet:
                    status += f" | 💎 TON monitor (min {config.ton_monitor_min})"
                await bot.send_message(aid, status)
            except Exception:
                pass

    async def on_shutdown():
        nonlocal polling_task, backup_task_ref, dashboard_runner, yoomoney_runner, crypto_webhook_runner
        for task in (polling_task, backup_task_ref):
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        for runner in (dashboard_runner, yoomoney_runner, crypto_webhook_runner):
            if runner:
                await runner.cleanup()
        if crypto:
            await crypto.close()
        await fragment.close()
        await db.close()

    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
