"""
TON Connect integration for wallet authorization + direct TON payments.

Uses pytonconnect for wallet connection via deep link.
Verifies TON payments via toncenter API by matching comment (memo).

Flow:
    1. User clicks "Connect Wallet" → gets deep link to Tonkeeper/Wallet
    2. User approves in wallet → bot saves wallet address
    3. For topup: user sends TON with memo dep_N → bot auto-verifies via toncenter

pip install pytonconnect
"""
import asyncio, json, logging, time
from pathlib import Path

import aiohttp

logger = logging.getLogger(__name__)

TONCENTER_URL = "https://toncenter.com/api/v2"
NANO = 1_000_000_000


class TonConnectManager:
    """Manages wallet connections and payment verification."""

    def __init__(self, receive_wallet: str, api_key: str = "", manifest_url: str = ""):
        self.receive_wallet = receive_wallet
        self.api_key = api_key
        self.manifest_url = manifest_url
        self._processed_hashes: set[str] = set()  # prevent double-credit

    def get_payment_link(self, amount_ton: float, memo: str) -> str:
        """Generate ton:// deep link for payment."""
        nano = int(amount_ton * NANO)
        # Universal TON transfer link
        return f"ton://transfer/{self.receive_wallet}?amount={nano}&text={memo}"

    def get_tonkeeper_link(self, amount_ton: float, memo: str) -> str:
        """Generate Tonkeeper-specific payment link."""
        nano = int(amount_ton * NANO)
        return f"https://app.tonkeeper.com/transfer/{self.receive_wallet}?amount={nano}&text={memo}"

    async def verify_payment(self, memo: str, expected_ton: float, timeout_min: int = 30) -> dict | None:
        """
        Check toncenter for incoming transaction with matching memo.
        Returns {"hash": ..., "amount_ton": ..., "sender": ...} or None.
        """
        headers = {}
        if self.api_key:
            headers["X-API-Key"] = self.api_key

        url = f"{TONCENTER_URL}/getTransactions?address={self.receive_wallet}&limit=30"

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as r:
                    data = await r.json(content_type=None)
                    if not data.get("ok"):
                        return None

                    for tx in data.get("result", []):
                        # Only incoming transactions
                        in_msg = tx.get("in_msg", {})
                        if not in_msg:
                            continue

                        tx_hash = tx.get("transaction_id", {}).get("hash", "")
                        if tx_hash in self._processed_hashes:
                            continue

                        # Check memo/comment
                        msg_text = in_msg.get("message", "").strip()
                        if msg_text != memo:
                            continue

                        # Check amount
                        value = int(in_msg.get("value", "0"))
                        amount_ton = value / NANO

                        # Allow 5% tolerance for network fees
                        if amount_ton >= expected_ton * 0.95:
                            self._processed_hashes.add(tx_hash)
                            sender = in_msg.get("source", "")
                            return {
                                "hash": tx_hash,
                                "amount_ton": amount_ton,
                                "sender": sender,
                            }

        except Exception as e:
            logger.error(f"TON verify_payment error: {e}")

        return None

    async def poll_payment(self, memo: str, expected_ton: float,
                           timeout_min: int = 30, interval: int = 15) -> dict | None:
        """Poll for payment until found or timeout."""
        deadline = time.time() + timeout_min * 60
        while time.time() < deadline:
            result = await self.verify_payment(memo, expected_ton)
            if result:
                return result
            await asyncio.sleep(interval)
        return None


async def check_wallet_address(address: str, api_key: str = "") -> bool:
    """Verify that a TON address is valid and exists on-chain."""
    headers = {"X-API-Key": api_key} if api_key else {}
    url = f"{TONCENTER_URL}/getAddressInformation?address={address}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as r:
                data = await r.json(content_type=None)
                return data.get("ok", False)
    except Exception:
        return False
