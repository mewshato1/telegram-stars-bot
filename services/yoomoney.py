"""
YooMoney payment service.

Flow:
    1. Generate quickpay link with label=dep_{id}
    2. User pays via link (card or wallet)
    3. YooMoney sends HTTP POST to our webhook
    4. We verify SHA-1 signature and credit balance

Setup:
    1. Go to https://yoomoney.ru/transfer/myservices/http-notification
    2. Set webhook URL: http://your_server:YOOMONEY_WEBHOOK_PORT/yoomoney
    3. Copy notification_secret to .env
"""
import hashlib, logging
from aiohttp import web
from urllib.parse import urlencode

logger = logging.getLogger(__name__)

QUICKPAY_URL = "https://yoomoney.ru/quickpay/confirm.xml"


def create_payment_url(wallet: str, amount_rub: float, deposit_id: int, label: str | None = None) -> str:
    """Generate YooMoney quickpay payment link."""
    params = {
        "receiver": wallet,
        "quickpay-form": "shop",
        "paymentType": "SB",  # SB = СБП/банк карта, PC = кошелёк
        "sum": f"{amount_rub:.2f}",
        "label": label or f"dep_{deposit_id}",
        "successURL": "https://t.me",
    }
    return f"{QUICKPAY_URL}?{urlencode(params)}"


def verify_notification(data: dict, secret: str) -> bool:
    """Verify YooMoney HTTP notification SHA-1 signature."""
    # notification_type&operation_id&amount&currency&datetime&sender&codepro&notification_secret&label
    check_str = "&".join([
        data.get("notification_type", ""),
        data.get("operation_id", ""),
        data.get("amount", ""),
        data.get("currency", ""),
        data.get("datetime", ""),
        data.get("sender", ""),
        data.get("codepro", ""),
        secret,
        data.get("label", ""),
    ])
    expected = hashlib.sha1(check_str.encode("utf-8")).hexdigest()
    return expected == data.get("sha1_hash", "")


def create_yoomoney_webhook_app(secret: str, on_payment_callback) -> web.Application:
    """
    Create aiohttp app to receive YooMoney notifications.

    on_payment_callback: async def(deposit_id: int, amount: float, sender: str)
    """

    async def handle(request: web.Request):
        try:
            data = await request.post()
            data = dict(data)

            if not verify_notification(data, secret):
                logger.warning(f"YooMoney: invalid signature, data={data}")
                return web.Response(status=200)  # must return 200 anyway

            label = data.get("label", "")
            amount = float(data.get("withdraw_amount", data.get("amount", "0")))
            sender = data.get("sender", "")
            codepro = data.get("codepro", "false")

            if codepro == "true":
                logger.warning(f"YooMoney: codepro payment ignored, label={label}")
                return web.Response(status=200)

            # Extract deposit_id from label
            dep_id = None
            if label.startswith("dep_"):
                try:
                    dep_id = int(label[4:])
                except ValueError:
                    pass

            if dep_id:
                logger.info(f"YooMoney payment: dep_id={dep_id}, amount={amount}, sender={sender}")
                await on_payment_callback(dep_id, amount, sender)
            else:
                logger.warning(f"YooMoney: unknown label={label}")

            return web.Response(status=200)

        except Exception as e:
            logger.error(f"YooMoney webhook error: {e}")
            return web.Response(status=200)

    app = web.Application()
    app.router.add_post("/yoomoney", handle)
    return app


async def run_yoomoney_webhook(secret: str, on_payment_callback, port: int = 8081) -> web.AppRunner:
    app = create_yoomoney_webhook_app(secret, on_payment_callback)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"YooMoney webhook running on http://0.0.0.0:{port}/yoomoney")
    return runner
