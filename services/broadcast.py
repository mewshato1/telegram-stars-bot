"""Broadcast messages to all users."""
import asyncio, logging
from aiogram import Bot
from database.db import Database

logger = logging.getLogger(__name__)


async def broadcast(bot: Bot, db: Database, text: str, photo_id: str | None = None) -> dict:
    """Send message to all users. Returns {sent, failed, blocked}."""
    cursor = await db.db.execute("SELECT user_id FROM users")
    rows = await cursor.fetchall()
    sent = failed = blocked = 0

    for row in rows:
        uid = row["user_id"]
        try:
            if photo_id:
                await bot.send_photo(uid, photo_id, caption=text, parse_mode="HTML")
            else:
                await bot.send_message(uid, text, parse_mode="HTML")
            sent += 1
        except Exception as e:
            err = str(e).lower()
            if "blocked" in err or "deactivated" in err:
                blocked += 1
            else:
                failed += 1
        await asyncio.sleep(0.05)  # 20 msg/sec to avoid flood

    logger.info(f"Broadcast done: sent={sent}, failed={failed}, blocked={blocked}")
    return {"sent": sent, "failed": failed, "blocked": blocked}
