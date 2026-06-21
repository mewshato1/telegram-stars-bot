"""
Antifraud: rate limits, new user restrictions, suspicious activity detection.
"""
import logging
from database.db import Database

logger = logging.getLogger(__name__)

# Limits
MAX_ORDERS_PER_HOUR = 10
MAX_ORDERS_NEW_USER_PER_HOUR = 3   # user registered < 24h ago
MAX_DEPOSIT_PER_HOUR = 5
MAX_ORDER_USD_NEW_USER = 50.0      # max single order for new users
NEW_USER_HOURS = 24


class AntifraudResult:
    def __init__(self, allowed: bool, reason: str | None = None):
        self.allowed = allowed
        self.reason = reason


class AntifraudService:
    def __init__(self, db: Database):
        self.db = db

    async def check_order(self, user_id: int, amount_usd: float) -> AntifraudResult:
        """Check if user is allowed to place an order."""
        user = await self.db.get_user(user_id)
        if not user:
            return AntifraudResult(False, "User not found")

        is_new = await self._is_new_user(user)

        # Rate limit
        order_count = await self.db.get_user_action_count(user_id, "order", 60)
        limit = MAX_ORDERS_NEW_USER_PER_HOUR if is_new else MAX_ORDERS_PER_HOUR
        if order_count >= limit:
            await self.db.log_antifraud(user_id, "order", True, f"Rate limit: {order_count}/{limit} per hour")
            return AntifraudResult(False, f"Слишком много заказов. Лимит: {limit}/час")

        # New user amount limit
        if is_new and amount_usd > MAX_ORDER_USD_NEW_USER:
            await self.db.log_antifraud(user_id, "order", True, f"New user limit: {amount_usd} > {MAX_ORDER_USD_NEW_USER}")
            return AntifraudResult(False, f"Для новых пользователей макс. сумма заказа: {MAX_ORDER_USD_NEW_USER} USD")

        await self.db.log_antifraud(user_id, "order", False)
        return AntifraudResult(True)

    async def check_deposit(self, user_id: int) -> AntifraudResult:
        """Check if user is allowed to make a deposit."""
        dep_count = await self.db.get_user_action_count(user_id, "deposit", 60)
        if dep_count >= MAX_DEPOSIT_PER_HOUR:
            await self.db.log_antifraud(user_id, "deposit", True, "Rate limit")
            return AntifraudResult(False, f"Слишком много пополнений. Лимит: {MAX_DEPOSIT_PER_HOUR}/час")

        await self.db.log_antifraud(user_id, "deposit", False)
        return AntifraudResult(True)

    async def _is_new_user(self, user: dict) -> bool:
        from datetime import datetime, timedelta
        try:
            reg = datetime.fromisoformat(user["registered_at"])
            return datetime.utcnow() - reg < timedelta(hours=NEW_USER_HOURS)
        except Exception:
            return True
