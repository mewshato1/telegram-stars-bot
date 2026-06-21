"""
CryptoBot Webhook: instant payment notifications instead of polling.

Signature: HMAC-SHA-256(body, SHA-256(api_token))
Header: crypto-pay-api-signature

Setup in @CryptoBot:
    Crypto Pay → My Apps → your app → Webhooks → Enable
    Enter URL: https://your-domain.com:PORT/webhook/cryptobot

.env:
    CRYPTOBOT_WEBHOOK_PORT=8082
"""
import hashlib, hmac, json, logging
from aiohttp import web

logger = logging.getLogger(__name__)


def verify_signature(body: bytes, signature: str, token: str) -> bool:
    """Verify CryptoBot webhook HMAC-SHA-256 signature."""
    secret = hashlib.sha256(token.encode("utf-8")).digest()
    expected = hmac.HMAC(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def create_webhook_app(token: str, on_paid_callback) -> web.Application:
    """
    Create aiohttp app for CryptoBot webhooks.

    on_paid_callback: async def(invoice_id: int, custom_payload: str, amount: str, asset: str)
        custom_payload is our string from createInvoice (e.g. "dep_123" or "42")
    """

    async def handle(request: web.Request):
        body = await request.read()
        sig = request.headers.get("crypto-pay-api-signature", "")

        if not verify_signature(body, sig, token):
            logger.warning("CryptoBot webhook: invalid signature")
            return web.Response(status=200)  # CryptoBot retries on non-200

        try:
            data = json.loads(body)
            update_type = data.get("update_type")

            if update_type == "invoice_paid":
                invoice = data.get("payload", {})
                invoice_id = invoice.get("invoice_id")
                custom_payload = invoice.get("payload", "")  # our dep_N or order_id
                amount = invoice.get("amount", "0")
                asset = invoice.get("asset", "")

                logger.info(
                    f"CryptoBot webhook: invoice={invoice_id} paid, "
                    f"payload='{custom_payload}', amount={amount} {asset}"
                )
                await on_paid_callback(invoice_id, custom_payload, amount, asset)

        except Exception as e:
            logger.error(f"CryptoBot webhook error: {e}")

        return web.Response(text="ok", status=200)

    app = web.Application()
    app.router.add_post("/webhook/cryptobot", handle)
    return app


async def run_crypto_webhook(token: str, on_paid_callback, port: int = 8082) -> web.AppRunner:
    """Start webhook server. Returns runner for cleanup."""
    app = create_webhook_app(token, on_paid_callback)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"CryptoBot webhook running on http://0.0.0.0:{port}/webhook/cryptobot")
    return runner
