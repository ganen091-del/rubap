import asyncio
import logging
import os
import sqlite3
import uuid
from typing import Optional

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

DB_PATH = os.getenv("DB_PATH", "rubup.db")
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "supp_deals")
BANNER_PATH = os.getenv("BANNER_PATH", "banner_custom.mp4")

EMOJI_IDS: dict[str, str] = {
    # Главное меню и навигация
    "ref": "5944970130554359187",
    "ref_link": "4916036072560919511",
    "support": "5172893417717367746",
    "zh": "5258076019495032130",
    "wallet": "5769403330761593044",
    "requisites": "5402186569006210455",
    "profile": "5886412370347036129",
    "deal": "5985472565508838112",
    # Профиль и вывод
    "profile_wallet": "5404359483155570991",
    "profile_rating": "5438496463044752972",
    "profile_stats": "5931472654660800739",
    "profile_extra": "5958376256788502078",
    "profile_stats_alt": "5913702317667913862",
    "withdraw_btn": "5811989245761426317",
    # Назад и бейджи
    "back": "5877536313623711363",
    "verified_badge": "5118861066981344121",
    "shield_info": "5776375003280838798",
    "support_chat": "5891243564309942507",
    # Валюты сделки
    "currency_gram": "5296624922934678537",
    "currency_card": "5852440446051028724",
    "currency_stars": "5463289097336405244",
    # Карточка сделки и оплата
    "deal_hammer": "6028226658543082010",
    "deal_payment": "5443038326535759644",
    "deal_pointer": "5389001629292837686",
    "deal_warning": "5447644880824181073",
    # Экран продавца
    "seller_hand_down": "5470177992950946662",
    "seller_transfer_btn": "5199749070830197566",
}

CURRENCIES: dict[str, tuple[str, str, str]] = {
    "gram": ("GRAM", "💎", EMOJI_IDS["currency_gram"]),
    "card": ("Карта", "💳", EMOJI_IDS["currency_card"]),
    "stars": ("Звёзды", "⭐️", EMOJI_IDS["currency_stars"]),
}

router = Router()


def tg_emoji(key: str, fallback: str = "") -> str:
    emoji_id = EMOJI_IDS.get(key)
    if emoji_id:
        return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'
    return fallback


def init_db(path: str = DB_PATH) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                stars_balance INTEGER NOT NULL DEFAULT 0,
                successful_deals INTEGER NOT NULL DEFAULT 0,
                rating_sum REAL NOT NULL DEFAULT 0.0,
                rating_count INTEGER NOT NULL DEFAULT 0,
                requisites TEXT DEFAULT '',
                lang TEXT NOT NULL DEFAULT 'ru'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS deals (
                deal_id TEXT PRIMARY KEY,
                creator_id INTEGER NOT NULL,
                currency TEXT NOT NULL,
                amount TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def ensure_user(user_id: int, username: Optional[str]) -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
            (user_id, username or ""),
        )
        if username is not None:
            conn.execute(
                "UPDATE users SET username = ? WHERE user_id = ?",
                (username, user_id),
            )
        conn.commit()
    finally:
        conn.close()


def get_user(user_id: int) -> tuple:
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.execute(
            """
            SELECT user_id, username, stars_balance, successful_deals,
                   rating_sum, rating_count, requisites, lang
            FROM users WHERE user_id = ?
            """,
            (user_id,),
        )
        row = cur.fetchone()
        if row is None:
            ensure_user(user_id, "")
            return (user_id, "", 0, 0, 0.0, 0, "", "ru")
        return row
    finally:
        conn.close()


def update_requisites(user_id: int, requisites: str) -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            "UPDATE users SET requisites = ? WHERE user_id = ?",
            (requisites, user_id),
        )
        conn.commit()
    finally:
        conn.close()


def toggle_lang(user_id: int) -> str:
    user = get_user(user_id)
    new_lang = "en" if user[7] == "ru" else "ru"
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("UPDATE users SET lang = ? WHERE user_id = ?", (new_lang, user_id))
        conn.commit()
    finally:
        conn.close()
    return new_lang


def create_deal_record(
    deal_id: str, creator_id: int, currency: str, amount: str, description: str
) -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            """
            INSERT INTO deals (deal_id, creator_id, currency, amount, description, status)
            VALUES (?, ?, ?, ?, ?, 'active')
            """,
            (deal_id, creator_id, currency, amount, description),
        )
        conn.commit()
    finally:
        conn.close()


def get_deal_record(deal_id: str) -> Optional[tuple]:
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.execute(
            """
            SELECT deal_id, creator_id, currency, amount, description, status
            FROM deals WHERE deal_id = ?
            """,
            (deal_id,),
        )
        return cur.fetchone()
    finally:
        conn.close()


def set_deal_status(deal_id: str, status: str) -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("UPDATE deals SET status = ? WHERE deal_id = ?", (status, deal_id))
        conn.commit()
    finally:
        conn.close()


class DealStates(StatesGroup):
    waiting_amount = State()
    waiting_description = State()


class RequisitesStates(StatesGroup):
    waiting_requisites = State()


def main_menu_text() -> str:
    return (
        f"{tg_emoji('verified_badge', '✅')} <b>RubUp Deals — OTC-гарант</b>\n\n"
        f"{tg_emoji('shield_info', '🛡')} Безопасные сделки с подарками, валютой и реквизитами.\n"
        f"{tg_emoji('deal_pointer', '👉')} Нажмите <b>«Создать сделку»</b>, чтобы сформировать ссылку для покупателя.\n\n"
        f"{tg_emoji('support_chat', '💬')} Поддержка: @{SUPPORT_USERNAME}"
    )


def styled_btn(
    text: str,
    callback_data: Optional[str] = None,
    url: Optional[str] = None,
    style: Optional[str] = None,
    emoji_key: Optional[str] = None,
) -> InlineKeyboardButton:
    kwargs: dict = {"text": text}
    if callback_data is not None:
        kwargs["callback_data"] = callback_data
    if url is not None:
        kwargs["url"] = url
    if style is not None:
        kwargs["style"] = style
    if emoji_key and EMOJI_IDS.get(emoji_key):
        kwargs["icon_custom_emoji_id"] = EMOJI_IDS[emoji_key]
    return InlineKeyboardButton(**kwargs)


def back_btn(callback_data: str = "menu:main", text: str = "Назад") -> InlineKeyboardButton:
    return styled_btn(text=text, callback_data=callback_data, style="danger", emoji_key="back")


def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn("Создать сделку", callback_data="deal:new", style="success", emoji_key="deal")],
            [
                styled_btn("Профиль", callback_data="menu:profile", style="primary", emoji_key="profile"),
                styled_btn("Вывод", callback_data="menu:withdraw", style="primary", emoji_key="withdraw_btn"),
            ],
            [
                styled_btn("Рефералы", callback_data="menu:ref", emoji_key="ref"),
                styled_btn("Реквизиты", callback_data="menu:requisites", emoji_key="requisites"),
            ],
            [
                styled_btn("Поддержка", callback_data="menu:support", emoji_key="support"),
                styled_btn("Язык", callback_data="menu:lang", emoji_key="zh"),
            ],
        ]
    )


def currency_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn("GRAM", callback_data="deal:currency:gram", style="primary", emoji_key="currency_gram")],
            [styled_btn("Карта", callback_data="deal:currency:card", style="primary", emoji_key="currency_card")],
            [styled_btn("Звёзды", callback_data="deal:currency:stars", style="primary", emoji_key="currency_stars")],
            [back_btn("menu:main")],
        ]
    )


def profile_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn("Вывод", callback_data="menu:withdraw", style="success", emoji_key="withdraw_btn")],
            [back_btn("menu:main")],
        ]
    )


def deal_card_kb(deal_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                styled_btn(
                    "Я оплатил",
                    callback_data=f"deal:seller_view:{deal_id}",
                    style="success",
                    emoji_key="verified_badge",
                )
            ],
            [
                styled_btn(
                    "Поддержка",
                    url=f"https://t.me/{SUPPORT_USERNAME}",
                    style="primary",
                    emoji_key="deal_payment",
                )
            ],
            [back_btn("menu:main")],
        ]
    )


def seller_deal_kb(deal_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                styled_btn(
                    "Передать",
                    url=f"https://t.me/{SUPPORT_USERNAME}",
                    style="success",
                    emoji_key="seller_transfer_btn",
                )
            ],
            [
                styled_btn(
                    "Подтвердить передачу",
                    callback_data=f"deal:confirm_transfer:{deal_id}",
                    style="primary",
                    emoji_key="verified_badge",
                )
            ],
            [
                styled_btn(
                    "Поддержка",
                    url=f"https://t.me/{SUPPORT_USERNAME}",
                    emoji_key="deal_payment",
                )
            ],
            [back_btn("menu:main")],
        ]
    )


def back_only_kb(callback_data: str = "menu:main") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[back_btn(callback_data)]])


async def send_screen(
    target: Message | CallbackQuery,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
) -> None:
    msg = target.message if isinstance(target, CallbackQuery) else target
    if os.path.exists(BANNER_PATH):
        await msg.answer_video(
            video=FSInputFile(BANNER_PATH),
            caption=text,
            reply_markup=reply_markup,
        )
    else:
        await msg.answer(text=text, reply_markup=reply_markup)


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    ensure_user(message.from_user.id, message.from_user.username)
    deal_id = None
    if message.text and " " in message.text:
        payload = message.text.split(" ", 1)[1].strip()
        if payload.startswith("deal_"):
            deal_id = payload.removeprefix("deal_")

    if deal_id:
        deal = get_deal_record(deal_id)
        if deal:
            _, _, currency, amount, description, status = deal
            text = (
                f"{tg_emoji('deal_payment', '💳')} <b>Сделка #{deal_id}</b>\n"
                f"Валюта: <b>{currency}</b>\n"
                f"Сумма: <b>{amount}</b>\n"
                f"Описание: {description}\n"
                f"Статус: <b>{status}</b>
