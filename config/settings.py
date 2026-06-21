import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


@dataclass
class BotConfig:
    token: str = ""
    proxy: str = ""  # e.g. "http://user:pass@host:port" or "socks5://host:port"


@dataclass
class FragmentConfig:
    cookies: str = ""
    seed: str = ""
    hash: str = ""
    api_url: str = "https://api.bohd4n.dev/api/v1"


@dataclass
class CryptoPayConfig:
    token: str = ""
    testnet: bool = False
    webhook_port: int = 8082  # 0 = disable webhook, use polling

@dataclass
class PaymentConfig:
    yoomoney_wallet: str = ""    # YooMoney wallet number
    yoomoney_secret: str = ""    # notification_secret
    yoomoney_port: int = 8081    # webhook port
    min_topup_usd: float = 1.0


@dataclass
class PricingConfig:
    star_price_usd: float = 0.016  # per 1 star in USD
    premium_3m_usd: float = 7.0
    premium_6m_usd: float = 12.0
    premium_12m_usd: float = 20.0
    min_stars: int = 50
    max_stars: int = 100000


@dataclass
class ReferralConfig:
    lvl1_percent: float = 50.0  # % of PROFIT from lvl1 referral
    lvl2_percent: float = 2.0
    lvl3_percent: float = 1.0


@dataclass
class Config:
    bot: BotConfig = field(default_factory=BotConfig)
    fragment: FragmentConfig = field(default_factory=FragmentConfig)
    cryptopay: CryptoPayConfig = field(default_factory=CryptoPayConfig)
    payment: PaymentConfig = field(default_factory=PaymentConfig)
    pricing: PricingConfig = field(default_factory=PricingConfig)
    referral: ReferralConfig = field(default_factory=ReferralConfig)
    admin_ids: list[int] = field(default_factory=list)
    db_path: str = "database/bot.db"
    dashboard_port: int = 8080
    dashboard_secret: str = ""
    ton_monitor_wallet: str = ""
    ton_monitor_min: float = 5.0
    ton_monitor_interval: int = 600
    toncenter_api_key: str = ""
    stars_monitor_min: int = 100       # alert when bot has fewer Stars
    stars_monitor_interval: int = 600  # check every 10 min
    auto_price: bool = False           # auto-adjust prices based on TON/USD
    auto_price_base_ton: float = 3.5   # TON/USD at the time base prices were set
    auto_price_margin: float = 0.15    # 15% profit margin target
    # White-label branding
    brand_name: str = "Stars Bot"
    brand_emoji: str = "⭐"
    brand_welcome: str = ""           # custom welcome text, empty = default
    brand_channel: str = ""           # @channel URL
    brand_support: str = ""           # @support_bot or username
    brand_logo_file_id: str = ""      # Telegram file_id for logo


def load_config() -> Config:
    admin_ids_str = os.getenv("ADMIN_IDS", "")
    admin_ids = [int(x.strip()) for x in admin_ids_str.split(",") if x.strip()]

    return Config(
        bot=BotConfig(token=os.getenv("BOT_TOKEN", ""), proxy=os.getenv("BOT_PROXY", "")),
        fragment=FragmentConfig(
            cookies=os.getenv("FRAGMENT_COOKIES", ""),
            seed=os.getenv("FRAGMENT_SEED", ""),
            hash=os.getenv("FRAGMENT_HASH", ""),
        ),
        cryptopay=CryptoPayConfig(
            token=os.getenv("CRYPTOPAY_TOKEN", ""),
            testnet=os.getenv("CRYPTOPAY_TESTNET", "false").lower() == "true",
            webhook_port=int(os.getenv("CRYPTOBOT_WEBHOOK_PORT", "8082")),
        ),
        payment=PaymentConfig(
            yoomoney_wallet=os.getenv("YOOMONEY_WALLET", ""),
            yoomoney_secret=os.getenv("YOOMONEY_SECRET", ""),
            yoomoney_port=int(os.getenv("YOOMONEY_WEBHOOK_PORT", "8081")),
            min_topup_usd=float(os.getenv("MIN_TOPUP_USD", "1")),
        ),
        pricing=PricingConfig(
            star_price_usd=float(os.getenv("STAR_PRICE_USD", "0.016")),
            premium_3m_usd=float(os.getenv("PREMIUM_3M_USD", "7")),
            premium_6m_usd=float(os.getenv("PREMIUM_6M_USD", "12")),
            premium_12m_usd=float(os.getenv("PREMIUM_12M_USD", "20")),
        ),
        referral=ReferralConfig(
            lvl1_percent=float(os.getenv("REFERRAL_LVL1_PERCENT", "50")),
            lvl2_percent=float(os.getenv("REFERRAL_LVL2_PERCENT", "2")),
            lvl3_percent=float(os.getenv("REFERRAL_LVL3_PERCENT", "1")),
        ),
        admin_ids=admin_ids,
        db_path=os.getenv("DATABASE_PATH", "database/bot.db"),
        dashboard_port=int(os.getenv("DASHBOARD_PORT", "8080")),
        dashboard_secret=os.getenv("DASHBOARD_SECRET", ""),
        ton_monitor_wallet=os.getenv("TON_MONITOR_WALLET", ""),
        ton_monitor_min=float(os.getenv("TON_MONITOR_MIN", "5.0")),
        ton_monitor_interval=int(os.getenv("TON_MONITOR_INTERVAL", "600")),
        toncenter_api_key=os.getenv("TONCENTER_API_KEY", ""),
        stars_monitor_min=int(os.getenv("STARS_MONITOR_MIN", "100")),
        stars_monitor_interval=int(os.getenv("STARS_MONITOR_INTERVAL", "600")),
        auto_price=os.getenv("AUTO_PRICE", "false").lower() == "true",
        auto_price_base_ton=float(os.getenv("AUTO_PRICE_BASE_TON", "3.5")),
        auto_price_margin=float(os.getenv("AUTO_PRICE_MARGIN", "0.15")),
        brand_name=os.getenv("BRAND_NAME", "Stars Bot"),
        brand_emoji=os.getenv("BRAND_EMOJI", "⭐"),
        brand_welcome=os.getenv("BRAND_WELCOME", ""),
        brand_channel=os.getenv("BRAND_CHANNEL", "https://t.me/your_channel"),
        brand_support=os.getenv("BRAND_SUPPORT", ""),
        brand_logo_file_id=os.getenv("BRAND_LOGO_FILE_ID", ""),
    )
