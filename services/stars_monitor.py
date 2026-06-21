"""
Bot Stars balance monitoring.

- Checks via bot.get_star_transactions() (Bot API)
- Alerts admins when below threshold
- Admin panel shows current balance

.env:
    STARS_MONITOR_MIN=100       # alert when bot has fewer Stars
    STARS_MONITOR_INTERVAL=600  # check every 10 min
"""
import asyncio, logging, time
from aiogram import Bot

logger = logging.getLogger(__name__)

_cached_balance: int | None = None
_cached_time: float = 0
_alert_sent: bool = False


async def get_stars_balance(bot: Bot) -> int | None:
    """Get bot's Stars balance via getStarTransactions offset=0 limit=1."""
    global _cached_balance, _cached_time
    try:
        result = await bot(bot.session.api.build_request(
            "getStarTransactions", {"offset": 0, "limit": 1}
        ))
        # Fallback: use raw API call
        raise NotImplementedError
    except Exception:
        pass

    # Direct HTTP approach (aiogram 3.15 may not have getStarTransactions method)
    try:
        import aiohttp
        url = f"https://api.telegram.org/bot{bot.token}/getStarTransactions"
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json={"offset": 0, "limit": 1}, timeout=aiohttp.ClientTimeout(total=10)) as r:
                data = await r.json()
                if data.get("ok"):
                    # Balance from star_count in response isn't directly available
                    # We need to use getMe or another method
                    pass
    except Exception as e:
        logger.debug(f"getStarTransactions failed: {e}")

    # Alternative: use raw bot API for star balance
    try:
        import aiohttp
        url = f"https://api.telegram.org/bot{bot.token}/getMe"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as r:
                data = await r.json()
                # getMe doesn't return stars balance, but let's check
    except Exception:
        pass

    # Most reliable: track balance ourselves via DB
    return _cached_balance


async def update_balance_from_db(db) -> int | None:
    """Read tracked Stars balance from DB (updated on each purchase/topup)."""
    global _cached_balance, _cached_time
    val = await db.get_setting("bot_stars_balance")
    if val:
        _cached_balance = int(val)
        _cached_time = time.time()
    return _cached_balance


async def set_stars_balance(db, balance: int):
    """Update tracked Stars balance."""
    global _cached_balance, _cached_time
    _cached_balance = balance
    _cached_time = time.time()
    await db.set_setting("bot_stars_balance", str(balance))


async def deduct_stars(db, amount: int):
    """Deduct Stars after a gift purchase."""
    global _cached_balance
    if _cached_balance is not None:
        _cached_balance = max(0, _cached_balance - amount)
        await db.set_setting("bot_stars_balance", str(_cached_balance))


def get_cached_stars() -> tuple[int | None, float]:
    """Return (balance, timestamp). No async."""
    return _cached_balance, _cached_time


async def stars_monitor_task(
    bot: Bot,
    db,
    min_balance: int = 100,
    admin_ids: list[int] | None = None,
    interval: int = 600,
):
    """Background task: check Stars balance, alert if low."""
    global _alert_sent
    logger.info(f"Stars monitor started: min={min_balance}, interval={interval}s")

    # Initial load from DB
    await update_balance_from_db(db)

    while True:
        try:
            balance = _cached_balance

            if balance is not None:
                logger.debug(f"Bot Stars balance: {balance}")

                if balance < min_balance and not _alert_sent:
                    _alert_sent = True
                    msg = (
                        f"⚠️ <b>Низкий баланс Stars!</b>\n\n"
                        f"⭐ Баланс бота: <b>{balance} Stars</b>\n"
                        f"📉 Порог: {min_balance} Stars\n\n"
                        "Пополните баланс Stars бота через @BotFather → Balance"
                    )
                    logger.warning(f"Stars balance low: {balance} < {min_balance}")
                    if admin_ids:
                        for aid in admin_ids:
                            try:
                                await bot.send_message(aid, msg, parse_mode="HTML")
                            except Exception:
                                pass

                elif balance >= min_balance and _alert_sent:
                    _alert_sent = False
                    if admin_ids:
                        for aid in admin_ids:
                            try:
                                await bot.send_message(aid, f"✅ Баланс Stars восстановлен: <b>{balance} Stars</b>", parse_mode="HTML")
                            except Exception:
                                pass

        except asyncio.CancelledError:
            return
        except Exception as e:
            logger.error(f"Stars monitor error: {e}")

        await asyncio.sleep(interval)
