"""Photos cached in memory. Zero DB queries on user interactions."""
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup
from database.db import Database

MENU_SCREENS = {
    "main_menu": "🏠 Главное меню",
    "buy_stars": "⭐ Покупка звёзд",
    "buy_premium": "👑 Покупка премиум",
    "buy_gift": "🎁 Покупка подарка",
    "profile": "👤 Профиль",
    "referral": "👥 Реферальная система",
    "topup": "💳 Пополнение баланса",
    "calculator": "🔢 Калькулятор",
    "tg_ads": "📣 Telegram Ads",
    "history": "📜 История",
}

# In-memory cache — loaded once at startup, updated by admin
_photo_cache: dict[str, str] = {}


async def load_photos(db: Database):
    """Call once at startup to warm cache."""
    _photo_cache.clear()
    _photo_cache.update(await db.get_all_photos())


def set_photo(screen: str, file_id: str):
    _photo_cache[f"photo_{screen}"] = file_id


def del_photo(screen: str):
    _photo_cache.pop(f"photo_{screen}", None)


def get_photo(screen: str) -> str | None:
    return _photo_cache.get(f"photo_{screen}")


def invalidate_photo_cache(screen: str = ""):
    pass  # cache is updated directly via set_photo/del_photo


async def send_menu(target, db: Database, screen: str, text: str,
                     reply_markup=None, parse_mode="HTML"):
    """Send message with optional photo from memory cache. No DB query."""
    file_id = get_photo(screen)

    if isinstance(target, CallbackQuery):
        msg = target.message
        bot = target.bot
        old_has_photo = bool(msg.photo) if msg else False

        # Same mode — edit in place (fast)
        if not old_has_photo and not file_id:
            try:
                await msg.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
                await target.answer()
                return
            except Exception:
                pass

        if old_has_photo and file_id:
            try:
                await msg.edit_caption(caption=text, reply_markup=reply_markup, parse_mode=parse_mode)
                await target.answer()
                return
            except Exception:
                pass

        # Mode switch — delete old + send new
        try:
            await msg.delete()
        except Exception:
            pass
        try:
            await target.answer()
        except Exception:
            pass

        if file_id:
            await bot.send_photo(msg.chat.id, file_id, caption=text, reply_markup=reply_markup, parse_mode=parse_mode)
        else:
            await bot.send_message(msg.chat.id, text, reply_markup=reply_markup, parse_mode=parse_mode)

    else:
        # Message (e.g. /start)
        if file_id:
            await target.answer_photo(file_id, caption=text, reply_markup=reply_markup, parse_mode=parse_mode)
        else:
            await target.answer(text, reply_markup=reply_markup, parse_mode=parse_mode)


async def safe_edit(cb_or_msg, text: str, reply_markup=None, parse_mode="HTML"):
    """
    Edit message safely — handles both text and photo messages.
    If message has photo → delete + send new text.
    If message is text → edit in place.
    Works for CallbackQuery or Message.
    """
    if isinstance(cb_or_msg, CallbackQuery):
        msg = cb_or_msg.message
        bot = cb_or_msg.bot
        chat_id = msg.chat.id
    else:
        msg = cb_or_msg
        bot = cb_or_msg.bot
        chat_id = cb_or_msg.chat.id

    has_photo = bool(msg.photo) if msg else False

    if has_photo:
        try:
            await msg.delete()
        except Exception:
            pass
        await bot.send_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)
    else:
        try:
            await msg.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
        except Exception:
            await bot.send_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)

    if isinstance(cb_or_msg, CallbackQuery):
        try:
            await cb_or_msg.answer()
        except Exception:
            pass
