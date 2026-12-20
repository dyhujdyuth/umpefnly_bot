import asyncio
import logging
import random
import re
import time
from datetime import datetime
from pathlib import Path

import aiosqlite
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode, ChatType
from aiogram.filters import CommandStart
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    KeyboardButton,
    User,
    FSInputFile,
    InlineQuery,
    InlineQueryResultArticle,
    InputTextMessageContent,
    LabeledPrice,
    PreCheckoutQuery,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

BOT_TOKEN = "9200879476:AAGj9ZKyEcjkByS_9FJWSbqyoQgmOSO73Ds"
BOT_USERNAME = "umpefniy_bot"
BONUS_COOLDOWN = 86400
DB_PATH = "work_bot.db"
def _unpack_assets_zip(base_dir: Path) -> None:
    import zipfile

    target = base_dir / "work_bot_assets"
    for zip_name in ("work_bot_assets.zip", "assets.zip"):
        zpath = base_dir / zip_name
        if not zpath.is_file():
            continue
        target.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(zpath, "r") as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    name = Path(info.filename).name
                    if not name or name.startswith("."):
                        continue
                    out_file = target / name
                    if not out_file.exists():
                        with zf.open(info) as src_f, open(out_file, "wb") as dst_f:
                            dst_f.write(src_f.read())
        except Exception:
            logging.exception("Failed to unpack %s", zpath)


def _assets_dir() -> Path:
    _unpack_assets_zip(Path(__file__).resolve().parent)
    _unpack_assets_zip(Path.cwd())
    candidates = [
        Path(__file__).resolve().parent / "work_bot_assets",
        Path.cwd() / "work_bot_assets",
        Path(__file__).resolve().parent / "assets",
        Path.cwd() / "assets",
    ]
    for c in candidates:
        if c.is_dir():
            return c
    return candidates[0]

ASSETS = _assets_dir()

START_BALANCE = 500
PAY_MIN, PAY_MAX = 85, 115
XP_MIN, XP_MAX = 6, 16
ROUNDS_MIN, ROUNDS_MAX = 4, 5
COOLDOWN_MIN, COOLDOWN_MAX = 40, 100
MINES_SIZE = 5
MINES_BOMBS = 6
MINES_MIN_BET = 10
TOWER_LEVELS = 5
TOWER_COLS = 3
TOWER_MULTS = [1.35, 2.03, 3.04, 4.56, 6.83]


def xp_needed_for_level(level: int) -> int:
    return 32 + (level - 1) * 16


def xp_gain_for_level(level: int) -> int:
    need = xp_needed_for_level(level)
    lo = XP_MIN
    hi = min(XP_MAX, XP_MIN + 4 + need // 20)
    hi = max(lo, min(XP_MAX, hi))
    return random.randint(lo, hi)


BUSINESSES = [
    {"id": 1, "name": "Кинотеатр «Родина»", "min_level": 3, "profit_hour": 2381, "max_lvl": 3, "image": "biz1_cinema.jpg", "alt_images": ["IMG_20261215_122138_947.jpg"]},
    {"id": 2, "name": "Отель", "min_level": 4, "profit_hour": 3747, "max_lvl": 3, "image": "biz2_hotel.jpg", "alt_images": ["IMG_20261215_122136_576.jpg"]},
    {"id": 3, "name": "Шаурма «Аурма»", "min_level": 6, "profit_hour": 4550, "max_lvl": 3, "image": "biz3_shaurma.jpg", "alt_images": ["IMG_20261215_122134_241.jpg"]},
    {"id": 4, "name": "Пункт Wildberries", "min_level": 8, "profit_hour": 9637, "max_lvl": 3, "image": "biz4_wb.jpg", "alt_images": ["IMG_20261215_122127_643.jpg"]},
    {"id": 5, "name": "Пункт Ozon", "min_level": 10, "profit_hour": 11618, "max_lvl": 3, "image": "biz5_ozon.jpg", "alt_images": ["IMG_20261215_122125_858.jpg"]},
]

PROFESSIONS = [
    "Дворник",
    "Курьер",
    "Продавец",
    "Таксист",
    "Охранник",
    "Повар",
    "Строитель",
    "Менеджер",
    "Программист",
    "Бизнесмен",
]


DEFAULT_DONATE_PACKS = [
    {"id": 1, "stars": 25, "rubles": 1000, "title": "Start"},
    {"id": 2, "stars": 50, "rubles": 2500, "title": "Mini"},
    {"id": 3, "stars": 100, "rubles": 6000, "title": "Standard"},
    {"id": 4, "stars": 250, "rubles": 18000, "title": "Plus"},
    {"id": 5, "stars": 500, "rubles": 40000, "title": "Pro"},
    {"id": 6, "stars": 1000, "rubles": 90000, "title": "Maxi"},
    {"id": 7, "stars": 2500, "rubles": 250000, "title": "Ultra"},
]



def _find_biz_image(biz: dict) -> Path:
    names = [biz["image"]] + list(biz.get("alt_images") or [])
    roots = [ASSETS, Path(__file__).resolve().parent, Path.cwd(), Path(__file__).resolve().parent / "assets"]
    for name in names:
        for root in roots:
            cand = root / name
            if cand.is_file():
                return cand
    for name in names:
        for root in (Path(__file__).resolve().parent, Path.cwd()):
            if root.is_dir():
                for cand in root.rglob(name):
                    if cand.is_file():
                        return cand
    return ASSETS / biz["image"]

EMOJI_POOL = [
    "🏠", "🌻", "🌍", "🗑", "🌿", "🖼", "🌾", "🍂", "🍃",
    "☁️", "🌳", "🌺", "🌹", "🌷", "🌼", "🌲", "🌴", "🌵",
    "🍀", "🍁", "🪴", "🌱", "⭐", "🔥", "💧", "⚡️", "🍎",
    "🚗", "🚲", "✈️", "🐶", "🐱", "🐭", "🐸", "🐝", "🐛",
]

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
router = Router()

active_shifts: dict[int, dict] = {}
notify_tasks: dict[int, asyncio.Task] = {}
active_crashes: dict[int, dict] = {}
crash_awaiting_bet: set[int] = set()
mines_games: dict[int, dict] = {}
mines_awaiting_bet: set[int] = set()
tower_games: dict[int, dict] = {}
tower_awaiting_bet: set[int] = set()
promo_awaiting: set[int] = set()
admin_sessions: set[int] = set()
admin_states: dict[int, dict] = {}
bot_instance: Bot | None = None


class DB:
    def __init__(self):
        self.conn = None

    async def connect(self):
        self.conn = await aiosqlite.connect(DB_PATH)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                balance INTEGER DEFAULT 500,
                level INTEGER DEFAULT 1,
                xp INTEGER DEFAULT 0,
                profession TEXT DEFAULT 'Дворник',
                cooldown_until REAL DEFAULT 0,
                created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS user_business (
                user_id INTEGER NOT NULL,
                business_id INTEGER NOT NULL,
                biz_level INTEGER DEFAULT 1,
                last_collect REAL DEFAULT 0,
                PRIMARY KEY (user_id, business_id)
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            CREATE TABLE IF NOT EXISTS promocodes (
                code TEXT PRIMARY KEY,
                reward INTEGER NOT NULL,
                uses_left INTEGER NOT NULL,
                created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS promo_activations (
                user_id INTEGER NOT NULL,
                code TEXT NOT NULL,
                PRIMARY KEY (user_id, code)
            );
            CREATE TABLE IF NOT EXISTS business_rates (
                business_id INTEGER PRIMARY KEY,
                profit_hour INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS donate_packs (
                id INTEGER PRIMARY KEY,
                stars INTEGER NOT NULL,
                rubles INTEGER NOT NULL,
                title TEXT NOT NULL,
                active INTEGER DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS donate_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                pack_id INTEGER,
                stars INTEGER NOT NULL,
                rubles INTEGER NOT NULL,
                payload TEXT,
                created_at TEXT
            );
        """)
        for col_sql in [
            "ALTER TABLE users ADD COLUMN last_bonus REAL DEFAULT 0",
            "ALTER TABLE users ADD COLUMN referrer_id INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN ref_balance INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN ref_total INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN ref_count INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN is_banned INTEGER DEFAULT 0",
        ]:
            try:
                await self.conn.execute(col_sql)
            except Exception:
                pass
        defaults = {
            "bonus_amount": "850",
            "ref_reg_bonus": "1500",
            "ref_lvl_bonus": "5000",
            "ref_work_pct": "1",
            "admin_pwd_disabled": "0",
        }
        for k, v in defaults.items():
            await self.conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
        for b in BUSINESSES:
            await self.conn.execute(
                "INSERT OR IGNORE INTO business_rates (business_id, profit_hour) VALUES (?, ?)",
                (b["id"], b["profit_hour"]),
            )
        for pack in DEFAULT_DONATE_PACKS:
            await self.conn.execute(
                "INSERT OR IGNORE INTO donate_packs (id, stars, rubles, title, active) VALUES (?, ?, ?, ?, 1)",
                (pack["id"], pack["stars"], pack["rubles"], pack["title"]),
            )
            await self.conn.execute(
                "UPDATE donate_packs SET title = ? WHERE id = ? AND title != ?",
                (pack["title"], pack["id"], pack["title"]),
            )
        await self.conn.commit()

    async def close(self):
        if self.conn:
            await self.conn.close()

    async def get_or_create(self, user_id, username, first_name, referrer_id: int = 0):
        async with self.conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if row:
            await self.conn.execute(
                "UPDATE users SET username = ?, first_name = ? WHERE user_id = ?",
                (username, first_name, user_id),
            )
            await self.conn.commit()
            async with self.conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur:
                return dict(await cur.fetchone())
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        valid_ref = 0
        if referrer_id and referrer_id != user_id:
            if await self.get(referrer_id):
                valid_ref = referrer_id
        await self.conn.execute(
            "INSERT INTO users (user_id, username, first_name, balance, level, xp, profession, created_at, referrer_id) VALUES (?, ?, ?, ?, 1, 0, 'Дворник', ?, ?)",
            (user_id, username, first_name, START_BALANCE, now, valid_ref),
        )
        if valid_ref:
            reg_bonus = int(await self.get_setting("ref_reg_bonus", "1500"))
            await self.conn.execute(
                "UPDATE users SET ref_count = ref_count + 1, ref_balance = ref_balance + ?, ref_total = ref_total + ? WHERE user_id = ?",
                (reg_bonus, reg_bonus, valid_ref),
            )
            if bot_instance is not None:
                try:
                    await bot_instance.send_message(
                        valid_ref,
                        f"🎉 По вашей реферальной ссылке зарегистрировался новый игрок!\n"
                        f"💰 На реферальный баланс начислено: <b>+{fmt_money(reg_bonus)} ₽</b>",
                    )
                except Exception:
                    pass
        await self.conn.commit()
        async with self.conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur:
            return dict(await cur.fetchone())

    async def get_setting(self, key: str, default: str = "") -> str:
        async with self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)) as cur:
            row = await cur.fetchone()
            return row["value"] if row and row["value"] is not None else default

    async def set_setting(self, key: str, value: str):
        await self.conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        await self.conn.commit()

    async def get_biz_profit(self, business_id: int) -> int:
        async with self.conn.execute(
            "SELECT profit_hour FROM business_rates WHERE business_id = ?",
            (business_id,),
        ) as cur:
            row = await cur.fetchone()
        if row:
            return int(row["profit_hour"])
        meta = next((b for b in BUSINESSES if b["id"] == business_id), None)
        return int(meta["profit_hour"]) if meta else 0

    async def set_biz_profit(self, business_id: int, profit_hour: int):
        await self.conn.execute(
            "INSERT INTO business_rates (business_id, profit_hour) VALUES (?, ?) ON CONFLICT(business_id) DO UPDATE SET profit_hour = excluded.profit_hour",
            (business_id, profit_hour),
        )
        await self.conn.commit()

    async def find_user(self, query: str):
        q = query.strip()
        if q.isdigit():
            return await self.get(int(q))
        uname = q.lstrip("@")
        async with self.conn.execute(
            "SELECT * FROM users WHERE LOWER(username) = LOWER(?)",
            (uname,),
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

    async def set_banned(self, user_id: int, banned: bool):
        await self.conn.execute("UPDATE users SET is_banned = ? WHERE user_id = ?", (1 if banned else 0, user_id))
        await self.conn.commit()

    async def set_last_bonus(self, user_id: int, ts: float):
        await self.conn.execute("UPDATE users SET last_bonus = ? WHERE user_id = ?", (ts, user_id))
        await self.conn.commit()

    async def add_ref_earning(self, referrer_id: int, amount: int):
        if referrer_id and amount > 0:
            await self.conn.execute(
                "UPDATE users SET ref_balance = ref_balance + ?, ref_total = ref_total + ? WHERE user_id = ?",
                (amount, amount, referrer_id),
            )
            await self.conn.commit()

    async def withdraw_ref_balance(self, user_id: int) -> int:
        user = await self.get(user_id)
        if not user:
            return 0
        amt = int(user.get("ref_balance") or 0)
        if amt <= 0:
            return 0
        await self.conn.execute(
            "UPDATE users SET ref_balance = 0, balance = balance + ? WHERE user_id = ?",
            (amt, user_id),
        )
        await self.conn.commit()
        return amt

    async def get_stats(self) -> dict:
        async with self.conn.execute("SELECT COUNT(*) AS cnt, COALESCE(SUM(balance), 0) AS total_bal FROM users") as cur:
            u = await cur.fetchone()
        async with self.conn.execute("SELECT COUNT(*) AS cnt FROM promocodes WHERE uses_left > 0") as cur:
            pr = await cur.fetchone()
        return {
            "users": int(u["cnt"]),
            "total_balance": int(u["total_bal"]),
            "active_promos": int(pr["cnt"]),
        }

    async def get_all_user_ids(self) -> list[int]:
        async with self.conn.execute("SELECT user_id FROM users WHERE COALESCE(is_banned, 0) = 0") as cur:
            return [int(r["user_id"]) for r in await cur.fetchall()]

    async def create_promo(self, code: str, reward: int, uses: int):
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        await self.conn.execute(
            "INSERT INTO promocodes (code, reward, uses_left, created_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(code) DO UPDATE SET reward = excluded.reward, uses_left = excluded.uses_left, created_at = excluded.created_at",
            (code.strip(), reward, uses, now),
        )
        await self.conn.commit()

    async def list_promos(self) -> list[dict]:
        async with self.conn.execute("SELECT * FROM promocodes ORDER BY created_at DESC") as cur:
            return [dict(r) for r in await cur.fetchall()]

    async def delete_promo(self, code: str):
        await self.conn.execute("DELETE FROM promocodes WHERE code = ?", (code,))
        await self.conn.execute("DELETE FROM promo_activations WHERE code = ?", (code,))
        await self.conn.commit()

    async def activate_promo(self, user_id: int, raw_code: str) -> tuple[str, int]:
        code_clean = raw_code.strip()
        async with self.conn.execute(
            "SELECT * FROM promocodes WHERE LOWER(code) = LOWER(?)",
            (code_clean,),
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return "not_found", 0
        code_key = row["code"]
        if int(row["uses_left"]) <= 0:
            return "exhausted", 0
        async with self.conn.execute(
            "SELECT 1 FROM promo_activations WHERE user_id = ? AND code = ?",
            (user_id, code_key),
        ) as cur:
            if await cur.fetchone():
                return "already", 0
        reward = int(row["reward"])
        await self.conn.execute("UPDATE promocodes SET uses_left = uses_left - 1 WHERE code = ?", (code_key,))
        await self.conn.execute("INSERT INTO promo_activations (user_id, code) VALUES (?, ?)", (user_id, code_key))
        await self.conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (reward, user_id))
        await self.conn.commit()
        return "ok", reward

    async def list_donate_packs(self, only_active: bool = True) -> list[dict]:
        if only_active:
            sql = "SELECT * FROM donate_packs WHERE active = 1 ORDER BY stars ASC"
        else:
            sql = "SELECT * FROM donate_packs ORDER BY id ASC"
        async with self.conn.execute(sql) as cur:
            return [dict(r) for r in await cur.fetchall()]

    async def get_donate_pack(self, pack_id: int) -> dict | None:
        async with self.conn.execute("SELECT * FROM donate_packs WHERE id = ?", (pack_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

    async def update_donate_pack(self, pack_id: int, stars: int | None = None, rubles: int | None = None, title: str | None = None):
        pack = await self.get_donate_pack(pack_id)
        if not pack:
            return False
        stars_v = pack["stars"] if stars is None else stars
        rubles_v = pack["rubles"] if rubles is None else rubles
        title_v = pack["title"] if title is None else title
        await self.conn.execute(
            "UPDATE donate_packs SET stars = ?, rubles = ?, title = ? WHERE id = ?",
            (stars_v, rubles_v, title_v, pack_id),
        )
        await self.conn.commit()
        return True

    async def log_donate_payment(self, user_id: int, pack_id: int, stars: int, rubles: int, payload: str):
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        await self.conn.execute(
            "INSERT INTO donate_payments (user_id, pack_id, stars, rubles, payload, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, pack_id, stars, rubles, payload, now),
        )
        await self.conn.commit()

    async def get(self, user_id):
        async with self.conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

    async def add_balance(self, user_id, amount):
        await self.conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
        await self.conn.commit()

    async def add_xp(self, user_id, xp_gain):
        user = await self.get(user_id)
        level = int(user["level"])
        xp = int(user["xp"]) + xp_gain
        leveled = False
        while True:
            need = xp_needed_for_level(level)
            if xp >= need:
                xp -= need
                level += 1
                leveled = True
            else:
                break
        await self.conn.execute("UPDATE users SET level = ?, xp = ? WHERE user_id = ?", (level, xp, user_id))
        await self.conn.commit()
        return level, xp, leveled

    async def set_profession(self, user_id, profession: str):
        await self.conn.execute(
            "UPDATE users SET profession = ? WHERE user_id = ?",
            (profession, user_id),
        )
        await self.conn.commit()

    async def set_cooldown(self, user_id, until_ts):
        await self.conn.execute("UPDATE users SET cooldown_until = ? WHERE user_id = ?", (until_ts, user_id))
        await self.conn.commit()

    async def claim_work_notify(self, user_id: int, now_ts: float) -> bool:
        cur = await self.conn.execute(
            "UPDATE users SET cooldown_until = 0 WHERE user_id = ? AND cooldown_until > 0 AND cooldown_until <= ?",
            (user_id, now_ts),
        )
        await self.conn.commit()
        return cur.rowcount == 1

    async def has_business(self, user_id, business_id):
        async with self.conn.execute(
            "SELECT 1 FROM user_business WHERE user_id = ? AND business_id = ?",
            (user_id, business_id),
        ) as cur:
            return await cur.fetchone() is not None

    async def buy_business(self, user_id, business_id):
        if await self.has_business(user_id, business_id):
            return False
        await self.conn.execute(
            "INSERT INTO user_business (user_id, business_id, biz_level, last_collect) VALUES (?, ?, 1, ?)",
            (user_id, business_id, time.time()),
        )
        await self.conn.commit()
        return True

    async def get_user_businesses(self, user_id):
        async with self.conn.execute("SELECT * FROM user_business WHERE user_id = ?", (user_id,)) as cur:
            return [dict(r) for r in await cur.fetchall()]

    async def collect_business(self, user_id, business_id):
        async with self.conn.execute(
            "SELECT * FROM user_business WHERE user_id = ? AND business_id = ?",
            (user_id, business_id),
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return 0
        meta = next((b for b in BUSINESSES if b["id"] == business_id), None)
        if not meta:
            return 0
        now = time.time()
        last = float(row["last_collect"] or now)
        hours = max(0.0, (now - last) / 3600.0)
        biz_lvl = int(row["biz_level"] or 1)
        mult = 0.6 + 0.2 * biz_lvl
        profit_hour = await self.get_biz_profit(business_id)
        amount = int(profit_hour * hours * mult)
        await self.conn.execute(
            "UPDATE user_business SET last_collect = ? WHERE user_id = ? AND business_id = ?",
            (now, user_id, business_id),
        )
        if amount > 0:
            await self.add_balance(user_id, amount)
            u = await self.get(user_id)
            if u and int(u.get("referrer_id") or 0):
                pct = int(await self.get_setting("ref_work_pct", "1"))
                bonus = int(amount * pct / 100)
                if bonus > 0:
                    await self.add_ref_earning(int(u["referrer_id"]), bonus)
        else:
            await self.conn.commit()
        return amount


db = DB()


def user_link(user: User) -> str:
    name = (user.first_name or user.username or "Игрок").replace("<", "").replace(">", "")
    return f'<a href="tg://user?id={user.id}">{name}</a>'


def fmt_time(sec: int) -> str:
    sec = max(0, int(sec))
    m, s = divmod(sec, 60)
    return f"{m:02d}:{s:02d}"


def fmt_money(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def kb_main() -> ReplyKeyboardMarkup:
    b = ReplyKeyboardBuilder()
    b.row(KeyboardButton(text="👤 Профиль"), KeyboardButton(text="💼 Заработок"))
    b.row(KeyboardButton(text="🎮 Игры"), KeyboardButton(text="🎁 Бонус"))
    b.row(KeyboardButton(text="🎟 Промокод"), KeyboardButton(text="👥 Реферальная система"))
    b.row(KeyboardButton(text="💎 Донат"), KeyboardButton(text="👔 Профессия"))
    return b.as_markup(resize_keyboard=True)


def kb_games() -> ReplyKeyboardMarkup:
    b = ReplyKeyboardBuilder()
    b.row(KeyboardButton(text="🚀 Краш"), KeyboardButton(text="💣 Мины"))
    b.row(KeyboardButton(text="🗼 Башня"))
    b.row(KeyboardButton(text="⬅️ Меню"))
    return b.as_markup(resize_keyboard=True)


def fmt_short_money(n: int) -> str:
    if n >= 1000:
        val = f"{n / 1000:.1f}".rstrip("0").rstrip(".")
        return f"{val} тыс ₽"
    return f"{n} ₽"


def kb_crash_bets(balance: int) -> InlineKeyboardMarkup:
    if balance < 1:
        return InlineKeyboardMarkup(inline_keyboard=[])
    raw = [max(1, int(balance * 0.25)), max(1, int(balance * 0.5)), max(1, int(balance * 0.75))]
    bets = []
    for x in raw:
        x = min(balance, x)
        if x not in bets:
            bets.append(x)
    rows = []
    if len(bets) >= 2:
        rows.append([
            InlineKeyboardButton(text=f"🚀 {fmt_short_money(bets[0])}", callback_data=f"crash_bet:{bets[0]}"),
            InlineKeyboardButton(text=f"🚀 {fmt_short_money(bets[1])}", callback_data=f"crash_bet:{bets[1]}"),
        ])
        if len(bets) >= 3:
            rows.append([InlineKeyboardButton(text=f"🚀 {fmt_short_money(bets[2])}", callback_data=f"crash_bet:{bets[2]}")])
    else:
        rows.append([InlineKeyboardButton(text=f"🚀 {fmt_short_money(bets[0])}", callback_data=f"crash_bet:{bets[0]}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_earn() -> ReplyKeyboardMarkup:
    b = ReplyKeyboardBuilder()
    b.row(KeyboardButton(text="🧹 Работа"), KeyboardButton(text="📈 Бизнес"))
    b.row(KeyboardButton(text="⬅️ Меню"))
    return b.as_markup(resize_keyboard=True)


def kb_work_notify() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🧹 Работать", callback_data="work_start")]]
    )


def kb_biz_card(biz_id: int, owned: bool, page: int, total: int) -> InlineKeyboardMarkup:
    rows = []
    if not owned:
        rows.append([InlineKeyboardButton(text="✅ Приобрести", callback_data=f"biz_buy:{biz_id}")])
    else:
        rows.append([InlineKeyboardButton(text="💰 Собрать прибыль", callback_data=f"biz_collect:{biz_id}")])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="<", callback_data=f"biz_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total}", callback_data="biz_noop"))
    if page < total - 1:
        nav.append(InlineKeyboardButton(text=">", callback_data=f"biz_page:{page + 1}"))
    rows.append(nav)
    rows.append([InlineKeyboardButton(text="⬅️ Меню", callback_data="biz_close")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def make_grid(correct: str, size: int = 5) -> InlineKeyboardMarkup:
    others = [e for e in EMOJI_POOL if e != correct]
    cells = [correct] + random.sample(others, size * size - 1)
    random.shuffle(cells)
    builder = InlineKeyboardBuilder()
    for i, em in enumerate(cells):
        data = "work:ok" if em == correct else f"work:bad:{i}"
        builder.button(text=em, callback_data=data)
    builder.adjust(size)
    return builder.as_markup()


async def schedule_work_notify(user_id: int, delay: float, first_name: str):
    old = notify_tasks.pop(user_id, None)
    if old and not old.done():
        old.cancel()

    async def _job():
        me = asyncio.current_task()
        try:
            await asyncio.sleep(max(1.0, delay))
            if bot_instance is None:
                return
            user = await db.get(user_id)
            if not user:
                return
            cd_until = float(user.get("cooldown_until") or 0)
            if cd_until <= 0:
                return
            left = cd_until - time.time()
            if left > 0.5:
                if notify_tasks.get(user_id) is me:
                    notify_tasks.pop(user_id, None)
                await schedule_work_notify(user_id, left, first_name)
                return
            if not await db.claim_work_notify(user_id, time.time() + 0.5):
                return
            name = (first_name or "Игрок").replace("<", "").replace(">", "")
            try:
                await bot_instance.send_message(
                    user_id,
                    f'🔔 <a href="tg://user?id={user_id}">{name}</a>, вы можете начать новую рабочую смену.',
                    reply_markup=kb_work_notify(),
                )
            except Exception:
                logger.exception("notify failed %s", user_id)
        except asyncio.CancelledError:
            return
        finally:
            if notify_tasks.get(user_id) is me:
                notify_tasks.pop(user_id, None)

    notify_tasks[user_id] = asyncio.create_task(_job())


async def start_shift(message_or_cb, user: User):
    uid = user.id
    db_user = await db.get_or_create(uid, user.username, user.first_name)
    now = time.time()
    cd = float(db_user.get("cooldown_until") or 0)
    link = user_link(user)

    async def send(text, **kw):
        if isinstance(message_or_cb, Message):
            await message_or_cb.answer(text, **kw)
        else:
            await message_or_cb.message.answer(text, **kw)

    if isinstance(message_or_cb, CallbackQuery):
        await message_or_cb.answer()

    if now < cd:
        left = int(cd - now)
        await send(f"⏳ Начать новую смену можно через: <b>{fmt_time(left)}</b>")
        existing = notify_tasks.get(uid)
        if not existing or existing.done():
            await schedule_work_notify(uid, cd - now, user.first_name or "Игрок")
        return

    if uid in active_shifts:
        await send("Смена уже идёт — нажмите смайлик в сообщении выше.")
        return

    rounds_total = random.randint(ROUNDS_MIN, ROUNDS_MAX)
    correct = random.choice(EMOJI_POOL)
    grid = make_grid(correct, 5)
    active_shifts[uid] = {"round": 1, "total": rounds_total, "correct": correct}
    await send(
        f"🧹 {link}, рабочая смена началась!\n\n❓ Нажмите на смайлик «{correct}»:",
        reply_markup=grid,
    )


def biz_caption(user: User, page: int, owned: bool, level: int, profit_hour: int | None = None) -> str:
    biz = BUSINESSES[page]
    link = user_link(user)
    p_hour = profit_hour if profit_hour is not None else biz["profit_hour"]
    status = "✅ У вас есть" if owned else f"🔒 Нужен уровень {biz['min_level']}"
    return (
        f"📈 {link}, информация о бизнесе «{biz['name']}»:\n\n"
        f"📊 Макс. прибыль: <b>{fmt_money(p_hour)} ₽/час</b>\n"
        f"⭐ Макс. уровень прокачки: <b>{biz['max_lvl']}</b>\n"
        f"🎯 Требуемый уровень: <b>{biz['min_level']}</b> (у вас {level})\n"
        f"{status}"
    )


async def send_biz_page(target, user: User, page: int, edit_message=None):
    """edit_message — Message для листания без удаления."""
    from aiogram.types import InputMediaPhoto

    page = max(0, min(page, len(BUSINESSES) - 1))
    biz = BUSINESSES[page]
    owned = await db.has_business(user.id, biz["id"])
    db_user = await db.get(user.id)
    level = int(db_user["level"]) if db_user else 1
    profit_hour = await db.get_biz_profit(biz['id'])
    caption = biz_caption(user, page, owned, level, profit_hour)
    kb = kb_biz_card(biz["id"], owned, page, len(BUSINESSES))
    img_path = _find_biz_image(biz)

    send_text = target.answer if isinstance(target, Message) else target.message.answer
    send_photo = target.answer_photo if isinstance(target, Message) else target.message.answer_photo

    if edit_message is not None:
        try:
            if img_path.exists():
                if edit_message.photo or edit_message.document:
                    await edit_message.edit_media(
                        media=InputMediaPhoto(
                            media=FSInputFile(str(img_path)),
                            caption=caption,
                            parse_mode=ParseMode.HTML,
                        ),
                        reply_markup=kb,
                    )
                    return
                # Если прошлое сообщение было текстовым ("у вас нет бизнеса"),
                # в Telegram нельзя превратить текст в фото через edit — удаляем и шлём фото
                try:
                    await edit_message.delete()
                except Exception:
                    pass
                await send_photo(photo=FSInputFile(str(img_path)), caption=caption, reply_markup=kb)
                return

            if edit_message.photo or edit_message.caption is not None:
                await edit_message.edit_caption(caption=caption, reply_markup=kb)
                return
            await edit_message.edit_text(
                caption + "\n\n⚠️ Картинка не найдена на сервере (папка work_bot_assets).",
                reply_markup=kb,
            )
            return
        except Exception:
            logger.exception("edit biz page failed, fallback send")

    if img_path.exists():
        await send_photo(photo=FSInputFile(str(img_path)), caption=caption, reply_markup=kb)
    else:
        await send_text(
            caption + "\n\n⚠️ Картинка не найдена на сервере (папка work_bot_assets).",
            reply_markup=kb,
        )


def clear_user_inputs(uid: int):
    crash_awaiting_bet.discard(uid)
    mines_awaiting_bet.discard(uid)
    tower_awaiting_bet.discard(uid)
    promo_awaiting.discard(uid)
    admin_states.pop(uid, None)


@router.message(CommandStart())
async def cmd_start(message: Message):
    uid = message.from_user.id
    clear_user_inputs(uid)
    ref_id = 0
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) == 2:
        m = re.match(r"^(?:ref|rl|r)(\d+)$", parts[1].strip())
        if m:
            ref_id = int(m.group(1))
    user = await db.get_or_create(uid, message.from_user.username, message.from_user.first_name, referrer_id=ref_id)
    link = user_link(message.from_user)
    await message.answer(
        f"👋 Привет, {link}!\n\nТы устроился: <b>{user.get('profession') or 'Дворник'}</b>.\n"
        f"💰 Стартовый баланс: <b>{user['balance']} ₽</b>\n\nОткрой «💼 Заработок».",
        reply_markup=kb_main(),
    )


@router.message(F.text == "👤 Профиль")
async def profile(message: Message):
    crash_awaiting_bet.discard(message.from_user.id)
    mines_awaiting_bet.discard(message.from_user.id)
    tower_awaiting_bet.discard(message.from_user.id)
    user = await db.get_or_create(message.from_user.id, message.from_user.username, message.from_user.first_name)
    level = int(user["level"])
    xp = int(user["xp"])
    need = xp_needed_for_level(level)
    link = user_link(message.from_user)
    owned = await db.get_user_businesses(message.from_user.id)
    biz_line = f"\n📈 Бизнесов: <b>{len(owned)}</b>" if owned else ""
    await message.answer(
        f"👤 {link}, ваш профиль:\n\n"
        f"⭐ Уровень: <b>{level}</b> ({xp}/{need})\n"
        f"💰 Баланс: <b>{fmt_money(user['balance'])} ₽</b>\n"
        f"🧹 Профессия: <b>{user['profession']}</b>\n"
        f"🆔 ID: <code>{user['user_id']}</code>\n"
        f"📅 Дата регистрации: {user['created_at']}{biz_line}",
        reply_markup=kb_main(),
    )


@router.message(F.text == "💼 Заработок")
async def earn_menu(message: Message):
    crash_awaiting_bet.discard(message.from_user.id)
    mines_awaiting_bet.discard(message.from_user.id)
    tower_awaiting_bet.discard(message.from_user.id)
    await message.answer(f"💼 {user_link(message.from_user)}, меню заработка:", reply_markup=kb_earn())


@router.message(F.text == "⬅️ Меню")
async def back_menu(message: Message):
    crash_awaiting_bet.discard(message.from_user.id)
    mines_awaiting_bet.discard(message.from_user.id)
    tower_awaiting_bet.discard(message.from_user.id)
    await message.answer("Главное меню:", reply_markup=kb_main())


@router.message(F.text == "🧹 Работа")
async def work_btn(message: Message):
    await start_shift(message, message.from_user)


@router.callback_query(F.data == "work_start")
async def work_inline(callback: CallbackQuery):
    await start_shift(callback, callback.from_user)


@router.message(F.text == "📈 Бизнес")
async def biz_menu(message: Message):
    await db.get_or_create(message.from_user.id, message.from_user.username, message.from_user.first_name)
    link = user_link(message.from_user)
    owned = await db.get_user_businesses(message.from_user.id)
    if not owned:
        await message.answer(
            f"😐 {link}, у вас нет бизнеса.",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="🛍 Каталог бизнесов", callback_data="biz_page:0")]]
            ),
        )
    else:
        await message.answer(
            f"📈 {link}, ваши бизнесы: <b>{len(owned)}</b>",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="🛍 Каталог бизнесов", callback_data="biz_page:0")],
                    [InlineKeyboardButton(text="💰 Собрать со всех", callback_data="biz_collect_all")],
                ]
            ),
        )


@router.callback_query(F.data.startswith("biz_page:"))
async def biz_page_cb(callback: CallbackQuery):
    page = int(callback.data.split(":")[1])
    await callback.answer()
    await send_biz_page(callback, callback.from_user, page, edit_message=callback.message)


@router.callback_query(F.data == "biz_noop")
async def biz_noop(callback: CallbackQuery):
    await callback.answer()


@router.callback_query(F.data == "biz_close")
async def biz_close(callback: CallbackQuery):
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.message.answer("Меню заработка:", reply_markup=kb_earn())


@router.callback_query(F.data.startswith("biz_buy:"))
async def biz_buy(callback: CallbackQuery):
    biz_id = int(callback.data.split(":")[1])
    meta = next((b for b in BUSINESSES if b["id"] == biz_id), None)
    if not meta:
        await callback.answer("Не найден", show_alert=True)
        return
    user = await db.get_or_create(callback.from_user.id, callback.from_user.username, callback.from_user.first_name)
    if int(user["level"]) < meta["min_level"]:
        await callback.answer("У вас низкий уровень для приобретения бизнеса!", show_alert=True)
        return
    if await db.has_business(callback.from_user.id, biz_id):
        await callback.answer("Уже куплено", show_alert=True)
        return
    await db.buy_business(callback.from_user.id, biz_id)
    await callback.answer("Бизнес приобретён!", show_alert=True)
    page = next(i for i, b in enumerate(BUSINESSES) if b["id"] == biz_id)
    await send_biz_page(callback, callback.from_user, page, edit_message=callback.message)


@router.callback_query(F.data.startswith("biz_collect:"))
async def biz_collect_one(callback: CallbackQuery):
    biz_id = int(callback.data.split(":")[1])
    amount = await db.collect_business(callback.from_user.id, biz_id)
    user = await db.get(callback.from_user.id)
    if amount <= 0:
        await callback.answer("Пока нечего собирать (подождите)", show_alert=True)
        return
    await callback.answer(f"+{fmt_money(amount)} ₽", show_alert=True)
    await callback.message.answer(
        f"💰 Собрано: <b>{fmt_money(amount)} ₽</b>\nБаланс: <b>{fmt_money(user['balance'])} ₽</b>"
    )


@router.callback_query(F.data == "biz_collect_all")
async def biz_collect_all(callback: CallbackQuery):
    await callback.answer()
    owned = await db.get_user_businesses(callback.from_user.id)
    total = 0
    for row in owned:
        total += await db.collect_business(callback.from_user.id, int(row["business_id"]))
    user = await db.get(callback.from_user.id)
    if total <= 0:
        await callback.message.answer("Пока нечего собирать — прибыль капает со временем.")
        return
    await callback.message.answer(
        f"💰 Собрано со всех: <b>{fmt_money(total)} ₽</b>\nБаланс: <b>{fmt_money(user['balance'])} ₽</b>"
    )


@router.callback_query(F.data == "work:ok")
async def work_ok(callback: CallbackQuery):
    uid = callback.from_user.id
    shift = active_shifts.get(uid)
    if not shift:
        await callback.answer("Смена не активна", show_alert=True)
        return
    shift["round"] += 1
    if shift["round"] <= shift["total"]:
        correct = random.choice(EMOJI_POOL)
        shift["correct"] = correct
        await callback.message.edit_text(
            f"✅ Верно! Раунд {shift['round'] - 1}/{shift['total']}\n\n❓ Нажмите на смайлик «{correct}»:",
            reply_markup=make_grid(correct, 5),
        )
        await callback.answer()
        return

    active_shifts.pop(uid, None)
    pay = random.randint(PAY_MIN, PAY_MAX)
    user_before = await db.get(uid)
    xp_gain = xp_gain_for_level(int(user_before["level"]))
    await db.add_balance(uid, pay)
    level, xp, leveled = await db.add_xp(uid, xp_gain)
    if user_before and int(user_before.get("referrer_id") or 0):
        rid = int(user_before["referrer_id"])
        pct = int(await db.get_setting("ref_work_pct", "1"))
        w_bonus = int(pay * pct / 100)
        if w_bonus > 0:
            await db.add_ref_earning(rid, w_bonus)
        if leveled:
            lvl_bonus = int(await db.get_setting("ref_lvl_bonus", "5000"))
            if lvl_bonus > 0:
                await db.add_ref_earning(rid, lvl_bonus)
    need = xp_needed_for_level(level)
    cd = random.randint(COOLDOWN_MIN, COOLDOWN_MAX)
    await db.set_cooldown(uid, time.time() + cd)
    user = await db.get(uid)
    link = user_link(callback.from_user)
    text = (
        f"😊 {link}, смена завершена!\n\n"
        f"💰 Баланс: <b>{fmt_money(user['balance'])} ₽</b>\n"
        f"⭐ Уровень: <b>{level}</b> ({xp}/{need}) <b>+{xp_gain} exp</b>"
    )
    if leveled:
        text += "\n\n🎉 Новый уровень!"
    text += f"\n\n⏳ Следующая смена через: <b>{fmt_time(cd)}</b>"
    await callback.message.edit_text(text)
    await callback.answer()
    await schedule_work_notify(uid, cd, callback.from_user.first_name or "Игрок")


@router.callback_query(F.data.startswith("work:bad"))
async def work_bad(callback: CallbackQuery):
    uid = callback.from_user.id
    shift = active_shifts.pop(uid, None)
    if not shift:
        await callback.answer("Смена уже завершена", show_alert=True)
        return
    cd = random.randint(COOLDOWN_MIN, COOLDOWN_MAX)
    await db.set_cooldown(uid, time.time() + cd)
    link = user_link(callback.from_user)
    await callback.message.edit_text(
        f"😔 {link}, к сожалению, вы нажали на неверный смайлик.\n"
        f"Рабочая смена завершена\n\n⏳ Начать новую смену можно через: <b>{fmt_time(cd)}</b>"
    )
    await callback.answer()
    await schedule_work_notify(uid, cd, callback.from_user.first_name or "Игрок")



@router.message(F.text == "🎮 Игры")
async def games_menu(message: Message):
    clear_user_inputs(message.from_user.id)
    await db.get_or_create(message.from_user.id, message.from_user.username, message.from_user.first_name)
    kb = kb_games() if message.chat.type == "private" else None
    await message.answer(f"🎮 {user_link(message.from_user)}, меню игр:", reply_markup=kb)


@router.message(F.text.regexp(r"(?i)^краш\s+\d+$"))
async def crash_bet_chat(message: Message):
    bet = int(message.text.split()[1])
    await start_crash_game(message, message.from_user, bet)


@router.message((F.text == "🚀 Краш") | F.text.regexp(r"(?i)^краш$"))
async def crash_menu(message: Message):
    uid = message.from_user.id
    user = await db.get_or_create(uid, message.from_user.username, message.from_user.first_name)
    mines_awaiting_bet.discard(uid)
    tower_awaiting_bet.discard(uid)
    crash_awaiting_bet.add(uid)
    balance = int(user["balance"])
    await message.answer(
        f"🎮 {user_link(message.from_user)}, добро пожаловать в игру <b>Краш</b>!\n\n"
        f"🎯 <i>После ставки множитель начинает расти, увеличивая выигрыш. "
        f"Игра может завершиться в любой момент. Успейте нажать «ЗАБРАТЬ» до краша — иначе ставка сгорает.</i>\n\n"
        f"💰 Ваш баланс: <b>{fmt_money(balance)} ₽</b>\n"
        f"✏️ Выберите ставку на клавиатуре или введите в новом сообщении:",
        reply_markup=kb_crash_bets(balance),
    )


async def _run_crash_flight(uid: int):
    state = active_crashes.get(uid)
    if not state:
        return
    msg: Message = state["msg"]
    bet: int = state["bet"]
    crash_at: float = state["crash_at"]
    try:
        while not state["finished"] and not state["cashed_out"]:
            await asyncio.sleep(0.85)
            if state["finished"] or state["cashed_out"]:
                return
            mult = state["mult"]
            step = max(0.03, round(mult * 0.08, 2))
            mult = round(mult + step, 2)
            state["mult"] = mult

            if mult >= crash_at:
                state["finished"] = True
                active_crashes.pop(uid, None)
                user_row = await db.get(uid)
                bal = int(user_row["balance"]) if user_row else 0
                try:
                    await msg.edit_text(
                        f"💥 <b>БУМ! Ракета взорвалась на x{crash_at:.2f}</b>\n"
                        f"😢 <i>Вы проиграли {fmt_money(bet)} ₽</i>\n\n"
                        f"💰 Баланс: <b>{fmt_money(bal)} ₽</b>",
                        reply_markup=kb_crash_bets(bal),
                    )
                except Exception:
                    logger.exception("crash boom edit failed")
                return

            payout = int(round(bet * mult))
            kb = InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text=f"🛑 Забрать [x{mult:.2f}]", callback_data="crash_cashout")]]
            )
            try:
                await msg.edit_text(
                    f"🚀 <b>Ракета взлетает...</b>\n"
                    f"📈 Множитель: <b>x{mult:.2f}</b>\n"
                    f"💸 Забрать сейчас: <b>{fmt_money(payout)} ₽</b>\n\n"
                    f"🛑 <i>Нажмите «ЗАБРАТЬ», чтобы остановиться и получить выигрыш!</i>",
                    reply_markup=kb,
                )
            except Exception:
                pass
    except asyncio.CancelledError:
        return


async def start_crash_game(target, user: User, bet: int):
    uid = user.id
    db_user = await db.get_or_create(uid, user.username, user.first_name)
    balance = int(db_user["balance"])
    send = target.answer if isinstance(target, Message) else target.message.answer

    if uid in active_crashes:
        if isinstance(target, CallbackQuery):
            await target.answer("Ракета уже летит!", show_alert=True)
        else:
            await send("🚀 Ракета уже в полёте — нажмите «Забрать» в сообщении выше!")
        return

    if bet < 1:
        if isinstance(target, CallbackQuery):
            await target.answer("Минимальная ставка: 1 ₽", show_alert=True)
        else:
            await send("❌ Минимальная ставка: <b>1 ₽</b>")
        return

    if bet > balance:
        if isinstance(target, CallbackQuery):
            await target.answer(f"Недостаточно средств (баланс: {fmt_money(balance)} ₽)", show_alert=True)
        else:
            await send(f"❌ Недостаточно средств! Ваш баланс: <b>{fmt_money(balance)} ₽</b>")
        return

    if isinstance(target, CallbackQuery):
        await target.answer()

    await db.add_balance(uid, -bet)
    r = random.random()
    if r < 0.04:
        crash_at = 1.01
    else:
        crash_at = min(25.0, max(1.02, round(0.97 / (1.0 - r), 2)))

    mult = 1.01
    payout = int(round(bet * mult))
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=f"🛑 Забрать [x{mult:.2f}]", callback_data="crash_cashout")]]
    )
    msg = await send(
        f"🚀 <b>Ракета взлетает...</b>\n"
        f"📈 Множитель: <b>x{mult:.2f}</b>\n"
        f"💸 Забрать сейчас: <b>{fmt_money(payout)} ₽</b>\n\n"
        f"🛑 <i>Нажмите «ЗАБРАТЬ», чтобы остановиться и получить выигрыш!</i>",
        reply_markup=kb,
    )
    state = {
        "bet": bet,
        "mult": mult,
        "crash_at": crash_at,
        "cashed_out": False,
        "finished": False,
        "msg": msg,
        "task": None,
    }
    active_crashes[uid] = state
    state["task"] = asyncio.create_task(_run_crash_flight(uid))


@router.callback_query(F.data.startswith("crash_bet:"))
async def crash_bet_cb(callback: CallbackQuery):
    bet = int(callback.data.split(":")[1])
    await start_crash_game(callback, callback.from_user, bet)


@router.callback_query(F.data == "crash_cashout")
async def crash_cashout_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    state = active_crashes.get(uid)
    if not state or state["finished"] or state["cashed_out"]:
        await callback.answer("Игра уже завершена", show_alert=True)
        return
    state["cashed_out"] = True
    state["finished"] = True
    active_crashes.pop(uid, None)
    task = state.get("task")
    if task and not task.done():
        task.cancel()

    mult = state["mult"]
    bet = state["bet"]
    crash_at = state["crash_at"]
    win = int(round(bet * mult))
    await db.add_balance(uid, win)
    user_row = await db.get(uid)
    bal = int(user_row["balance"]) if user_row else 0
    await callback.answer(f"+{fmt_money(win)} ₽ (x{mult:.2f})")
    await callback.message.edit_text(
        f"🎯 {user_link(callback.from_user)}, вы успели забрать на <b>x{mult:.2f}</b>\n"
        f"😊 <i>Ваш выигрыш: {fmt_money(win)} ₽</i>\n\n"
        f"💰 Баланс: <b>{fmt_money(bal)} ₽</b>\n"
        f"🚀 <i>Ракета взорвалась на x{crash_at:.2f}</i>",
        reply_markup=kb_crash_bets(bal),
    )


def mines_mult(opened: int) -> float:
    return round(1.0 + opened * 0.18, 2)


def create_mines_board() -> set[tuple[int, int]]:
    bombs: set[tuple[int, int]] = set()
    while len(bombs) < MINES_BOMBS:
        bombs.add((random.randint(0, MINES_SIZE - 1), random.randint(0, MINES_SIZE - 1)))
    return bombs


def kb_mines_board(game: dict) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for i in range(MINES_SIZE):
        row = []
        for j in range(MINES_SIZE):
            if (i, j) in game["opened"]:
                row.append(InlineKeyboardButton(text="✅", callback_data="mines_none"))
            else:
                row.append(InlineKeyboardButton(text="❓", callback_data=f"mcell:{i}:{j}"))
        b.row(*row)
    if game.get("alive"):
        b.row(InlineKeyboardButton(text="🧾 Забрать выигрыш", callback_data="mcashout"))
    return b.as_markup()


@router.message((F.text == "💣 Мины") | F.text.regexp(r"(?i)^мины$"))
async def mines_menu(message: Message):
    uid = message.from_user.id
    crash_awaiting_bet.discard(uid)
    tower_awaiting_bet.discard(uid)
    mines_awaiting_bet.add(uid)
    user = await db.get_or_create(uid, message.from_user.username, message.from_user.first_name)
    kb = kb_games() if message.chat.type == "private" else None
    await message.answer(
        f"💣 {user_link(message.from_user)}, игра в минное поле!\n"
        f"Минимальная ставка от <b>{MINES_MIN_BET} ₽</b>.\n"
        f"💰 Ваш баланс: <b>{fmt_money(int(user['balance']))} ₽</b>\n\n"
        f"✏️ Введите сумму ставки (например: <code>50</code> или <code>мины 50</code>):",
        reply_markup=kb,
    )


async def start_mines_game(message: Message, amount: int):
    uid = message.from_user.id
    if amount < MINES_MIN_BET:
        await message.answer(f"Минимальная ставка {MINES_MIN_BET} ₽")
        return
    user = await db.get_or_create(uid, message.from_user.username, message.from_user.first_name)
    if int(user["balance"]) < amount:
        await message.answer(f"❌ Недостаточно средств! Ваш баланс: <b>{fmt_money(int(user['balance']))} ₽</b>")
        return
    await db.add_balance(uid, -amount)
    bombs = create_mines_board()
    mines_games[uid] = {
        "bombs": bombs,
        "opened": set(),
        "bet": amount,
        "alive": True,
        "chat_id": message.chat.id,
    }
    mines_awaiting_bet.discard(uid)
    mult = mines_mult(0)
    win0 = int(amount * mult)
    mult_str = str(mult).replace(".", ",")
    name = user_link(message.from_user)
    await message.answer(
        f"{name}, вы начали игру минное поле!\n"
        f"💰 Ставка: {fmt_money(amount)} ₽\n"
        f"🧾 Выигрыш: x{mult_str} | {fmt_money(win0)} ₽",
        reply_markup=kb_mines_board(mines_games[uid]),
    )


@router.message(F.text.regexp(r"(?i)^мины\s+\d+$"))
async def mines_bet_chat(message: Message):
    try:
        amount = int(message.text.split()[1])
    except Exception:
        return
    await start_mines_game(message, amount)


@router.callback_query(F.data == "mines_none")
async def mines_none(callback: CallbackQuery):
    await callback.answer()


@router.callback_query(F.data == "mcashout")
async def mines_cashout(callback: CallbackQuery):
    uid = callback.from_user.id
    game = mines_games.get(uid)
    if not game or not game.get("alive"):
        await callback.answer("Игра окончена", show_alert=True)
        return
    opened = len(game["opened"])
    mult = mines_mult(opened)
    win = int(game["bet"] * mult)
    game["alive"] = False
    await db.add_balance(uid, win)
    name = user_link(callback.from_user)
    await callback.message.edit_text(f"💰 {name} забрал {fmt_money(win)} ₽!")
    await callback.answer()


@router.callback_query(F.data.startswith("mcell:"))
async def mines_cell(callback: CallbackQuery):
    uid = callback.from_user.id
    game = mines_games.get(uid)
    if not game or not game.get("alive"):
        await callback.answer("Игра окончена", show_alert=True)
        return
    _, i_s, j_s = callback.data.split(":")
    pos = (int(i_s), int(j_s))
    if pos in game["opened"]:
        await callback.answer()
        return
    if pos in game["bombs"]:
        game["alive"] = False
        b = InlineKeyboardBuilder()
        for x in range(MINES_SIZE):
            row = []
            for y in range(MINES_SIZE):
                if (x, y) in game["bombs"]:
                    row.append(InlineKeyboardButton(text="💣", callback_data="mines_none"))
                elif (x, y) in game["opened"]:
                    row.append(InlineKeyboardButton(text="✅", callback_data="mines_none"))
                else:
                    row.append(InlineKeyboardButton(text="·", callback_data="mines_none"))
            b.row(*row)
        await callback.message.edit_text("💥 Вы проиграли!", reply_markup=b.as_markup())
        await callback.answer()
        return

    game["opened"].add(pos)
    opened = len(game["opened"])
    mult = mines_mult(opened)
    win = int(game["bet"] * mult)
    mult_str = str(mult).replace(".", ",")
    name = user_link(callback.from_user)
    await callback.message.edit_text(
        f"{name}, игра идёт!\n"
        f"💰 Ставка: {fmt_money(game['bet'])} ₽\n"
        f"🧾 Выигрыш: x{mult_str} | {fmt_money(win)} ₽",
        reply_markup=kb_mines_board(game),
    )
    await callback.answer()


def kb_tower_bets(balance: int) -> InlineKeyboardMarkup:
    if balance < 1:
        return InlineKeyboardMarkup(inline_keyboard=[])
    raw = [max(1, int(balance * 0.25)), max(1, int(balance * 0.5)), max(1, int(balance * 0.75))]
    bets = []
    for x in raw:
        x = min(balance, x)
        if x not in bets:
            bets.append(x)
    rows = []
    if len(bets) >= 2:
        rows.append([
            InlineKeyboardButton(text=f"🗼 {fmt_short_money(bets[0])}", callback_data=f"tower_bet:{bets[0]}"),
            InlineKeyboardButton(text=f"🗼 {fmt_short_money(bets[1])}", callback_data=f"tower_bet:{bets[1]}"),
        ])
        if len(bets) >= 3:
            rows.append([InlineKeyboardButton(text=f"🗼 {fmt_short_money(bets[2])}", callback_data=f"tower_bet:{bets[2]}")])
    else:
        rows.append([InlineKeyboardButton(text=f"🗼 {fmt_short_money(bets[0])}", callback_data=f"tower_bet:{bets[0]}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_tower_board(game: dict) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    cur = game["level"]
    alive = game["alive"]
    boom_pos = game.get("boom")
    blank = "\u2800"

    for r in range(TOWER_LEVELS):
        row = []
        bomb_col = game["bombs"][r]
        picked_col = game["picks"].get(r)
        for c in range(TOWER_COLS):
            if not alive:
                if boom_pos == (r, c):
                    row.append(InlineKeyboardButton(text="💥", callback_data="tower_none"))
                elif r < cur:
                    if c == bomb_col:
                        row.append(InlineKeyboardButton(text="💣", callback_data="tower_none"))
                    elif c == picked_col:
                        row.append(InlineKeyboardButton(text="💸", callback_data="tower_none"))
                    else:
                        row.append(InlineKeyboardButton(text=blank, callback_data="tower_none"))
                else:
                    row.append(InlineKeyboardButton(text=blank, callback_data="tower_none"))
            else:
                if r < cur:
                    if c == bomb_col:
                        row.append(InlineKeyboardButton(text="💣", callback_data="tower_none"))
                    elif c == picked_col:
                        row.append(InlineKeyboardButton(text="💸", callback_data="tower_none"))
                    else:
                        row.append(InlineKeyboardButton(text=blank, callback_data="tower_none"))
                elif r == cur:
                    row.append(InlineKeyboardButton(text="» ❓ «", callback_data=f"tower_pick:{r}:{c}"))
                else:
                    row.append(InlineKeyboardButton(text=blank, callback_data="tower_none"))
        b.row(*row)

    if alive and cur > 0:
        mult = TOWER_MULTS[cur - 1]
        b.row(InlineKeyboardButton(text=f"✅ Забрать [x{mult:.2f}]", callback_data="tower_cashout"))
    elif not alive:
        b.row(InlineKeyboardButton(text="▶️ Начать новую игру", callback_data="tower_new"))
    return b.as_markup()


def tower_play_text(user: User, game: dict) -> str:
    link = user_link(user)
    cur = game["level"]
    if cur == 0:
        status_line = "💸 <i>Забрать пока нельзя — откройте хотя бы 1 уровень</i>"
    else:
        mult = TOWER_MULTS[cur - 1]
        win = int(game["bet"] * mult)
        status_line = f"💸 Забрать: <b>{fmt_money(win)} ₽ (x{mult:.2f})</b>"
    return (
        f"🗼 {link}, вы спускаетесь по башне!\n\n"
        f"📍 Уровень: <b>{cur + 1} / {TOWER_LEVELS}</b>\n"
        f"{status_line}\n\n"
        f"🔒 <i>Выберите <b>одну ячейку</b> на этом уровне, чтобы продолжить путь...</i>"
    )


@router.message(F.text.regexp(r"(?i)^башня\s+\d+$"))
async def tower_bet_chat(message: Message):
    bet = int(message.text.split()[1])
    await start_tower_game(message, message.from_user, bet)


@router.message((F.text == "🗼 Башня") | F.text.regexp(r"(?i)^башня$"))
async def tower_menu(message: Message):
    uid = message.from_user.id
    crash_awaiting_bet.discard(uid)
    mines_awaiting_bet.discard(uid)
    tower_awaiting_bet.add(uid)
    user = await db.get_or_create(uid, message.from_user.username, message.from_user.first_name)
    balance = int(user["balance"])
    await message.answer(
        f"🗼 {user_link(message.from_user)}, добро пожаловать в игру <b>Башня</b>!\n\n"
        f"🎯 <i>Ваша цель — пройти как можно ниже по этажам башни.\n"
        f"На каждом уровне — <b>3 ячейки</b>, но только <b>2 безопасны</b>.</i>\n\n"
        f"💰 Баланс: <b>{fmt_money(balance)} ₽</b>\n"
        f"✏️ Выберите ставку на клавиатуре или введите в новом сообщении:",
        reply_markup=kb_tower_bets(balance),
    )


async def start_tower_game(target, user: User, bet: int):
    uid = user.id
    db_user = await db.get_or_create(uid, user.username, user.first_name)
    balance = int(db_user["balance"])
    send = target.answer if isinstance(target, Message) else target.message.answer

    if bet < 1:
        if isinstance(target, CallbackQuery):
            await target.answer("Минимальная ставка: 1 ₽", show_alert=True)
        else:
            await send("❌ Минимальная ставка: <b>1 ₽</b>")
        return

    if bet > balance:
        if isinstance(target, CallbackQuery):
            await target.answer(f"Недостаточно средств (баланс: {fmt_money(balance)} ₽)", show_alert=True)
        else:
            await send(f"❌ Недостаточно средств! Ваш баланс: <b>{fmt_money(balance)} ₽</b>")
        return

    if isinstance(target, CallbackQuery):
        await target.answer()

    await db.add_balance(uid, -bet)
    game = {
        "bet": bet,
        "level": 0,
        "bombs": [random.randint(0, TOWER_COLS - 1) for _ in range(TOWER_LEVELS)],
        "picks": {},
        "alive": True,
        "boom": None,
    }
    tower_games[uid] = game
    await send(tower_play_text(user, game), reply_markup=kb_tower_board(game))


@router.callback_query(F.data == "tower_none")
async def tower_none_cb(callback: CallbackQuery):
    await callback.answer()


@router.callback_query(F.data == "tower_new")
async def tower_new_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    crash_awaiting_bet.discard(uid)
    mines_awaiting_bet.discard(uid)
    tower_awaiting_bet.add(uid)
    user = await db.get_or_create(uid, callback.from_user.username, callback.from_user.first_name)
    balance = int(user["balance"])
    await callback.answer()
    await callback.message.answer(
        f"✏️ {user_link(callback.from_user)}, выберите ставку на клавиатуре или введите в новом сообщении:\n\n"
        f"💰 Баланс: <b>{fmt_money(balance)} ₽</b>",
        reply_markup=kb_tower_bets(balance),
    )


@router.callback_query(F.data.startswith("tower_bet:"))
async def tower_bet_cb(callback: CallbackQuery):
    bet = int(callback.data.split(":")[1])
    await start_tower_game(callback, callback.from_user, bet)


@router.callback_query(F.data == "tower_cashout")
async def tower_cashout_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    game = tower_games.get(uid)
    if not game or not game.get("alive") or game["level"] <= 0:
        await callback.answer("Нечего забирать", show_alert=True)
        return
    passed = game["level"]
    mult = TOWER_MULTS[passed - 1]
    win = int(game["bet"] * mult)
    game["alive"] = False
    await db.add_balance(uid, win)
    user_row = await db.get(uid)
    bal = int(user_row["balance"]) if user_row else 0
    await callback.answer(f"+{fmt_money(win)} ₽ (x{mult:.2f})")
    await callback.message.edit_text(
        f"🗼 {user_link(callback.from_user)}, вы решили остановиться на <b>{passed}</b> уровне. 🏁\n\n"
        f"➕ Выигрыш: <b>{fmt_money(win)} ₽ (x{mult:.2f})</b>\n"
        f"💰 Баланс: <b>{fmt_money(bal)} ₽</b>",
        reply_markup=kb_tower_bets(bal),
    )


@router.callback_query(F.data.startswith("tower_pick:"))
async def tower_pick_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    game = tower_games.get(uid)
    if not game or not game.get("alive"):
        await callback.answer("Игра уже завершена", show_alert=True)
        return
    _, r_s, c_s = callback.data.split(":")
    r, c = int(r_s), int(c_s)
    if r != game["level"]:
        await callback.answer("Выберите ячейку на текущем уровне", show_alert=True)
        return

    if c == game["bombs"][r]:
        game["alive"] = False
        game["boom"] = (r, c)
        user_row = await db.get(uid)
        bal = int(user_row["balance"]) if user_row else 0
        await callback.answer("💥 Бум!")
        await callback.message.edit_text(
            f"💥 {user_link(callback.from_user)}, вы взорвались на <b>{r + 1}</b> уровне башни...\n\n"
            f"➖ Проигрыш: <b>{fmt_money(game['bet'])} ₽</b>\n"
            f"💰 Баланс: <b>{fmt_money(bal)} ₽</b>",
            reply_markup=kb_tower_board(game),
        )
        return

    game["picks"][r] = c
    game["level"] += 1
    if game["level"] >= TOWER_LEVELS:
        mult = TOWER_MULTS[-1]
        win = int(game["bet"] * mult)
        game["alive"] = False
        await db.add_balance(uid, win)
        user_row = await db.get(uid)
        bal = int(user_row["balance"]) if user_row else 0
        await callback.answer(f"🏆 Башня пройдена! +{fmt_money(win)} ₽")
        await callback.message.edit_text(
            f"🏆 {user_link(callback.from_user)}, вы прошли всю башню до <b>{TOWER_LEVELS}</b> уровня! 🏁\n\n"
            f"➕ Выигрыш: <b>{fmt_money(win)} ₽ (x{mult:.2f})</b>\n"
            f"💰 Баланс: <b>{fmt_money(bal)} ₽</b>",
            reply_markup=kb_tower_bets(bal),
        )
        return

    await callback.answer()
    await callback.message.edit_text(
        tower_play_text(callback.from_user, game),
        reply_markup=kb_tower_board(game),
    )


@router.message(F.text == "🎁 Бонус")
async def bonus_btn(message: Message):
    uid = message.from_user.id
    clear_user_inputs(uid)
    user = await db.get_or_create(uid, message.from_user.username, message.from_user.first_name)
    if int(user.get("is_banned") or 0):
        await message.answer("🚫 Вы заблокированы.")
        return
    now = time.time()
    last = float(user.get("last_bonus") or 0)
    if now - last < BONUS_COOLDOWN:
        rem = int(BONUS_COOLDOWN - (now - last))
        h = rem // 3600
        m = (rem % 3600) // 60
        await message.answer(f"⏳ Бонус можно получить раз в 24 часа.\nОсталось: <b>{h} ч. {m} мин.</b>")
        return
    amount = int(await db.get_setting("bonus_amount", "850"))
    await db.set_last_bonus(uid, now)
    await db.add_balance(uid, amount)
    user_after = await db.get(uid)
    await message.answer(
        f"🎁 Поздравляем! Вы получили ежедневный бонус <b>{fmt_money(amount)} ₽</b>!\n"
        f"💰 Баланс: <b>{fmt_money(int(user_after['balance']))} ₽</b>"
    )


@router.message(F.text == "🎟 Промокод")
async def promo_btn(message: Message):
    uid = message.from_user.id
    clear_user_inputs(uid)
    user = await db.get_or_create(uid, message.from_user.username, message.from_user.first_name)
    if int(user.get("is_banned") or 0):
        await message.answer("🚫 Вы заблокированы.")
        return
    promo_awaiting.add(uid)
    await message.answer("Введите промокод:")


@router.message(F.text == "👥 Реферальная система")
async def referral_btn(message: Message):
    uid = message.from_user.id
    clear_user_inputs(uid)
    user = await db.get_or_create(uid, message.from_user.username, message.from_user.first_name)
    if int(user.get("is_banned") or 0):
        await message.answer("🚫 Вы заблокированы.")
        return
    reg_b = int(await db.get_setting("ref_reg_bonus", "1500"))
    lvl_b = int(await db.get_setting("ref_lvl_bonus", "5000"))
    pct = int(await db.get_setting("ref_work_pct", "1"))
    ref_link = f"https://t.me/{BOT_USERNAME}?start=ref{uid}"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔗 Открыть ссылку", url=ref_link)],
            [InlineKeyboardButton(text="↪️ Поделиться", switch_inline_query=f"ref{uid}")],
            [InlineKeyboardButton(text="💸 Снять баланс", callback_data="ref_withdraw")],
        ]
    )
    await message.answer(
        f"🫶 {user_link(message.from_user)}, зарабатывай, приглашая друзей:\n\n"
        f"💰 Баланс: <b>{fmt_money(int(user.get('ref_balance') or 0))} ₽</b>\n"
        f"💸 Всего заработано: <b>{fmt_money(int(user.get('ref_total') or 0))} ₽</b>\n"
        f"🧲 Приглашено друзей: <b>{int(user.get('ref_count') or 0)}</b>\n\n"
        f"🔗 <b>Твоя реферальная ссылка:</b>\n"
        f"<code>{ref_link}</code>\n\n"
        f"💡 Нажми «Открыть ссылку» или «Поделиться».\n"
        f"Если копируешь — копируй из блока выше (одной строкой).\n\n"
        f"🎁 <b>Что ты получаешь:</b>\n"
        f"• 🤑 <b>{fmt_money(reg_b)} ₽</b> — за регистрацию друга\n"
        f"• ⭐ <b>{fmt_money(lvl_b)} ₽</b> — за каждый уровень друга\n"
        f"• 🏖 <b>{pct}%</b> — с каждой зарплаты друга",
        reply_markup=kb,
        disable_web_page_preview=True,
    )

@router.inline_query()
async def ref_inline_query(query: InlineQuery):
    uid = query.from_user.id
    q = (query.query or "").strip()
    ref_code = q if re.match(r"^(?:ref|rl|r)\d+$", q) else f"ref{uid}"
    ref_link = f"https://t.me/{BOT_USERNAME}?start={ref_code}"
    result = InlineQueryResultArticle(
        id=f"ref_{uid}",
        title="🎁 Пригласить друга в бота",
        description="Отправить приглашение с кнопкой перехода",
        input_message_content=InputTextMessageContent(
            message_text=(
                f"🎮 <b>Залетай в бота и зарабатывай!</b>\n"
                f"Нажми кнопку ниже, чтобы начать 👇"
            ),
            parse_mode=ParseMode.HTML,
        ),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="🚀 Запустить бота", url=ref_link)]]
        ),
    )
    await query.answer([result], cache_time=1, is_personal=True)


@router.callback_query(F.data == "ref_withdraw")
async def ref_withdraw_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    amt = await db.withdraw_ref_balance(uid)
    if amt <= 0:
        await callback.answer("На реферальном балансе пока пусто", show_alert=True)
        return
    user = await db.get(uid)
    await callback.answer(f"Переведено +{fmt_money(amt)} ₽!", show_alert=True)
    await callback.message.answer(
        f"💸 С реферального счёта переведено: <b>{fmt_money(amt)} ₽</b>\n"
        f"💰 Основной баланс: <b>{fmt_money(int(user['balance']))} ₽</b>"
    )




@router.message(F.text == "👔 Профессия")
async def profession_menu(message: Message):
    uid = message.from_user.id
    clear_user_inputs(uid)
    user = await db.get_or_create(uid, message.from_user.username, message.from_user.first_name)
    if int(user.get("is_banned") or 0):
        await message.answer("🚫 Вы заблокированы.")
        return
    current = user.get("profession") or "Дворник"
    rows = []
    row = []
    for i, name in enumerate(PROFESSIONS):
        mark = " ✅" if name == current else ""
        row.append(InlineKeyboardButton(text=f"{name}{mark}", callback_data=f"prof_set:{i}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅️ Меню", callback_data="prof_close")])
    await message.answer(
        f"👔 <b>Профессия</b>\n\nСейчас: <b>{current}</b>\n\nВыбери профессию:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@router.callback_query(F.data == "prof_close")
async def prof_close_cb(callback: CallbackQuery):
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.message.answer("Главное меню:", reply_markup=kb_main())


@router.callback_query(F.data.startswith("prof_set:"))
async def prof_set_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    idx = int(callback.data.split(":")[1])
    if idx < 0 or idx >= len(PROFESSIONS):
        await callback.answer("Не найдено", show_alert=True)
        return
    name = PROFESSIONS[idx]
    await db.set_profession(uid, name)
    await callback.answer(f"Профессия: {name}", show_alert=True)
    rows = []
    row = []
    for i, n in enumerate(PROFESSIONS):
        mark = " ✅" if n == name else ""
        row.append(InlineKeyboardButton(text=f"{n}{mark}", callback_data=f"prof_set:{i}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅️ Меню", callback_data="prof_close")])
    try:
        await callback.message.edit_text(
            f"👔 <b>Профессия</b>\n\nСейчас: <b>{name}</b>\n\nВыбери профессию:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )
    except Exception:
        pass


# ==================== ДОНАТ (Stars → ₽) ====================

@router.message(F.text == "💎 Донат")
async def donate_menu(message: Message):
    uid = message.from_user.id
    clear_user_inputs(uid)
    user = await db.get_or_create(uid, message.from_user.username, message.from_user.first_name)
    if int(user.get("is_banned") or 0):
        await message.answer("🚫 Вы заблокированы.")
        return
    packs = await db.list_donate_packs(only_active=True)
    if not packs:
        await message.answer("Пока нет доступных тарифов.")
        return
    rows = []
    for pck in packs:
        rows.append([
            InlineKeyboardButton(
                text=f"{pck.get('title') or 'Pack'}: ⭐ {pck['stars']} → {fmt_money(int(pck['rubles']))} ₽",
                callback_data=f"donate_buy:{pck['id']}",
            )
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Меню", callback_data="donate_close")])
    text = (
        f"💎 <b>Донат</b>\n\n"
        f"Покупай виртуальные <b>₽</b> за Telegram Stars.\n"
        f"💰 Твой баланс: <b>{fmt_money(int(user['balance']))} ₽</b>\n\n"
        f"Выбери пакет:"
    )
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data == "donate_close")
async def donate_close_cb(callback: CallbackQuery):
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.message.answer("Главное меню:", reply_markup=kb_main())


@router.callback_query(F.data.startswith("donate_buy:"))
async def donate_buy_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    pack_id = int(callback.data.split(":")[1])
    pack = await db.get_donate_pack(pack_id)
    if not pack or not int(pack.get("active", 1)):
        await callback.answer("Тариф недоступен", show_alert=True)
        return
    stars = int(pack["stars"])
    rubles = int(pack["rubles"])
    title = pack.get("title") or "Донат"
    payload = f"donate:{uid}:{pack_id}:{stars}:{rubles}"
    prices = [LabeledPrice(label=f"{title}: {fmt_money(rubles)} ₽", amount=stars)]
    await callback.answer()
    try:
        await callback.message.answer_invoice(
            title=f"💎 {title}",
            description=f"Начисление {fmt_money(rubles)} ₽ на баланс в боте за {stars} Stars",
            payload=payload,
            currency="XTR",
            prices=prices,
        )
    except Exception:
        logger.exception("invoice failed")
        await callback.message.answer("❌ Не удалось создать счёт. Попробуй позже.")


@router.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_successful_payment(message: Message):
    sp = message.successful_payment
    if not sp or sp.currency != "XTR":
        return
    payload = sp.invoice_payload or ""
    parts = payload.split(":")
    uid = message.from_user.id
    pack_id = 0
    stars = int(sp.total_amount or 0)
    rubles = 0
    if len(parts) >= 5 and parts[0] == "donate":
        try:
            pack_id = int(parts[2])
            stars = int(parts[3])
            rubles = int(parts[4])
        except Exception:
            pass
    if rubles <= 0:
        packs = await db.list_donate_packs(only_active=False)
        for pck in packs:
            if int(pck["stars"]) == int(sp.total_amount or 0):
                rubles = int(pck["rubles"])
                pack_id = int(pck["id"])
                break
    if rubles <= 0:
        await message.answer("Оплата получена, но тариф не распознан. Напиши админу.")
        return
    await db.add_balance(uid, rubles)
    await db.log_donate_payment(uid, pack_id, stars, rubles, payload)
    user = await db.get(uid)
    await message.answer(
        f"✅ <b>Оплата прошла!</b>\n\n"
        f"⭐ Списано: <b>{stars}</b> Stars\n"
        f"💰 Начислено: <b>{fmt_money(rubles)} ₽</b>\n"
        f"💼 Баланс: <b>{fmt_money(int(user['balance']))} ₽</b>"
    )


@router.callback_query(F.data == "adm:donate")
async def adm_donate_cb(callback: CallbackQuery):
    if callback.from_user.id not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    packs = await db.list_donate_packs(only_active=False)
    rows = []
    for pck in packs:
        rows.append([
            InlineKeyboardButton(
                text=f"#{pck['id']} ⭐{pck['stars']} → {fmt_money(int(pck['rubles']))} ₽",
                callback_data=f"adm:donate_edit:{pck['id']}",
            )
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:main")])
    await callback.answer()
    await callback.message.edit_text(
        "💎 <b>Тарифы доната</b>\nВыбери пакет, чтобы изменить Stars или ₽:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@router.callback_query(F.data.startswith("adm:donate_edit:"))
async def adm_donate_edit_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    pack_id = int(callback.data.split(":")[2])
    pack = await db.get_donate_pack(pack_id)
    if not pack:
        await callback.answer("Не найдено", show_alert=True)
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⭐ Изменить Stars", callback_data=f"adm:donate_set:{pack_id}:stars")],
            [InlineKeyboardButton(text="💰 Изменить ₽", callback_data=f"adm:donate_set:{pack_id}:rubles")],
            [InlineKeyboardButton(text="⬅️ К тарифам", callback_data="adm:donate")],
        ]
    )
    await callback.answer()
    await callback.message.edit_text(
        f"💎 <b>Тариф #{pack_id}</b> «{pack['title']}»\n\n"
        f"⭐ Stars: <b>{pack['stars']}</b>\n"
        f"💰 ₽: <b>{fmt_money(int(pack['rubles']))}</b>\n\n"
        f"Что меняем?",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("adm:donate_set:"))
async def adm_donate_set_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    parts = callback.data.split(":")
    pack_id = int(parts[2])
    field = parts[3]
    admin_states[uid] = {"step": "donate_val", "pack_id": pack_id, "field": field}
    label = "Stars (целое число)" if field == "stars" else "сумму в ₽ (целое число)"
    await callback.answer()
    await callback.message.edit_text(
        f"✏️ Тариф #{pack_id}: введите новую {label}:",
        reply_markup=kb_admin_back(),
    )


# ==================== АДМИН-ПАНЕЛЬ ====================

def kb_admin() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📊 Статистика", callback_data="adm:stats")],
            [
                InlineKeyboardButton(text="➕ Начислить ₽", callback_data="adm:give"),
                InlineKeyboardButton(text="➖ Списать ₽", callback_data="adm:take"),
            ],
            [InlineKeyboardButton(text="👤 Найти пользователя", callback_data="adm:find")],
            [
                InlineKeyboardButton(text="🚫 Заблокировать", callback_data="adm:ban"),
                InlineKeyboardButton(text="✅ Разблокировать", callback_data="adm:unban"),
            ],
            [InlineKeyboardButton(text="📢 Рассылка", callback_data="adm:broadcast")],
            [
                InlineKeyboardButton(text="🎟 Промокоды", callback_data="adm:promos"),
                InlineKeyboardButton(text="🎁 Бонус", callback_data="adm:bonus"),
            ],
            [
                InlineKeyboardButton(text="📈 Цены бизнесов", callback_data="adm:biz"),
                InlineKeyboardButton(text="👥 Рефералка", callback_data="adm:ref"),
            ],
            [InlineKeyboardButton(text="💎 Тарифы доната", callback_data="adm:donate")],
            [InlineKeyboardButton(text="🔑 Пароль админки", callback_data="adm:pwd")],
            [InlineKeyboardButton(text="⬅️ Выйти", callback_data="adm:exit")],
        ]
    )


def kb_admin_back() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:main")]])


@router.message(F.text.regexp(r"^/admin(?:\s+.*)?$"))
async def admin_cmd(message: Message):
    uid = message.from_user.id
    clear_user_inputs(uid)
    parts = (message.text or "").strip().split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer(
            "Использование: <code>/admin ваш_ID</code>\n"
            "Ваш ID можно посмотреть в «👤 Профиль»."
        )
        return
    if int(parts[1]) != uid:
        await message.answer("❌ Указан чужой ID.")
        return

    pwd = await db.get_setting("admin_password", "")
    pwd_disabled = await db.get_setting("admin_pwd_disabled", "0") == "1"

    if not pwd and not pwd_disabled:
        admin_states[uid] = {"step": "set_pwd"}
        await message.answer(
            "🔐 Придумайте пароль для входа в админ-панель:\n"
            "<i>От 8 до 16 символов, только английские буквы и цифры (без русских букв и пробелов).</i>"
        )
        return

    if pwd_disabled:
        admin_sessions.add(uid)
        await message.answer("🔐 <b>Админ-панель</b>", reply_markup=kb_admin())
        return

    admin_states[uid] = {"step": "check_pwd"}
    await message.answer("Введите пароль 🔑")


@router.callback_query(F.data == "adm:main")
async def adm_main_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Сессия истекла", show_alert=True)
        return
    admin_states.pop(uid, None)
    await callback.answer()
    await callback.message.edit_text("🔐 <b>Админ-панель</b>", reply_markup=kb_admin())


@router.callback_query(F.data == "adm:exit")
async def adm_exit_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    admin_sessions.discard(uid)
    admin_states.pop(uid, None)
    await callback.answer()
    await callback.message.edit_text("Вы вышли из админ-панели.")


@router.callback_query(F.data == "adm:stats")
async def adm_stats_cb(callback: CallbackQuery):
    if callback.from_user.id not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    st = await db.get_stats()
    await callback.answer()
    await callback.message.edit_text(
        f"📊 <b>Статистика бота</b>\n\n"
        f"👥 Пользователей: <b>{st['users']}</b>\n"
        f"💰 Общий баланс: <b>{fmt_money(st['total_balance'])} ₽</b>\n"
        f"🎟 Активных промокодов: <b>{st['active_promos']}</b>",
        reply_markup=kb_admin_back(),
    )


@router.callback_query(F.data.in_({"adm:give", "adm:take", "adm:find", "adm:ban", "adm:unban", "adm:broadcast"}))
async def adm_user_action_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    act = callback.data.split(":")[1]
    admin_states[uid] = {"step": f"act_{act}"}
    prompts = {
        "give": "➕ <b>Начисление ₽</b>\n\nОтправьте:\n<code>ID_или_@username сумма</code>\n\nПримеры:\n<code>123456789 5000</code>\n<code>@username 5000</code>",
        "take": "➖ <b>Списание ₽</b>\n\nОтправьте:\n<code>ID_или_@username сумма</code>",
        "find": "👤 <b>Поиск пользователя</b>\n\nОтправьте ID или <code>@username</code>:",
        "ban": "🚫 <b>Блокировка</b>\n\nОтправьте ID или <code>@username</code>:",
        "unban": "✅ <b>Разблокировка</b>\n\nОтправьте ID или <code>@username</code>:",
        "broadcast": "📢 <b>Рассылка</b>\n\nОтправьте текст сообщения для всех пользователей:",
    }
    await callback.answer()
    await callback.message.edit_text(prompts[act], reply_markup=kb_admin_back())


@router.callback_query(F.data == "adm:pwd")
async def adm_pwd_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    pwd_disabled = await db.get_setting("admin_pwd_disabled", "0") == "1"
    status = "Отключён (вход без пароля)" if pwd_disabled else "Включён"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🗑 Убрать пароль", callback_data="adm:pwd_off")],
            [InlineKeyboardButton(text="🔄 Сменить пароль", callback_data="adm:pwd_change")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:main")],
        ]
    )
    await callback.answer()
    await callback.message.edit_text(f"🔑 <b>Пароль админки</b>\nСтатус: <b>{status}</b>", reply_markup=kb)


@router.callback_query(F.data == "adm:pwd_off")
async def adm_pwd_off_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    await db.set_setting("admin_password", "")
    await db.set_setting("admin_pwd_disabled", "1")
    await callback.answer("Пароль убран!", show_alert=True)
    await callback.message.edit_text(
        "✅ Пароль убран — теперь при вводе <code>/admin ваш_ID</code> вход будет сразу без пароля.",
        reply_markup=kb_admin_back(),
    )


@router.callback_query(F.data == "adm:pwd_change")
async def adm_pwd_change_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    await db.set_setting("admin_password", "")
    await db.set_setting("admin_pwd_disabled", "0")
    admin_states[uid] = {"step": "change_pwd"}
    await callback.answer()
    await callback.message.edit_text(
        "🔄 Старый пароль удалён.\nПридумайте новый пароль (от 8 до 16 символов, только английские буквы и цифры):",
        reply_markup=kb_admin_back(),
    )


@router.callback_query(F.data == "adm:promos")
async def adm_promos_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Создать промокод", callback_data="adm:promo_new")],
            [InlineKeyboardButton(text="📋 Список промокодов", callback_data="adm:promo_list")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:main")],
        ]
    )
    await callback.answer()
    await callback.message.edit_text("🎟 <b>Управление промокодами</b>", reply_markup=kb)


@router.callback_query(F.data == "adm:promo_new")
async def adm_promo_new_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    admin_states[uid] = {"step": "promo_word"}
    await callback.answer()
    await callback.message.edit_text(
        "➕ <b>Создание промокода</b>\n\nШаг 1/3: Введите слово (код) промокода:",
        reply_markup=kb_admin_back(),
    )


@router.callback_query(F.data == "adm:promo_publish")
async def adm_promo_publish_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    st = admin_states.get(uid) or {}
    if st.get("step") != "promo_ready":
        await callback.answer("Данные промокода устарели", show_alert=True)
        return
    await db.create_promo(st["code"], st["reward"], st["uses"])
    admin_states.pop(uid, None)
    await callback.answer("Промокод опубликован!", show_alert=True)
    await callback.message.edit_text(
        f"✅ Промокод <code>{st['code']}</code> опубликован!\n"
        f"🎁 Награда: <b>{fmt_money(st['reward'])} ₽</b> | Активаций: <b>{st['uses']}</b>",
        reply_markup=kb_admin_back(),
    )


@router.callback_query(F.data == "adm:promo_list")
async def adm_promo_list_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    promos = await db.list_promos()
    await callback.answer()
    if not promos:
        await callback.message.edit_text("Список пуст.", reply_markup=kb_admin_back())
        return
    lines = ["📋 <b>Промокоды:</b>\n"]
    rows = []
    for pr in promos[:15]:
        lines.append(f"• <code>{pr['code']}</code> — {fmt_money(pr['reward'])} ₽ (осталось: {pr['uses_left']})")
        rows.append([InlineKeyboardButton(text=f"🗑 Удалить {pr['code']}", callback_data=f"adm:promo_del:{pr['code']}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:promos")])
    await callback.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("adm:promo_del:"))
async def adm_promo_del_cb(callback: CallbackQuery):
    if callback.from_user.id not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    code = callback.data.split("adm:promo_del:", 1)[1]
    await db.delete_promo(code)
    await callback.answer("Удалено")
    await adm_promo_list_cb(callback)


@router.callback_query(F.data == "adm:bonus")
async def adm_bonus_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    cur = int(await db.get_setting("bonus_amount", "850"))
    admin_states[uid] = {"step": "bonus_amt"}
    await callback.answer()
    await callback.message.edit_text(
        f"🎁 <b>Ежедневный бонус</b>\nТекущая сумма: <b>{fmt_money(cur)} ₽</b>\n\nВведите новую сумму бонуса в ₽:",
        reply_markup=kb_admin_back(),
    )


@router.callback_query(F.data == "adm:bonus_save")
async def adm_bonus_save_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    st = admin_states.get(uid) or {}
    if st.get("step") != "bonus_confirm":
        await callback.answer("Данные устарели", show_alert=True)
        return
    await db.set_setting("bonus_amount", str(st["amount"]))
    admin_states.pop(uid, None)
    await callback.answer("Сохранено!", show_alert=True)
    await callback.message.edit_text(
        f"✅ Сумма ежедневного бонуса сохранена: <b>{fmt_money(st['amount'])} ₽</b>",
        reply_markup=kb_admin_back(),
    )


@router.callback_query(F.data == "adm:biz")
async def adm_biz_cb(callback: CallbackQuery):
    if callback.from_user.id not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    rows = []
    for b in BUSINESSES:
        p_hour = await db.get_biz_profit(b["id"])
        rows.append([InlineKeyboardButton(text=f"{b['name']} — {fmt_money(p_hour)} ₽/ч", callback_data=f"adm:biz_edit:{b['id']}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:main")])
    await callback.answer()
    await callback.message.edit_text(
        "📈 <b>Цены бизнесов (прибыль в час)</b>\nВыберите бизнес для изменения:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@router.callback_query(F.data.startswith("adm:biz_edit:"))
async def adm_biz_edit_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    bid = int(callback.data.split(":")[2])
    meta = next((b for b in BUSINESSES if b["id"] == bid), None)
    if not meta:
        await callback.answer("Не найдено", show_alert=True)
        return
    cur = await db.get_biz_profit(bid)
    admin_states[uid] = {"step": "biz_rate", "biz_id": bid, "biz_name": meta["name"]}
    await callback.answer()
    await callback.message.edit_text(
        f"📈 <b>{meta['name']}</b>\nТекущая прибыль: <b>{fmt_money(cur)} ₽/час</b>\n\nВведите новую прибыль в ₽/час:",
        reply_markup=kb_admin_back(),
    )


@router.callback_query(F.data == "adm:ref")
async def adm_ref_cb(callback: CallbackQuery):
    if callback.from_user.id not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    reg_b = int(await db.get_setting("ref_reg_bonus", "1500"))
    lvl_b = int(await db.get_setting("ref_lvl_bonus", "5000"))
    pct = int(await db.get_setting("ref_work_pct", "1"))
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🤑 За регистрацию: {fmt_money(reg_b)} ₽", callback_data="adm:ref_edit:ref_reg_bonus")],
            [InlineKeyboardButton(text=f"⭐ За уровень: {fmt_money(lvl_b)} ₽", callback_data="adm:ref_edit:ref_lvl_bonus")],
            [InlineKeyboardButton(text=f"🏖 Процент с зарплаты: {pct}%", callback_data="adm:ref_edit:ref_work_pct")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:main")],
        ]
    )
    await callback.answer()
    await callback.message.edit_text("👥 <b>Настройки реферальной системы</b>", reply_markup=kb)


@router.callback_query(F.data.startswith("adm:ref_edit:"))
async def adm_ref_edit_cb(callback: CallbackQuery):
    uid = callback.from_user.id
    if uid not in admin_sessions:
        await callback.answer("Нет доступа", show_alert=True)
        return
    key = callback.data.split(":")[2]
    labels = {
        "ref_reg_bonus": "бонус за регистрацию друга (в ₽)",
        "ref_lvl_bonus": "бонус за каждый уровень друга (в ₽)",
        "ref_work_pct": "процент с зарплаты друга (от 0 до 100)",
    }
    admin_states[uid] = {"step": "ref_val", "key": key}
    await callback.answer()
    await callback.message.edit_text(f"✏️ Введите новое значение ({labels[key]}):", reply_markup=kb_admin_back())


async def handle_admin_input(message: Message, st: dict) -> bool:
    uid = message.from_user.id
    text = (message.text or "").strip()
    step = st.get("step")

    if step in ("set_pwd", "change_pwd"):
        if not re.match(r"^[A-Za-z0-9]{8,16}$", text):
            await message.answer(
                "❌ Пароль должен содержать от 8 до 16 символов: только английские буквы и цифры (без русских букв и пробелов)."
            )
            return True
        await db.set_setting("admin_password", text)
        await db.set_setting("admin_owner_id", str(uid))
        await db.set_setting("admin_pwd_disabled", "0")
        admin_states.pop(uid, None)
        admin_sessions.add(uid)
        await message.answer("✅ Пароль установлен", reply_markup=kb_admin())
        return True

    if step == "check_pwd":
        saved = await db.get_setting("admin_password", "")
        if text != saved:
            await message.answer("Введён неверный пароль!")
            return True
        admin_states.pop(uid, None)
        admin_sessions.add(uid)
        await message.answer("🔐 <b>Админ-панель</b>", reply_markup=kb_admin())
        return True

    if uid not in admin_sessions:
        admin_states.pop(uid, None)
        return False

    if step in ("act_give", "act_take"):
        parts = text.split()
        if len(parts) != 2 or not parts[1].isdigit():
            await message.answer("❌ Формат: <code>ID_или_@username сумма</code>", reply_markup=kb_admin_back())
            return True
        target_u = await db.find_user(parts[0])
        if not target_u:
            await message.answer("❌ Пользователь не найден в базе бота.", reply_markup=kb_admin_back())
            return True
        amt = int(parts[1])
        delta = amt if step == "act_give" else -amt
        await db.add_balance(int(target_u["user_id"]), delta)
        u_after = await db.get(int(target_u["user_id"]))
        admin_states.pop(uid, None)
        word = "Начислено" if delta > 0 else "Списано"
        await message.answer(
            f"✅ {word} <b>{fmt_money(amt)} ₽</b> пользователю <code>{target_u['user_id']}</code>.\n"
            f"💰 Новый баланс: <b>{fmt_money(int(u_after['balance']))} ₽</b>",
            reply_markup=kb_admin_back(),
        )
        return True

    if step == "act_find":
        u = await db.find_user(text)
        admin_states.pop(uid, None)
        if not u:
            await message.answer("❌ Пользователь не найден.", reply_markup=kb_admin_back())
            return True
        ban_txt = "Да" if int(u.get("is_banned") or 0) else "Нет"
        await message.answer(
            f"👤 <b>Профиль</b>\n"
            f"ID: <code>{u['user_id']}</code>\n"
            f"Ник: @{u['username'] or '—'}\n"
            f"Имя: {u['first_name'] or '—'}\n"
            f"💰 Баланс: <b>{fmt_money(int(u['balance']))} ₽</b>\n"
            f"⭐ Уровень: <b>{u['level']}</b>\n"
            f"🚫 Бан: <b>{ban_txt}</b>",
            reply_markup=kb_admin_back(),
        )
        return True

    if step in ("act_ban", "act_unban"):
        u = await db.find_user(text)
        admin_states.pop(uid, None)
        if not u:
            await message.answer("❌ Пользователь не найден.", reply_markup=kb_admin_back())
            return True
        banned = step == "act_ban"
        await db.set_banned(int(u["user_id"]), banned)
        await message.answer(
            f"✅ Пользователь <code>{u['user_id']}</code> {'заблокирован' if banned else 'разблокирован'}.",
            reply_markup=kb_admin_back(),
        )
        return True

    if step == "act_broadcast":
        admin_states.pop(uid, None)
        ids = await db.get_all_user_ids()
        sent = 0
        for tid in ids:
            try:
                await bot_instance.send_message(tid, text)
                sent += 1
            except Exception:
                pass
        await message.answer(f"📢 Рассылка завершена: доставлено <b>{sent}/{len(ids)}</b>.", reply_markup=kb_admin_back())
        return True

    if step == "promo_word":
        admin_states[uid] = {"step": "promo_uses", "code": text}
        await message.answer("Шаг 2/3: Введите количество активаций (число):", reply_markup=kb_admin_back())
        return True

    if step == "promo_uses":
        if not text.isdigit() or int(text) < 1:
            await message.answer("❌ Введите положительное число активаций:", reply_markup=kb_admin_back())
            return True
        st["step"] = "promo_reward"
        st["uses"] = int(text)
        await message.answer("Шаг 3/3: Введите сумму награды в ₽ (число):", reply_markup=kb_admin_back())
        return True

    if step == "promo_reward":
        if not text.isdigit() or int(text) < 1:
            await message.answer("❌ Введите положительную сумму в ₽:", reply_markup=kb_admin_back())
            return True
        st["step"] = "promo_ready"
        st["reward"] = int(text)
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="📢 Опубликовать", callback_data="adm:promo_publish")],
                [InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:promos")],
            ]
        )
        await message.answer(
            f"🎟 <b>Превью промокода</b>\n\n"
            f"Слово: <code>{st['code']}</code>\n"
            f"Активаций: <b>{st['uses']}</b>\n"
            f"Награда: <b>{fmt_money(st['reward'])} ₽</b>",
            reply_markup=kb,
        )
        return True

    if step == "bonus_amt":
        if not text.isdigit() or int(text) < 1:
            await message.answer("❌ Введите положительную сумму в ₽:", reply_markup=kb_admin_back())
            return True
        amt = int(text)
        admin_states[uid] = {"step": "bonus_confirm", "amount": amt}
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="💾 Сохранить", callback_data="adm:bonus_save")],
                [InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:main")],
            ]
        )
        await message.answer(f"🎁 Новая сумма бонуса: <b>{fmt_money(amt)} ₽</b>", reply_markup=kb)
        return True

    if step == "biz_rate":
        if not text.isdigit() or int(text) < 1:
            await message.answer("❌ Введите положительное число ₽/час:", reply_markup=kb_admin_back())
            return True
        amt = int(text)
        await db.set_biz_profit(st["biz_id"], amt)
        admin_states.pop(uid, None)
        await message.answer(
            f"✅ Прибыль для «{st['biz_name']}» изменена на <b>{fmt_money(amt)} ₽/час</b>.",
            reply_markup=kb_admin_back(),
        )
        return True

    if step == "donate_val":
        if not text.isdigit() or int(text) < 1:
            await message.answer("❌ Введите целое число больше 0:", reply_markup=kb_admin_back())
            return True
        val = int(text)
        pack_id = st["pack_id"]
        field = st["field"]
        if field == "stars":
            await db.update_donate_pack(pack_id, stars=val)
            msg = f"✅ Тариф #{pack_id}: Stars = <b>{val}</b>"
        else:
            await db.update_donate_pack(pack_id, rubles=val)
            msg = f"✅ Тариф #{pack_id}: ₽ = <b>{fmt_money(val)}</b>"
        admin_states.pop(uid, None)
        await message.answer(msg, reply_markup=kb_admin_back())
        return True

    if step == "ref_val":
        if not text.isdigit():
            await message.answer("❌ Введите целое число:", reply_markup=kb_admin_back())
            return True
        val = int(text)
        if st["key"] == "ref_work_pct" and not (0 <= val <= 100):
            await message.answer("❌ Процент должен быть от 0 до 100:", reply_markup=kb_admin_back())
            return True
        await db.set_setting(st["key"], str(val))
        admin_states.pop(uid, None)
        await message.answer("✅ Настройка реферальной системы сохранена.", reply_markup=kb_admin_back())
        return True

    return False


@router.message(F.text)
async def handle_text_inputs(message: Message):
    uid = message.from_user.id
    user = await db.get(uid)
    if user and int(user.get("is_banned") or 0):
        await message.answer("🚫 Вы заблокированы.")
        return

    if uid in admin_states:
        handled = await handle_admin_input(message, admin_states[uid])
        if handled:
            return

    if uid in promo_awaiting:
        promo_awaiting.discard(uid)
        status, reward = await db.activate_promo(uid, message.text or "")
        if status == "not_found":
            await message.answer("Вы ввели не верный промокод!")
        elif status == "exhausted":
            await message.answer("Активации промокодов закончились!!!")
        elif status == "already":
            await message.answer("⚠️ Вы уже активировали этот промокод!")
        else:
            u = await db.get(uid)
            await message.answer(
                f"✅ Промокод активирован! Начислено <b>{fmt_money(reward)} ₽</b>\n"
                f"💰 Баланс: <b>{fmt_money(int(u['balance']))} ₽</b>"
            )
        return

    text = (message.text or "").strip()
    low = text.lower()

    # --- Баланс в чате / личке: б, баланс, мой баланс ---
    if low in ("б", "b", "баланс", "мой баланс") or low.replace(" ", "") == "мойбаланс":
        u = await db.get_or_create(
            uid,
            message.from_user.username,
            message.from_user.first_name,
        )
        name = user_link(message.from_user)
        await message.reply(
            name + chr(10) + "💰 Баланс: <b>" + fmt_money(int(u["balance"])) + " ₽</b>"
        )
        return

    # --- Перевод: ответ на сообщение «п 10» / «передать 10» ---
    m_tr = re.match(r"^(?:п|передать)\s+(\d+)$", low)
    if m_tr and message.reply_to_message and message.reply_to_message.from_user:
        to_user = message.reply_to_message.from_user
        if to_user.is_bot:
            await message.reply("❌ Нельзя перевести боту.")
            return
        if to_user.id == uid:
            await message.reply("❌ Нельзя перевести себе.")
            return
        amount = int(m_tr.group(1))
        if amount < 1:
            await message.reply("❌ Сумма должна быть больше 0.")
            return
        from_u = await db.get_or_create(uid, message.from_user.username, message.from_user.first_name)
        await db.get_or_create(to_user.id, to_user.username, to_user.first_name)
        bal = int(from_u["balance"])
        if bal < amount:
            await message.reply(
                "❌ Недостаточно средств. Ваш баланс: <b>" + fmt_money(bal) + " ₽</b>"
            )
            return
        await db.add_balance(uid, -amount)
        await db.add_balance(to_user.id, amount)
        a = user_link(message.from_user)
        b = user_link(to_user)
        await message.reply(
            "✅ " + a + " перевёл <b>" + fmt_money(amount) + " ₽</b> → " + b
        )
        return

    if text.isdigit():
        bet = int(text)
        if uid in tower_awaiting_bet:
            await start_tower_game(message, message.from_user, bet)
            return
        if uid in mines_awaiting_bet:
            await start_mines_game(message, bet)
            return
        if uid in crash_awaiting_bet:
            await start_crash_game(message, message.from_user, bet)
            return





async def main():
    global bot_instance, BOT_USERNAME
    await db.connect()
    bot_instance = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    try:
        me = await bot_instance.get_me()
        if me.username:
            BOT_USERNAME = me.username
    except Exception:
        pass
    dp = Dispatcher()
    dp.include_router(router)
    logger.info("Work bot started")
    try:
        await dp.start_polling(bot_instance)
    finally:
        for t in list(notify_tasks.values()):
            t.cancel()
        for st in list(active_crashes.values()):
            t = st.get("task")
            if t and not t.done():
                t.cancel()
        await db.close()
        await bot_instance.session.close()


if __name__ == "__main__":
    asyncio.run(main())