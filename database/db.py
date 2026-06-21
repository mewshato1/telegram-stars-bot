import aiosqlite
from enum import Enum


class OrderStatus(str, Enum):
    PENDING = "pending"
    PAID = "paid"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"
    CANCELLED = "cancelled"


class OrderType(str, Enum):
    STARS = "stars"
    PREMIUM = "premium"


class Database:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.db: aiosqlite.Connection | None = None

    async def connect(self):
        self.db = await aiosqlite.connect(self.db_path)
        self.db.row_factory = aiosqlite.Row
        await self.db.execute("PRAGMA journal_mode=WAL")
        await self._create_tables()
        await self._migrate()

    async def close(self):
        if self.db:
            await self.db.close()

    async def _migrate(self):
        """Apply incremental migrations for existing databases."""
        for col, default in [("lang", "'ru'"), ("wallet", "NULL")]:
            try:
                await self.db.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT DEFAULT {default}")
                await self.db.commit()
            except Exception:
                pass

    async def _create_tables(self):
        await self.db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                referred_by INTEGER,
                balance REAL DEFAULT 0.0,
                referral_balance REAL DEFAULT 0.0,
                total_referral_earned REAL DEFAULT 0.0,
                total_stars_bought INTEGER DEFAULT 0,
                total_stars_usd REAL DEFAULT 0.0,
                total_stars_rub REAL DEFAULT 0.0,
                total_premium_months INTEGER DEFAULT 0,
                total_premium_usd REAL DEFAULT 0.0,
                total_premium_rub REAL DEFAULT 0.0,
                total_topup_usd REAL DEFAULT 0.0,
                registered_at TEXT DEFAULT (datetime('now')),
                total_orders INTEGER DEFAULT 0,
                total_spent REAL DEFAULT 0.0,
                lang TEXT DEFAULT 'ru',
                wallet TEXT
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                order_type TEXT NOT NULL,
                target_username TEXT NOT NULL,
                amount INTEGER,
                duration_months INTEGER,
                price_rub REAL NOT NULL DEFAULT 0,
                price_usd REAL NOT NULL DEFAULT 0,
                status TEXT DEFAULT 'pending',
                payment_method TEXT,
                payment_id TEXT,
                fragment_tx_id TEXT,
                gift_id TEXT,
                error_message TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            );

            CREATE TABLE IF NOT EXISTS referral_earnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                from_order_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(user_id),
                FOREIGN KEY (from_order_id) REFERENCES orders(id)
            );

            CREATE TABLE IF NOT EXISTS referral_withdrawals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                method TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            );

            CREATE TABLE IF NOT EXISTS favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT NOT NULL,
                label TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(user_id),
                UNIQUE(user_id, username)
            );

            CREATE TABLE IF NOT EXISTS deposits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount_usd REAL NOT NULL,
                method TEXT NOT NULL,
                payment_id TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            );

            CREATE TABLE IF NOT EXISTS antifraud_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                blocked INTEGER DEFAULT 0,
                reason TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS bot_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);
            CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
            CREATE INDEX IF NOT EXISTS idx_orders_payment ON orders(payment_id);
            CREATE INDEX IF NOT EXISTS idx_users_referred ON users(referred_by);
            CREATE INDEX IF NOT EXISTS idx_favorites_user ON favorites(user_id);
        """)
        await self.db.commit()

    # ── Settings (key-value) ──

    async def get_setting(self, key: str) -> str | None:
        cursor = await self.db.execute("SELECT value FROM bot_settings WHERE key = ?", (key,))
        row = await cursor.fetchone()
        return row["value"] if row else None

    async def set_setting(self, key: str, value: str):
        await self.db.execute(
            "INSERT INTO bot_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = ?",
            (key, value, value),
        )
        await self.db.commit()

    async def del_setting(self, key: str):
        await self.db.execute("DELETE FROM bot_settings WHERE key = ?", (key,))
        await self.db.commit()

    async def get_all_photos(self) -> dict[str, str]:
        """Get all menu photo file_ids."""
        cursor = await self.db.execute("SELECT key, value FROM bot_settings WHERE key LIKE 'photo_%'")
        return {r["key"]: r["value"] for r in await cursor.fetchall()}

    # ── Users ──

    async def upsert_user(
        self, user_id: int, username: str | None, first_name: str | None, referred_by: int | None = None
    ):
        existing = await self.get_user(user_id)
        if existing:
            await self.db.execute(
                "UPDATE users SET username = ?, first_name = ? WHERE user_id = ?",
                (username, first_name, user_id),
            )
        else:
            await self.db.execute(
                """INSERT INTO users (user_id, username, first_name, referred_by)
                   VALUES (?, ?, ?, ?)""",
                (user_id, username, first_name, referred_by),
            )
        await self.db.commit()

    async def get_user(self, user_id: int) -> dict | None:
        cursor = await self.db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def get_user_by_username(self, username: str) -> dict | None:
        cursor = await self.db.execute("SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username.lstrip("@"),))
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def set_lang(self, user_id: int, lang: str):
        await self.db.execute("UPDATE users SET lang = ? WHERE user_id = ?", (lang, user_id))
        await self.db.commit()

    async def set_wallet(self, user_id: int, wallet: str | None):
        await self.db.execute("UPDATE users SET wallet = ? WHERE user_id = ?", (wallet, user_id))
        await self.db.commit()

    async def get_users_count(self) -> int:
        cursor = await self.db.execute("SELECT COUNT(*) as cnt FROM users")
        row = await cursor.fetchone()
        return row["cnt"]

    # ── Orders ──

    async def create_order(
        self,
        user_id: int,
        order_type: OrderType,
        target_username: str,
        price_rub: float = 0,
        price_usd: float = 0,
        amount: int | None = None,
        duration_months: int | None = None,
        payment_method: str | None = None,
    ) -> int:
        cursor = await self.db.execute(
            """INSERT INTO orders (user_id, order_type, target_username, amount,
                                   duration_months, price_rub, price_usd, payment_method)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, order_type, target_username, amount, duration_months, price_rub, price_usd, payment_method),
        )
        await self.db.commit()
        return cursor.lastrowid

    async def get_order(self, order_id: int) -> dict | None:
        cursor = await self.db.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def update_order_status(
        self,
        order_id: int,
        status: OrderStatus,
        fragment_tx_id: str | None = None,
        error_message: str | None = None,
        payment_id: str | None = None,
    ):
        fields = ["status = ?", "updated_at = datetime('now')"]
        values: list = [status.value]
        if fragment_tx_id:
            fields.append("fragment_tx_id = ?")
            values.append(fragment_tx_id)
        if error_message:
            fields.append("error_message = ?")
            values.append(error_message)
        if payment_id:
            fields.append("payment_id = ?")
            values.append(payment_id)
        values.append(order_id)
        await self.db.execute(f"UPDATE orders SET {', '.join(fields)} WHERE id = ?", values)
        await self.db.commit()

    async def update_order_gift_id(self, order_id: int, gift_id: str):
        await self.db.execute("UPDATE orders SET gift_id = ? WHERE id = ?", (gift_id, order_id))
        await self.db.commit()

    async def update_user_stats(self, user_id: int, spent: float):
        await self.db.execute(
            "UPDATE users SET total_orders = total_orders + 1, total_spent = total_spent + ? WHERE user_id = ?",
            (spent, user_id),
        )
        await self.db.commit()

    async def get_user_orders(self, user_id: int, limit: int = 10) -> list[dict]:
        cursor = await self.db.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        )
        return [dict(r) for r in await cursor.fetchall()]

    async def get_pending_orders(self) -> list[dict]:
        cursor = await self.db.execute(
            "SELECT * FROM orders WHERE status IN ('pending', 'paid') ORDER BY created_at"
        )
        return [dict(r) for r in await cursor.fetchall()]

    async def get_orders_by_status_and_method(
        self, status: OrderStatus, payment_method: str
    ) -> list[dict]:
        cursor = await self.db.execute(
            "SELECT * FROM orders WHERE status = ? AND payment_method = ? ORDER BY created_at",
            (status.value, payment_method),
        )
        return [dict(r) for r in await cursor.fetchall()]

    # ── Referrals (3-level) ──

    async def get_referrer(self, user_id: int) -> int | None:
        user = await self.get_user(user_id)
        return user["referred_by"] if user else None

    async def get_referrals_by_level(self, user_id: int) -> dict[int, list[dict]]:
        """Get referrals broken down by 3 levels."""
        # Level 1: directly referred by user_id
        c1 = await self.db.execute(
            "SELECT user_id, username, first_name, registered_at FROM users WHERE referred_by = ?",
            (user_id,),
        )
        lvl1 = [dict(r) for r in await c1.fetchall()]
        lvl1_ids = [u["user_id"] for u in lvl1]

        lvl2, lvl3 = [], []
        if lvl1_ids:
            ph = ",".join("?" * len(lvl1_ids))
            c2 = await self.db.execute(
                f"SELECT user_id, username, first_name, registered_at, referred_by FROM users WHERE referred_by IN ({ph})",
                lvl1_ids,
            )
            lvl2 = [dict(r) for r in await c2.fetchall()]
            lvl2_ids = [u["user_id"] for u in lvl2]

            if lvl2_ids:
                ph2 = ",".join("?" * len(lvl2_ids))
                c3 = await self.db.execute(
                    f"SELECT user_id, username, first_name, registered_at, referred_by FROM users WHERE referred_by IN ({ph2})",
                    lvl2_ids,
                )
                lvl3 = [dict(r) for r in await c3.fetchall()]

        return {1: lvl1, 2: lvl2, 3: lvl3}

    async def get_referral_counts(self, user_id: int) -> dict[int, int]:
        levels = await self.get_referrals_by_level(user_id)
        return {1: len(levels[1]), 2: len(levels[2]), 3: len(levels[3])}

    async def get_referrals_page(self, user_id: int, level: int, offset: int = 0, limit: int = 10) -> tuple[list[dict], int]:
        """Get paginated referrals for a specific level. Returns (items, total)."""
        levels = await self.get_referrals_by_level(user_id)
        all_refs = levels.get(level, [])
        total = len(all_refs)
        page = all_refs[offset:offset + limit]
        return page, total

    async def get_referral_stats(self, user_id: int) -> dict:
        user = await self.get_user(user_id)
        counts = await self.get_referral_counts(user_id)
        cursor = await self.db.execute(
            "SELECT COUNT(*) as orders, COALESCE(SUM(re.amount), 0) as earned FROM referral_earnings re WHERE re.user_id = ?",
            (user_id,),
        )
        row = await cursor.fetchone()
        return {
            "lvl1": counts[1], "lvl2": counts[2], "lvl3": counts[3],
            "total": counts[1] + counts[2] + counts[3],
            "referral_orders": row["orders"],
            "total_earned": row["earned"],
            "balance": user["referral_balance"] if user else 0,
        }

    async def add_referral_earning(self, user_id: int, amount: float, from_order_id: int):
        await self.db.execute(
            "INSERT INTO referral_earnings (user_id, from_order_id, amount) VALUES (?, ?, ?)",
            (user_id, from_order_id, amount),
        )
        await self.db.execute(
            "UPDATE users SET referral_balance = referral_balance + ?, total_referral_earned = total_referral_earned + ? WHERE user_id = ?",
            (amount, amount, user_id),
        )
        await self.db.commit()

    async def withdraw_referral(self, user_id: int, amount: float) -> bool:
        user = await self.get_user(user_id)
        if not user or user["referral_balance"] < amount:
            return False
        await self.db.execute(
            "UPDATE users SET referral_balance = referral_balance - ? WHERE user_id = ?", (amount, user_id),
        )
        await self.db.execute(
            "INSERT INTO referral_withdrawals (user_id, amount, method, status) VALUES (?, ?, 'crypto', 'pending')",
            (user_id, amount),
        )
        await self.db.commit()
        return True

    # ── Favorites ──

    async def get_favorites(self, user_id: int) -> list[dict]:
        cursor = await self.db.execute(
            "SELECT * FROM favorites WHERE user_id = ? ORDER BY created_at DESC", (user_id,),
        )
        return [dict(r) for r in await cursor.fetchall()]

    async def add_favorite(self, user_id: int, username: str, label: str | None = None) -> bool:
        try:
            await self.db.execute(
                "INSERT INTO favorites (user_id, username, label) VALUES (?, ?, ?)",
                (user_id, username.lower().lstrip("@"), label),
            )
            await self.db.commit()
            return True
        except Exception:
            return False  # duplicate

    async def remove_favorite(self, user_id: int, username: str) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM favorites WHERE user_id = ? AND username = ?",
            (user_id, username.lower().lstrip("@")),
        )
        await self.db.commit()
        return cursor.rowcount > 0

    # ── Balance ──

    async def add_balance(self, user_id: int, amount_usd: float):
        await self.db.execute(
            "UPDATE users SET balance = balance + ?, total_topup_usd = total_topup_usd + ? WHERE user_id = ?",
            (amount_usd, amount_usd, user_id),
        )
        await self.db.commit()

    async def deduct_balance(self, user_id: int, amount_usd: float) -> bool:
        cursor = await self.db.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ? AND balance >= ?",
            (amount_usd, user_id, amount_usd),
        )
        await self.db.commit()
        return cursor.rowcount > 0

    async def update_purchase_stats(self, user_id: int, order_type: str, amount: int = 0, months: int = 0, usd: float = 0, rub: float = 0):
        if order_type == "stars":
            await self.db.execute(
                """UPDATE users SET total_stars_bought = total_stars_bought + ?,
                   total_stars_usd = total_stars_usd + ?, total_stars_rub = total_stars_rub + ? WHERE user_id = ?""",
                (amount, usd, rub, user_id),
            )
        else:
            await self.db.execute(
                """UPDATE users SET total_premium_months = total_premium_months + ?,
                   total_premium_usd = total_premium_usd + ?, total_premium_rub = total_premium_rub + ? WHERE user_id = ?""",
                (months, usd, rub, user_id),
            )
        await self.db.commit()

    # ── Deposits ──

    async def create_deposit(self, user_id: int, amount_usd: float, method: str, payment_id: str | None = None) -> int:
        cursor = await self.db.execute(
            "INSERT INTO deposits (user_id, amount_usd, method, payment_id) VALUES (?, ?, ?, ?)",
            (user_id, amount_usd, method, payment_id),
        )
        await self.db.commit()
        return cursor.lastrowid

    async def complete_deposit(self, deposit_id: int):
        cursor = await self.db.execute("SELECT user_id, amount_usd, status FROM deposits WHERE id = ?", (deposit_id,))
        row = await cursor.fetchone()
        if not row or row["status"] != "pending":
            return False
        await self.db.execute("UPDATE deposits SET status = 'completed' WHERE id = ?", (deposit_id,))
        await self.db.execute(
            "UPDATE users SET balance = balance + ?, total_topup_usd = total_topup_usd + ? WHERE user_id = ?",
            (row["amount_usd"], row["amount_usd"], row["user_id"]),
        )
        await self.db.commit()
        return True

    async def get_user_deposits(self, user_id: int, limit: int = 10) -> list[dict]:
        cursor = await self.db.execute(
            "SELECT * FROM deposits WHERE user_id = ? ORDER BY created_at DESC LIMIT ?", (user_id, limit),
        )
        return [dict(r) for r in await cursor.fetchall()]

    async def get_deposit_by_payment_id(self, payment_id: str) -> dict | None:
        cursor = await self.db.execute("SELECT * FROM deposits WHERE payment_id = ?", (payment_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def get_deposit_by_id(self, deposit_id: int) -> dict | None:
        cursor = await self.db.execute("SELECT * FROM deposits WHERE id = ?", (deposit_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def get_pending_crypto_deposits(self) -> list[dict]:
        cursor = await self.db.execute(
            "SELECT * FROM deposits WHERE status = 'pending' AND method = 'crypto' AND payment_id IS NOT NULL"
        )
        return [dict(r) for r in await cursor.fetchall()]

    # ── Antifraud ──

    async def log_antifraud(self, user_id: int, action: str, blocked: bool, reason: str | None = None):
        await self.db.execute(
            "INSERT INTO antifraud_log (user_id, action, blocked, reason) VALUES (?, ?, ?, ?)",
            (user_id, action, int(blocked), reason),
        )
        await self.db.commit()

    async def get_user_action_count(self, user_id: int, action: str, minutes: int = 60) -> int:
        cursor = await self.db.execute(
            "SELECT COUNT(*) as cnt FROM antifraud_log WHERE user_id = ? AND action = ? AND created_at > datetime('now', ?)",
            (user_id, action, f"-{minutes} minutes"),
        )
        row = await cursor.fetchone()
        return row["cnt"]

    # ── Stats (admin) ──

    async def get_stats(self) -> dict:
        users = await self.get_users_count()
        cursor = await self.db.execute(
            "SELECT COUNT(*) as cnt, COALESCE(SUM(price_rub), 0) as total FROM orders WHERE status = 'completed'"
        )
        row = await cursor.fetchone()
        cursor2 = await self.db.execute("SELECT COUNT(*) as cnt FROM orders WHERE status = 'pending'")
        row2 = await cursor2.fetchone()
        cursor3 = await self.db.execute("SELECT COUNT(*) as cnt FROM users WHERE referred_by IS NOT NULL")
        row3 = await cursor3.fetchone()

        return {
            "total_users": users,
            "completed_orders": row["cnt"],
            "total_revenue": row["total"],
            "pending_orders": row2["cnt"],
            "referred_users": row3["cnt"],
        }
