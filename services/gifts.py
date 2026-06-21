"""
Dynamic gift catalog from Telegram Bot API.
Caches for 5 min, auto-refreshes in background.

sendGift requires user_id (not username), so recipient must be
in our DB or we resolve via bot.get_chat().
"""
import asyncio, logging, time
from aiogram import Bot

logger = logging.getLogger(__name__)

_gifts_cache: list[dict] = []
_cache_time: float = 0
CACHE_TTL = 300  # 5 min


async def fetch_gifts(bot: Bot) -> list[dict]:
    """Fetch available gifts from Telegram API, return as list of dicts."""
    global _gifts_cache, _cache_time

    if _gifts_cache and time.time() - _cache_time < CACHE_TTL:
        return _gifts_cache

    try:
        result = await bot.get_available_gifts()
        gifts = []
        for g in result.gifts:
            # Skip limited gifts that are sold out
            if g.total_count and g.remaining_count is not None and g.remaining_count == 0:
                continue

            gift = {
                "id": g.id,
                "stars": g.star_count,
                "sticker_id": g.sticker.file_id if g.sticker else None,
                "emoji": _sticker_to_emoji(g.sticker) if g.sticker else "🎁",
                "limited": g.total_count is not None,
                "total": g.total_count,
                "remaining": g.remaining_count,
            }
            gifts.append(gift)

        # Sort: non-limited first by price, then limited by price
        gifts.sort(key=lambda x: (x["limited"], x["stars"]))

        _gifts_cache = gifts
        _cache_time = time.time()
        logger.info(f"Gifts catalog loaded: {len(gifts)} gifts available")
        return gifts

    except Exception as e:
        logger.error(f"Failed to fetch gifts: {e}")
        return _gifts_cache  # return stale cache on error


def _sticker_to_emoji(sticker) -> str:
    """Extract emoji from sticker object."""
    if sticker and sticker.emoji:
        return sticker.emoji
    return "🎁"


async def send_gift_to_user(bot: Bot, user_id: int, gift_id: str, text: str | None = None) -> dict:
    """
    Send a gift via Bot API. Stars are deducted from bot's balance.

    Returns {"success": True/False, "error": str|None}
    """
    try:
        await bot.send_gift(
            user_id=user_id,
            gift_id=gift_id,
            text=text,
        )
        return {"success": True, "error": None}
    except Exception as e:
        error_str = str(e)
        logger.error(f"sendGift failed (user={user_id}, gift={gift_id}): {error_str}")

        if "STARGIFT_USAGE_LIMITED" in error_str:
            return {"success": False, "error": "Подарок распродан"}
        elif "USER_NOT_FOUND" in error_str or "user not found" in error_str.lower():
            return {"success": False, "error": "Пользователь не найден"}
        elif "not enough" in error_str.lower() or "BALANCE" in error_str:
            return {"success": False, "error": "Недостаточно Stars на балансе бота"}
        else:
            return {"success": False, "error": error_str[:100]}


async def resolve_user_id(bot: Bot, username: str) -> int | None:
    """Try to get user_id from username via bot.get_chat()."""
    try:
        chat = await bot.get_chat(f"@{username}")
        return chat.id
    except Exception:
        return None


async def gifts_refresh_task(bot: Bot, interval: int = 300):
    """Background task: refresh gifts catalog every N seconds."""
    while True:
        await asyncio.sleep(interval)
        await fetch_gifts(bot)
