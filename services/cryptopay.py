"""CryptoBot (Crypto Pay) payment service."""
import aiohttp, logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

MAINNET_API = "https://pay.crypt.bot/api"
TESTNET_API = "https://testnet-pay.crypt.bot/api"


@dataclass
class CryptoInvoice:
    invoice_id: int
    bot_invoice_url: str
    mini_app_invoice_url: str | None = None
    amount: str = ""
    asset: str = ""
    status: str = "active"


class CryptoPayService:
    def __init__(self, token: str, testnet: bool = False):
        self.token = token
        self.base_url = TESTNET_API if testnet else MAINNET_API
        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={"Crypto-Pay-API-Token": self.token},
                timeout=aiohttp.ClientTimeout(total=10),
            )
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    async def _request(self, method: str, params: dict | None = None) -> dict | list | None:
        session = await self._get_session()
        try:
            async with session.get(f"{self.base_url}/{method}", params=params) as resp:
                data = await resp.json()
                if data.get("ok"):
                    return data.get("result")
                logger.error(f"CryptoPay API error [{method}]: {data}")
                return None
        except Exception as e:
            logger.error(f"CryptoPay request error [{method}]: {e}")
            return None

    async def _post(self, method: str, payload: dict | None = None) -> dict | list | bool | None:
        session = await self._get_session()
        try:
            async with session.post(f"{self.base_url}/{method}", json=payload) as resp:
                data = await resp.json()
                if data.get("ok"):
                    return data.get("result")
                logger.error(f"CryptoPay API error [{method}]: {data}")
                return None
        except Exception as e:
            logger.error(f"CryptoPay request error [{method}]: {e}")
            return None

    async def get_me(self) -> dict | None:
        return await self._request("getMe")

    async def create_invoice(self, amount_rub: float, asset: str = "TON", order_id: int | None = None, description: str | None = None, expires_in: int = 3600) -> CryptoInvoice | None:
        payload = {"currency_type": "fiat", "fiat": "RUB", "amount": str(round(amount_rub, 2)), "accepted_assets": asset, "description": description or f"Заказ #{order_id}", "expires_in": expires_in, "allow_comments": False, "allow_anonymous": True}
        if order_id is not None:
            payload["payload"] = str(order_id)
        result = await self._post("createInvoice", payload)
        if not result or not isinstance(result, dict):
            return None
        return CryptoInvoice(invoice_id=result["invoice_id"], bot_invoice_url=result.get("bot_invoice_url", ""), mini_app_invoice_url=result.get("mini_app_invoice_url"), amount=result.get("amount", ""), asset=result.get("asset", asset), status=result.get("status", "active"))

    async def create_invoice_usd(self, amount_usd: float, deposit_id: int | None = None, description: str | None = None) -> CryptoInvoice | None:
        """Create invoice denominated in USD, paid in any crypto."""
        payload = {
            "currency_type": "fiat", "fiat": "USD",
            "amount": str(round(amount_usd, 2)),
            "description": description or f"Пополнение #{deposit_id}",
            "expires_in": 3600,
            "allow_comments": False, "allow_anonymous": True,
        }
        if deposit_id is not None:
            payload["payload"] = f"dep_{deposit_id}"
        result = await self._post("createInvoice", payload)
        if not result or not isinstance(result, dict):
            return None
        return CryptoInvoice(invoice_id=result["invoice_id"], bot_invoice_url=result.get("bot_invoice_url", ""), mini_app_invoice_url=result.get("mini_app_invoice_url"), amount=result.get("amount", ""), asset=result.get("asset", ""), status=result.get("status", "active"))

    async def check_invoice(self, invoice_id: int) -> str | None:
        result = await self._request("getInvoices", {"invoice_ids": str(invoice_id)})
        if not result:
            return None
        items = result.get("items") if isinstance(result, dict) else result
        if items and len(items) > 0:
            return items[0].get("status")
        return None

    async def get_balance(self) -> list[dict] | None:
        return await self._request("getBalance")
