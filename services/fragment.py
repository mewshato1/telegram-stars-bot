import aiohttp
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class FragmentResult:
    success: bool
    transaction_id: str | None = None
    message: str | None = None
    error: str | None = None


class FragmentService:
    """
    Service for buying Telegram Stars and Premium via Fragment API.

    Uses the bohd4n Fragment API (https://fragment.bohd4n.dev/docs).
    Requires: Fragment cookies, account hash, and TON wallet seed phrase.
    """

    def __init__(self, api_url: str, cookies: str, seed: str, account_hash: str, proxy: str = ""):
        self.api_url = api_url.rstrip("/")
        self.cookies = cookies
        self.seed = seed
        self.account_hash = account_hash
        self.proxy = proxy
        self._session: aiohttp.ClientSession | None = None
        self._connector = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            connector = None
            if self.proxy and self.proxy.startswith("socks"):
                try:
                    from aiohttp_socks import ProxyConnector
                    connector = ProxyConnector.from_url(self.proxy)
                except ImportError:
                    logger.warning("aiohttp-socks not installed, ignoring SOCKS proxy for Fragment")
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=120),
                connector=connector,
            )
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    def _proxy_kwarg(self) -> dict:
        """Return proxy kwarg for aiohttp request (HTTP proxies only, SOCKS handled by connector)."""
        if self.proxy and self.proxy.startswith("http"):
            return {"proxy": self.proxy}
        return {}

    async def buy_stars(self, username: str, amount: int) -> FragmentResult:
        """
        Buy Telegram Stars and send them to a user.

        Args:
            username: Target Telegram username (with or without @)
            amount: Number of stars to send (minimum 50)

        Returns:
            FragmentResult with transaction details
        """
        if amount < 50:
            return FragmentResult(success=False, error="Minimum amount is 50 stars")

        # Ensure username has @ prefix
        if not username.startswith("@"):
            username = f"@{username}"

        try:
            session = await self._get_session()
            payload = {
                "username": username,
                "amount": amount,
                "hash": self.account_hash,
                "cookies": self.cookies,
                "seed": self.seed,
            }

            async with session.post(
                f"{self.api_url}/BuyStars", json=payload, **self._proxy_kwarg()
            ) as resp:
                data = await resp.json()

                if resp.status == 200 and data.get("success"):
                    tx_id = data.get("data", {}).get("transaction_id")
                    msg = data.get("message", "Stars sent successfully")
                    logger.info(f"Stars sent: {amount} -> {username}, tx: {tx_id}")
                    return FragmentResult(
                        success=True, transaction_id=tx_id, message=msg
                    )
                else:
                    error = data.get("error", {})
                    error_msg = (
                        error.get("message", "Unknown error")
                        if isinstance(error, dict)
                        else str(error)
                    )
                    logger.error(f"Stars purchase failed: {error_msg}")
                    return FragmentResult(success=False, error=error_msg)

        except aiohttp.ClientError as e:
            logger.error(f"HTTP error buying stars: {e}")
            return FragmentResult(success=False, error=f"Connection error: {e}")
        except Exception as e:
            logger.error(f"Unexpected error buying stars: {e}")
            return FragmentResult(success=False, error=str(e))

    async def buy_premium(self, username: str, months: int) -> FragmentResult:
        """
        Gift Telegram Premium subscription to a user.

        Args:
            username: Target Telegram username
            months: Duration (3, 6, or 12 months)

        Returns:
            FragmentResult with transaction details
        """
        if months not in (3, 6, 12):
            return FragmentResult(success=False, error="Duration must be 3, 6, or 12 months")

        if not username.startswith("@"):
            username = f"@{username}"

        try:
            session = await self._get_session()
            payload = {
                "username": username,
                "duration": months,
                "hash": self.account_hash,
                "cookies": self.cookies,
                "seed": self.seed,
            }

            async with session.post(
                f"{self.api_url}/BuyPremium", json=payload, **self._proxy_kwarg()
            ) as resp:
                data = await resp.json()

                if resp.status == 200 and data.get("success"):
                    tx_id = data.get("data", {}).get("transaction_id")
                    msg = data.get("message", "Premium sent successfully")
                    logger.info(f"Premium {months}m sent -> {username}, tx: {tx_id}")
                    return FragmentResult(
                        success=True, transaction_id=tx_id, message=msg
                    )
                else:
                    error = data.get("error", {})
                    error_msg = (
                        error.get("message", "Unknown error")
                        if isinstance(error, dict)
                        else str(error)
                    )
                    logger.error(f"Premium purchase failed: {error_msg}")
                    return FragmentResult(success=False, error=error_msg)

        except aiohttp.ClientError as e:
            logger.error(f"HTTP error buying premium: {e}")
            return FragmentResult(success=False, error=f"Connection error: {e}")
        except Exception as e:
            logger.error(f"Unexpected error buying premium: {e}")
            return FragmentResult(success=False, error=str(e))

    async def get_balance(self) -> float | None:
        """Get TON wallet balance."""
        try:
            session = await self._get_session()
            payload = {"seed": self.seed}

            async with session.post(
                f"{self.api_url}/GetBalance", json=payload, **self._proxy_kwarg()
            ) as resp:
                data = await resp.json()
                logger.info(f"GetBalance response: status={resp.status} data={str(data)[:200]}")
                if data.get("success"):
                    return data["data"]["balance"]["value"]
                logger.warning(f"GetBalance failed: {data}")
                return None

        except Exception as e:
            logger.error(f"Error getting balance: {e}")
            return None
