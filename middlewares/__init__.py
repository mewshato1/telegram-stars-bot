"""
Middlewares: error handling + language detection.
"""
import logging
from typing import Any, Awaitable, Callable, Dict
from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject
from aiogram.exceptions import TelegramBadRequest

logger = logging.getLogger(__name__)

# In-memory lang cache: {user_id: "ru"/"en"}
_lang_cache: dict[int, str] = {}


def get_user_lang(user_id: int) -> str:
    return _lang_cache.get(user_id, "ru")


def set_user_lang(user_id: int, lang: str):
    _lang_cache[user_id] = lang


class LanguageMiddleware(BaseMiddleware):
    """Inject 'lang' into handler data from cache or DB."""

    async def __call__(self, handler, event: TelegramObject, data: Dict[str, Any]) -> Any:
        user = None
        if isinstance(event, CallbackQuery) and event.from_user:
            user = event.from_user
        elif isinstance(event, Message) and event.from_user:
            user = event.from_user

        if user:
            uid = user.id
            if uid in _lang_cache:
                data["lang"] = _lang_cache[uid]
            else:
                # First access — try DB
                db = data.get("db")
                if db:
                    try:
                        u = await db.get_user(uid)
                        lang = u.get("lang", "ru") if u else "ru"
                    except Exception:
                        lang = "ru"
                else:
                    lang = "ru"
                _lang_cache[uid] = lang
                data["lang"] = lang
        else:
            data["lang"] = "ru"

        return await handler(event, data)


class CallbackErrorMiddleware(BaseMiddleware):
    """Catch common Telegram API errors in callback query handlers."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except TelegramBadRequest as e:
            error = str(e).lower()
            if "message is not modified" in error:
                if isinstance(event, CallbackQuery):
                    try:
                        await event.answer()
                    except Exception:
                        pass
                return
            elif "message to edit not found" in error or "message can't be edited" in error:
                logger.warning(f"Edit failed (message gone): {e}")
                if isinstance(event, CallbackQuery):
                    try:
                        await event.answer("Сообщение устарело. Нажмите /start", show_alert=True)
                    except Exception:
                        pass
                return
            elif "message can't be deleted" in error:
                return
            elif "query is too old" in error:
                return
            else:
                raise
