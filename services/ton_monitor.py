"""
TON wallet balance monitoring.

- Checks balance via toncenter.com API (no extra deps)
- Alerts admins when balance drops below threshold
- Logs balance history to DB
- Admin panel shows current balance + chart data

.env:
    TON_MONITOR_WALLET=UQxxx...       # wallet to monitor (Fragment wallet)
    TON_MONITOR_MIN=5.0               # alert threshold in TON
    TON_MONITOR_INTERVAL=600          # check interval in seconds (default 10 min)
    TONCENTER_API_KEY=               # optional, increases rate limit
"""
import asyncio, logging, time
import aiohttp

logger = logging.getLogger(__name__)

TONCENTER_URL = "https://toncenter.com/api/v2"
NANO = 1_000_000_000  # 1 TON = 10^9 nanotons

_last_balance: float | None = None
_last_check: float = 0
_alert_sent: bool = False


async def get_ton_balance(wallet: str, api_key: str = "") -> float | None:
    """Get TON balance in TON (not nanotons). Returns None on error."""
    global _last_balance, _last_check
    url = f"{TONCENTER_URL}/getAddressBalance?address={wallet}"
    headers = {}
    if api_key:
        headers["X-API-Key"] = api_key
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as r:
                data = await r.json(content_type=None)
                if data.get("ok"):
                    nano = int(data["result"])
                    balance = nano / NANO
                    _last_balance = balance
                    _last_check = time.time()
                    return balance
                else:
                    logger.error(f"TON balance API error: {data}")
                    return None
    except Exception as e:
        logger.error(f"TON balance fetch failed: {e}")
        return None


async def get_ton_wallet_info(wallet: str, api_key: str = "") -> dict | None:
    """Get full wallet info (balance, state, last tx)."""
    url = f"{TONCENTER_URL}/getAddressInformation?address={wallet}"
    headers = {"X-API-Key": api_key} if api_key else {}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as r:
                data = await r.json(content_type=None)
                if data.get("ok"):
                    result = data["result"]
                    return {
                        "balance": int(result.get("balance", 0)) / NANO,
                        "state": result.get("state", "unknown"),
                        "last_tx_lt": result.get("last_transaction_id", {}).get("lt", "0"),
                        "last_tx_hash": result.get("last_transaction_id", {}).get("hash", ""),
                    }
                return None
    except Exception as e:
        logger.error(f"TON wallet info failed: {e}")
        return None


def get_cached_balance() -> tuple[float | None, float]:
    """Return (balance, timestamp) from last check. No network call."""
    return _last_balance, _last_check


async def monitor_task(
    wallet: str,
    min_balance: float,
    bot=None,
    admin_ids: list[int] | None = None,
    db=None,
    api_key: str = "",
    interval: int = 600,
):
    """
    Background task: check TON balance periodically.
    Alert admins if below threshold.
    """
    global _alert_sent
    logger.info(f"TON monitor started: wallet={wallet[:20]}..., min={min_balance} TON, interval={interval}s")

    while True:
        try:
            balance = await get_ton_balance(wallet, api_key)

            if balance is not None:
                logger.debug(f"TON balance: {balance:.4f} TON")

                # Save to DB
                if db:
                    await db.set_setting("ton_balance", f"{balance:.9f}")
                    await db.set_setting("ton_balance_time", str(int(time.time())))

                # Alert if below threshold
                if balance < min_balance and not _alert_sent:
                    _alert_sent = True
                    msg = (
                        f"⚠️ <b>Низкий баланс TON!</b>\n\n"
                        f"💎 Баланс: <b>{balance:.4f} TON</b>\n"
                        f"📉 Порог: {min_balance} TON\n\n"
                        f"Пополните кошелёк:\n<code>{wallet}</code>"
                    )
                    logger.warning(f"TON balance low: {balance:.4f} < {min_balance}")
                    if bot and admin_ids:
                        for aid in admin_ids:
                            try:
                                await bot.send_message(aid, msg, parse_mode="HTML")
                            except Exception:
                                pass

                # Reset alert flag when balance is restored
                elif balance >= min_balance and _alert_sent:
                    _alert_sent = False
                    if bot and admin_ids:
                        for aid in admin_ids:
                            try:
                                await bot.send_message(
                                    aid,
                                    f"✅ Баланс TON восстановлен: <b>{balance:.4f} TON</b>",
                                    parse_mode="HTML",
                                )
                            except Exception:
                                pass

        except asyncio.CancelledError:
            logger.info("TON monitor stopped")
            return
        except Exception as e:
            logger.error(f"TON monitor error: {e}")

        await asyncio.sleep(interval)
