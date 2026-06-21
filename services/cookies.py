"""
Fragment cookie auto-refresh via Playwright.

Flow:
    1. /admin → 🍪 Cookies → "Первый вход" → opens headed browser, admin logs in manually
       → browser state saved to fragment_state.json
    2. Background task every 6h: headless browser loads state, visits fragment.com,
       re-exports cookies → updates config + DB
    3. If session expired → alert to admin

Setup:
    pip install playwright
    playwright install chromium
"""
import asyncio, json, logging, os
from pathlib import Path

logger = logging.getLogger(__name__)

STATE_FILE = "fragment_state.json"
COOKIES_FILE = "fragment_cookies.txt"
FRAGMENT_URL = "https://fragment.com"


def _state_path() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", STATE_FILE)


def _cookies_path() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", COOKIES_FILE)


async def manual_login() -> bool:
    """
    Open headed browser for manual Fragment login.
    Admin scans QR / confirms in Telegram.
    Saves browser state after successful login.
    Returns True on success.
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        logger.error("Playwright not installed. Run: pip install playwright && playwright install chromium")
        return False

    state_path = _state_path()

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context()
            page = await context.new_page()

            await page.goto(FRAGMENT_URL)
            logger.info("Fragment opened. Waiting for manual login (5 min timeout)...")

            # Wait for user to log in — detect by checking for auth-specific element
            try:
                await page.wait_for_selector(
                    'a[href*="/account"],.header-user,.tm-user',
                    timeout=300_000,  # 5 minutes
                )
            except Exception:
                # Fallback: just wait and let user press enter
                logger.info("Auto-detect failed, waiting 120s for manual login...")
                await asyncio.sleep(120)

            # Save full browser state (cookies + localStorage)
            await context.storage_state(path=state_path)

            # Also export cookies as header string for Fragment API
            cookies = await context.cookies()
            cookie_str = _cookies_to_header_string(cookies)
            with open(_cookies_path(), "w") as f:
                f.write(cookie_str)

            await browser.close()
            logger.info(f"Fragment state saved to {state_path}")
            return True

    except Exception as e:
        logger.error(f"Manual login failed: {e}")
        return False


async def refresh_cookies() -> str | None:
    """
    Headless: load saved state, visit Fragment, re-export fresh cookies.
    Returns cookie header string or None on failure.
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        logger.error("Playwright not installed")
        return None

    state_path = _state_path()
    if not os.path.exists(state_path):
        logger.warning("No saved Fragment state — manual login required first")
        return None

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(storage_state=state_path)
            page = await context.new_page()

            await page.goto(FRAGMENT_URL, wait_until="networkidle", timeout=30_000)

            # Check if still logged in
            content = await page.content()
            logged_in = "/account" in content or "header-user" in content

            if not logged_in:
                await browser.close()
                logger.warning("Fragment session expired — manual re-login needed")
                return None

            # Re-save state (extends session)
            await context.storage_state(path=state_path)

            # Export fresh cookies
            cookies = await context.cookies()
            cookie_str = _cookies_to_header_string(cookies)
            with open(_cookies_path(), "w") as f:
                f.write(cookie_str)

            await browser.close()
            logger.info("Fragment cookies refreshed successfully")
            return cookie_str

    except Exception as e:
        logger.error(f"Cookie refresh failed: {e}")
        return None


async def refresh_and_update_config(config, db=None) -> bool:
    """Refresh cookies and update config + optionally DB."""
    cookie_str = await refresh_cookies()
    if not cookie_str:
        return False

    # Update in-memory config
    config.fragment.cookies = cookie_str

    # Optionally persist to DB
    if db:
        await db.set_setting("fragment_cookies", cookie_str)

    return True


async def cookie_refresh_task(config, db=None, bot=None, admin_ids=None, interval_hours: int = 6):
    """Background task: refresh Fragment cookies periodically."""
    while True:
        await asyncio.sleep(interval_hours * 3600)
        try:
            ok = await refresh_and_update_config(config, db)
            if ok:
                logger.info("Fragment cookies auto-refreshed")
            else:
                logger.warning("Fragment cookie refresh failed")
                # Alert admins
                if bot and admin_ids:
                    for aid in admin_ids:
                        try:
                            await bot.send_message(
                                aid,
                                "⚠️ Fragment cookies истекли!\n\n"
                                "Зайдите в /admin → 🍪 Cookies → Первый вход\n"
                                "для повторной авторизации.",
                            )
                        except Exception:
                            pass
        except Exception as e:
            logger.error(f"Cookie refresh task error: {e}")


def _cookies_to_header_string(cookies: list[dict]) -> str:
    """Convert Playwright cookies list to HTTP Cookie header string."""
    fragment_cookies = [c for c in cookies if "fragment" in c.get("domain", "")]
    return "; ".join(f"{c['name']}={c['value']}" for c in fragment_cookies)


def get_saved_cookies() -> str | None:
    """Read saved cookie header string from file."""
    path = _cookies_path()
    if os.path.exists(path):
        with open(path) as f:
            return f.read().strip() or None
    return None


def has_saved_state() -> bool:
    return os.path.exists(_state_path())
