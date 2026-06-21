"""
Periodic DB backup: sends .db file to a Telegram channel/chat.
Usage: run backup_task() as asyncio background task.
"""
import asyncio, logging, os, shutil
from datetime import datetime
from aiogram import Bot

logger = logging.getLogger(__name__)


async def send_backup(bot: Bot, db_path: str, chat_id: int | str):
    """Send a single backup of the DB file to chat_id."""
    if not os.path.exists(db_path):
        logger.error(f"DB file not found: {db_path}")
        return False

    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_path = f"/tmp/backup_{ts}.db"

    try:
        shutil.copy2(db_path, backup_path)
        from aiogram.types import FSInputFile
        doc = FSInputFile(backup_path, filename=f"stars_bot_backup_{ts}.db")
        await bot.send_document(chat_id, doc, caption=f"🗄 Бэкап БД\n📅 {ts}")
        logger.info(f"Backup sent to {chat_id}")
        return True
    except Exception as e:
        logger.error(f"Backup failed: {e}")
        return False
    finally:
        if os.path.exists(backup_path):
            os.remove(backup_path)


async def backup_task(bot: Bot, db_path: str, chat_id: int | str, interval_hours: int = 6):
    """Background task: send DB backup every N hours."""
    while True:
        await asyncio.sleep(interval_hours * 3600)
        try:
            await send_backup(bot, db_path, chat_id)
        except Exception as e:
            logger.error(f"Backup task error: {e}")
