"""Exchange rates: instant from memory, background refresh, auto price recalc."""
import aiohttp, asyncio, logging

logger = logging.getLogger(__name__)

_rates = {"usd_rub": 92.0, "ton_usd": 3.5}
_price_callbacks = []  # list of async callbacks: fn(rates_dict)


async def _fetch_rates_once():
    old_ton = _rates["ton_usd"]
    try:
        timeout = aiohttp.ClientTimeout(total=5)
        async with aiohttp.ClientSession(timeout=timeout) as s:
            try:
                async with s.get("https://www.cbr-xml-daily.ru/daily_json.js") as r:
                    if r.status == 200:
                        data = await r.json(content_type=None)
                        _rates["usd_rub"] = data["Valute"]["USD"]["Value"]
            except Exception as e:
                logger.warning(f"CBR fetch: {e}")

            try:
                async with s.get("https://api.coingecko.com/api/v3/simple/price?ids=the-open-network&vs_currencies=usd") as r:
                    if r.status == 200:
                        data = await r.json()
                        _rates["ton_usd"] = data["the-open-network"]["usd"]
            except Exception as e:
                logger.warning(f"CoinGecko fetch: {e}")

        logger.info(f"Rates: USD/RUB={_rates['usd_rub']:.2f}, TON/USD={_rates['ton_usd']:.3f}")
    except Exception as e:
        logger.warning(f"Rate fetch error: {e}")

    # Notify callbacks if TON price changed significantly (>1%)
    if old_ton > 0 and abs(_rates["ton_usd"] - old_ton) / old_ton > 0.01:
        for cb in _price_callbacks:
            try:
                await cb(_rates.copy())
            except Exception as e:
                logger.error(f"Price callback error: {e}")


def on_rate_change(callback):
    """Register async callback for rate changes: async def(rates_dict)."""
    _price_callbacks.append(callback)


async def preload():
    await _fetch_rates_once()


async def rate_refresh_task(interval: int = 300):
    while True:
        await asyncio.sleep(interval)
        await _fetch_rates_once()


def get_usd_rub() -> float:
    return _rates["usd_rub"]


def get_ton_usd() -> float:
    return _rates["ton_usd"]


def get_rates() -> dict:
    return {"usd_rub": _rates["usd_rub"], "ton_usd": _rates["ton_usd"], "ton_rub": round(_rates["ton_usd"] * _rates["usd_rub"], 2)}


def bal_str(usd: float, rate: float | None = None) -> str:
    r = rate or _rates["usd_rub"]
    return f"{usd:.2f} USD (~{usd * r:.0f} ₽)"
