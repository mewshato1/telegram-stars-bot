import logging
from database.db import Database, OrderStatus, OrderType
from services.fragment import FragmentService, FragmentResult

logger = logging.getLogger(__name__)


class OrderService:
    def __init__(self, db: Database, fragment: FragmentService, referral_percents: tuple = (50, 2, 1)):
        self.db = db
        self.fragment = fragment
        self.ref_percents = referral_percents  # (lvl1, lvl2, lvl3)

    async def process_paid_order(self, order_id: int) -> FragmentResult:
        order = await self.db.get_order(order_id)
        if not order:
            return FragmentResult(success=False, error="Order not found")

        if order["status"] not in (OrderStatus.PAID.value, OrderStatus.PENDING.value):
            return FragmentResult(success=False, error=f"Wrong status: {order['status']}")

        await self.db.update_order_status(order_id, OrderStatus.PROCESSING)

        try:
            if order["order_type"] == OrderType.STARS.value:
                result = await self.fragment.buy_stars(order["target_username"], order["amount"])
            elif order["order_type"] == OrderType.PREMIUM.value:
                result = await self.fragment.buy_premium(order["target_username"], order["duration_months"])
            else:
                result = FragmentResult(success=False, error="Unknown order type")
        except Exception as e:
            logger.error(f"Order #{order_id} fragment exception: {e}")
            result = FragmentResult(success=False, error=f"Fragment error: {str(e)[:100]}")

        if result.success:
            await self.db.update_order_status(order_id, OrderStatus.COMPLETED, fragment_tx_id=result.transaction_id)
            await self.db.update_user_stats(order["user_id"], order["price_rub"])

            # Track purchase stats
            price_usd = order.get("price_usd", 0)
            if order["order_type"] == OrderType.STARS.value:
                await self.db.update_purchase_stats(
                    order["user_id"], "stars", amount=order["amount"],
                    usd=price_usd, rub=order["price_rub"],
                )
            else:
                await self.db.update_purchase_stats(
                    order["user_id"], "premium", months=order["duration_months"],
                    usd=price_usd, rub=order["price_rub"],
                )

            # 3-level referral accrual
            # TODO: calculate profit margin, not just % of price
            await self._accrue_referrals(order["user_id"], order_id, price_usd)
            logger.info(f"Order #{order_id} completed")
        else:
            await self.db.update_order_status(order_id, OrderStatus.FAILED, error_message=result.error)
            logger.error(f"Order #{order_id} failed: {result.error}")

        return result

    async def _accrue_referrals(self, buyer_id: int, order_id: int, price_usd: float):
        """Accrue 3-level referral bonuses."""
        current_id = buyer_id
        for level, pct in enumerate(self.ref_percents):
            referrer_id = await self.db.get_referrer(current_id)
            if not referrer_id:
                break
            bonus = round(price_usd * pct / 100, 4)
            if bonus > 0:
                await self.db.add_referral_earning(referrer_id, bonus, order_id)
                logger.info(f"Ref L{level+1}: {bonus} USD -> user {referrer_id}")
            current_id = referrer_id
