import asyncio
import logging
import os
import sqlite3
import uuid
from typing import Optional

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "PUT_YOUR_BOT_TOKEN_HERE")
SUPPORT_USERNAME = "otc_bank"
SUPPORT_HANDLE = f"@{SUPPORT_USERNAME}"
BANNER_PATH = "banner_custom.mp4"
DB_PATH = "rubup.db"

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


def tg_emoji(key: str, fallback: str) -> str:
    emoji_id = EMOJI_IDS.get(key)
    if not emoji_id:
        return fallback
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'


def red_btn(text: str = "Назад", callback_data: str = "menu:main") -> InlineKeyboardButton:
    return InlineKeyboardButton(text=f"🔴 {text}", callback_data=callback_data)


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
        conn.execute(
            "UPDATE deals SET status = ? WHERE deal_id = ?",
            (status, deal_id),
        )
        conn.commit()
    finally:
        conn.close()


class DealStates(StatesGroup):
    waiting_amount = State()
    waiting_description = State()


class RequisitesStates(StatesGroup):
    waiting_requisites = State()


def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎁 Создать сделку", callback_data="deal:new")],
            [
                InlineKeyboardButton(text="👤 Профиль", callback_data="menu:profile"),
                InlineKeyboardButton(text="👛 Вывод", callback_data="menu:withdraw"),
            ],
            [
                InlineKeyboardButton(text="👥 Рефералы", callback_data="menu:ref"),
                InlineKeyboardButton(text="💱 Реквизиты", callback_data="menu:requisites"),
            ],
            [
                InlineKeyboardButton(text="📞 Поддержка", callback_data="menu:support"),
                InlineKeyboardButton(text="🇨🇳 Язык", callback_data="menu:lang"),
            ],
        ]
    )


def currency_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💎 GRAM", callback_data="deal:currency:gram")],
            [InlineKeyboardButton(text="💳 Карта", callback_data="deal:currency:card")],
            [InlineKeyboardButton(text="⭐️ Звёзды", callback_data="deal:currency:stars")],
            [red_btn("Назад", "menu:main")],
        ]
    )


def profile_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💰 Вывод", callback_data="menu:withdraw")],
            [red_btn("Назад", "menu:main")],
        ]
    )


def deal_card_kb(deal_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💬 Поддержка",
                    url=f"https://t.me/{SUPPORT_USERNAME}",
                    # icon_custom_emoji_id=EMOJI_IDS["deal_payment"],
                )
            ],
            [
                InlineKeyboardButton(
                    text="✅ Я оплатил (экран продавца)",
                    callback_data=f"deal:seller_view:{deal_id}",
                )
            ],
            [red_btn("Назад", "menu:main")],
        ]
    )


def seller_deal_kb(deal_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎁 Передать",
                    url=f"https://t.me/{SUPPORT_USERNAME}",
                    # icon_custom_emoji_id=EMOJI_IDS["seller_transfer_btn"],
                )
            ],
            [
                InlineKeyboardButton(
                    text="✅ Подтвердить передачу",
                    callback_data=f"deal:confirm_transfer:{deal_id}",
                    # icon_custom_emoji_id=EMOJI_IDS["verified_badge"],
                )
            ],
            [
                InlineKeyboardButton(
                    text="💬 Поддержка",
                    url=f"https://t.me/{SUPPORT_USERNAME}",
                    # icon_custom_emoji_id=EMOJI_IDS["deal_payment"],
                )
            ],
            [red_btn("Назад", "menu:main")],
        ]
    )


def back_only_kb(callback_data: str = "menu:main") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[red_btn("Назад", callback_data)]])


def main_menu_text() -> str:
    return (
        f"{tg_emoji('verified_badge', '✅')} <b>RubUp · Официальная OTC-платформа</b>\n\n"
        f"{tg_emoji('shield_info', '🛡️')} Мы предоставляем полностью автоматизированный сервис гаранта "
        "для безопасного обмена цифровыми активами.\n\n"
        f"{tg_emoji('shield_info', '🛡️')} <b>Почему выбирают нас?</b>\n"
        "<blockquote>"
        "• Средства блокируются в блокчейне — прозрачно и безопасно\n"
        "• Автоматическая проверка оплаты и передачи товара\n"
        "• Система рейтинга покупателей и продавцов\n"
        "• Поддержка 24/7"
        "</blockquote>\n\n"
        f"{tg_emoji('support_chat', '💬')} Поддержка: {SUPPORT_HANDLE}"
    )


def profile_text(user_id: int) -> str:
    _, _, balance, deals, rating_sum, rating_count, requisites, _ = get_user(user_id)
    rating_avg = (rating_sum / rating_count) if rating_count else 0.0
    level = "Новичок" if deals < 5 else ("Проверенный" if deals < 25 else "VIP")
    req_display = requisites if requisites else "не указаны"
    return (
        f"{tg_emoji('profile', '👤')} <b>Профиль:</b>\n\n"
        f"{tg_emoji('profile_wallet', '👛')} <b>Баланс:</b>\n"
        f"{tg_emoji('profile_stats_alt', '⭐️')} <b>{balance} STARS</b>\n\n"
        f"{tg_emoji('profile_stats', '📊')} <b>Успешные сделки:</b> {deals}\n"
        f"{tg_emoji('profile_rating', '⭐️')} <b>Уровень:</b> {level}\n"
        f"{tg_emoji('profile_extra', '📈')} <b>Рейтинг:</b> {rating_avg:.1f}/5 ({rating_count})\n"
        f"{tg_emoji('requisites', '💱')} <b>Реквизиты:</b> <code>{req_display}</code>"
    )


def deal_card_text(deal_id: str, currency: str, amount: str, description: str) -> str:
    title, fallback, emoji_id = CURRENCIES.get(
        currency, ("GRAM", "💎", EMOJI_IDS["currency_gram"])
    )
    currency_emoji = f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'
    return (
        f"{tg_emoji('deal_hammer', '🔨')} <b>Сделка #{deal_id}:</b>\n"
        "<blockquote>"
        f"Сумма: <code>{amount}</code> {currency_emoji}\n"
        f"Описание: <code>{description}</code>"
        "</blockquote>\n\n"
        f"{tg_emoji('deal_payment', '💬')} <b>Оплата через поддержку:</b>\n"
        "<blockquote>"
        f"Нажмите кнопку «Поддержка» ниже — оператор подскажет, как оплатить ({title}).\n\n"
        f"{tg_emoji('deal_pointer', '👉')} {SUPPORT_HANDLE}"
        "</blockquote>\n\n"
        "<i>После успешной оплаты статус сделки изменится, и продавец "
        "получит уведомление о вашей успешной оплате!</i>"
    )


def deal_paid_text(deal_id: str, currency: str, amount: str, description: str) -> str:
    _, fallback, emoji_id = CURRENCIES.get(
        currency, ("GRAM", "💎", EMOJI_IDS["currency_gram"])
    )
    currency_emoji = f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'
    return (
        f"{tg_emoji('deal_hammer', '🔨')} <b>Сделка #{deal_id}:</b>\n"
        "<blockquote>"
        f"Сумма: <code>{amount}</code> {currency_emoji}\n"
        f"Описание: <code>{description}</code>"
        "</blockquote>\n\n"
        f"{tg_emoji('profile_rating', '★')} <b>Статус сделки:</b> "
        "<u>покупатель успешно оплатил</u>\n\n"
        f"{tg_emoji('deal_warning', '⚠️')} Дождитесь, пока продавец передаст товар "
        f"на аккаунт {SUPPORT_HANDLE}, а затем подтвердите это в боте!"
    )


def seller_deal_text(deal_id: str, currency: str, amount: str, description: str) -> str:
    _, fallback, emoji_id = CURRENCIES.get(
        currency, ("GRAM", "💎", EMOJI_IDS["currency_gram"])
    )
    currency_emoji = f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'
    hand_down = tg_emoji("seller_hand_down", "👇")
    return (
        f"{tg_emoji('deal_hammer', '🔨')} <b>Сделка #{deal_id}:</b>\n"
        "<blockquote>"
        f"Сумма: <code>{amount}</code> {currency_emoji}\n"
        f"Описание: <code>{description}</code>"
        "</blockquote>\n\n"
        f"{tg_emoji('profile_rating', '★')} <b>Статус сделки:</b> "
        "<u>покупатель успешно оплатил</u>\n"
        f"{hand_down} ПЕРЕДАВАЙТЕ ТОВАР ТОЛЬКО {hand_down}\n"
        f"‼️{SUPPORT_HANDLE}‼️\n"
        "👆 ПЕРЕДАВАЙТЕ ТОВАР ТОЛЬКО 👆\n\n"
        "<i>В противном случае покупатель не сможет подтвердить получение товара, "
        "а вы не сможете получить оплату. Рекомендуем записывать экран во время "
        "передачи товара, чтобы поддержка могла лучше разобраться в ситуации "
        "при необходимости.</i>"
    )


async def render_screen(
    bot: Bot,
    chat_id: int,
    message_id: Optional[int],
    caption: str,
    reply_markup: InlineKeyboardMarkup,
) -> None:
    if os.path.exists(BANNER_PATH):
        media = FSInputFile(BANNER_PATH)
        if message_id is not None:
            try:
                await bot.edit_message_caption(
                    chat_id=chat_id,
                    message_id=message_id,
                    caption=caption,
                    reply_markup=reply_markup,
                )
                return
            except Exception:
                pass
        await bot.send_animation(
            chat_id=chat_id,
            animation=media,
            caption=caption,
            reply_markup=reply_markup,
        )
        return

    if message_id is not None:
        try:
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=caption,
                reply_markup=reply_markup,
            )
            return
        except Exception:
            pass
    await bot.send_message(
        chat_id=chat_id,
        text=caption,
        reply_markup=reply_markup,
    )


router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, command: CommandObject) -> None:
    await state.clear()
    ensure_user(message.from_user.id, message.from_user.username)

    arg = (command.args or "").strip()
    if arg:
        deal_id = arg.removeprefix("deal_")
        deal = get_deal_record(deal_id)
        if deal:
            d_id, _, currency, amount, description, status = deal
            caption = (
                deal_paid_text(d_id, currency, amount, description)
                if status == "paid"
                else deal_card_text(d_id, currency, amount, description)
            )
            await render_screen(
                bot=message.bot,
                chat_id=message.chat.id,
                message_id=None,
                caption=caption,
                reply_markup=deal_card_kb(d_id),
            )
            return

    await render_screen(
        bot=message.bot,
        chat_id=message.chat.id,
        message_id=None,
        caption=main_menu_text(),
        reply_markup=main_menu_kb(),
    )


@router.callback_query(F.data == "menu:main")
async def cb_main(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await render_screen(
        bot=callback.bot,
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        caption=main_menu_text(),
        reply_markup=main_menu_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "menu:profile")
async def cb_profile(callback: CallbackQuery) -> None:
    ensure_user(callback.from_user.id, callback.from_user.username)
    await render_screen(
        bot=callback.bot,
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        caption=profile_text(callback.from_user.id),
        reply_markup=profile_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "menu:withdraw")
async def cb_withdraw(callback: CallbackQuery) -> None:
    _, _, balance, _, _, _, requisites, _ = get_user(callback.from_user.id)
    text = (
        f"{tg_emoji('withdraw_btn', '💰')} <b>Вывод средств</b>\n\n"
        f"Доступно: <b>{balance} STARS</b>\n"
        f"Реквизиты: <code>{requisites or 'не указаны'}</code>\n\n"
        "Заявки на вывод обрабатываются автоматически или через поддержку."
    )
    await render_screen(
        bot=callback.bot,
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        caption=text,
        reply_markup=back_only_kb("menu:profile"),
    )
    await callback.answer()


@router.callback_query(F.data == "menu:ref")
async def cb_ref(callback: CallbackQuery) -> None:
    bot_info = await callback.bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{callback.from_user.id}"
    text = (
        f"{tg_emoji('ref', '👥')} <b>Реферальная программа</b>\n\n"
        f"{tg_emoji('ref_link', '🔗')} Ваша ссылка:\n<code>{ref_link}</code>"
    )
    await render_screen(
        bot=callback.bot,
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        caption=text,
        reply_markup=back_only_kb("menu:main"),
    )
    await callback.answer()


@router.callback_query(F.data == "menu:requisites")
async def cb_requisites(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(RequisitesStates.waiting_requisites)
    text = (
        f"{tg_emoji('requisites', '💱')} <b>Реквизиты</b>\n\n"
        "Отправьте карту, кошелёк или тег для получения выплат:"
    )
    await render_screen(
        bot=callback.bot,
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        caption=text,
        reply_markup=back_only_kb("menu:main"),
    )
    await callback.answer()


@router.message(RequisitesStates.waiting_requisites)
async def msg_requisites(message: Message, state: FSMContext) -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            "UPDATE users SET requisites = ? WHERE user_id = ?",
            (message.text.strip(), message.from_user.id),
        )
        conn.commit()
    finally:
        conn.close()
    await state.clear()
    await message.answer(
        f"{tg_emoji('verified_badge', '✅')} Реквизиты сохранены.",
        reply_markup=back_only_kb("menu:main"),
    )


@router.callback_query(F.data == "menu:support")
async def cb_support(callback: CallbackQuery) -> None:
    text = (
        f"{tg_emoji('support', '📞')} <b>Поддержка 24/7</b>\n\n"
        f"{tg_emoji('support_chat', '💬')} Контакт: {SUPPORT_HANDLE}"
    )
    await render_screen(
        bot=callback.bot,
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        caption=text,
        reply_markup=back_only_kb("menu:main"),
    )
    await callback.answer()


@router.callback_query(F.data == "menu:lang")
async def cb_lang(callback: CallbackQuery) -> None:
    text = f"{tg_emoji('zh', '🇨🇳')} <b>Язык интерфейса:</b> Русский (по умолчанию)"
    await render_screen(
        bot=callback.bot,
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        caption=text,
        reply_markup=back_only_kb("menu:main"),
    )
    await callback.answer()


@router.callback_query(F.data == "deal:new")
async def cb_deal_new(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    text = f"{tg_emoji('deal', '🎁')} <b>Выберите валюту сделки:</b>"
    await render_screen(
        bot=callback.bot,
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        caption=text,
        reply_markup=currency_kb(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("deal:currency:"))
async def cb_deal_currency(callback: CallbackQuery, state: FSMContext) -> None:
    code = callback.data.split(":")[-1]
    if code not in CURRENCIES:
        await callback.answer("Неизвестная валюта", show_alert=True)
        return
    title, fallback, emoji_id = CURRENCIES[code]
    await state.update_data(currency=code)
    await state.set_state(DealStates.waiting_amount)
    text = (
        f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji> '
        f"<b>Валюта сделки: {title}</b>\n\n"
        "Введите сумму сделки:"
    )
    await render_screen(
        bot=callback.bot,
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        caption=text,
        reply_markup=back_only_kb("deal:new"),
    )
    await callback.answer()


@router.message(DealStates.waiting_amount)
async def msg_deal_amount(message: Message, state: FSMContext) -> None:
    amount = (message.text or "").strip()
    if not amount:
        await message.answer(
            "Введите корректную сумму.",
            reply_markup=back_only_kb("deal:new"),
        )
        return

    data = await state.get_data()
    code = data.get("currency", "gram")
    _, fallback, emoji_id = CURRENCIES.get(code, ("GRAM", "💎", EMOJI_IDS["currency_gram"]))

    await state.update_data(amount=amount)
    await state.set_state(DealStates.waiting_description)
    await message.answer(
        f'Что вы предлагаете за {amount} <tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>?',
        reply_markup=back_only_kb("deal:new"),
    )


@router.message(DealStates.waiting_description)
async def msg_deal_description(message: Message, state: FSMContext) -> None:
    description = (message.text or "").strip()
    data = await state.get_data()
    code = data.get("currency", "gram")
    amount = data.get("amount", "0")

    deal_id = uuid.uuid4().hex[:8]
    create_deal_record(deal_id, message.from_user.id, code, amount, description)
    await state.clear()

    bot_info = await message.bot.get_me()
    share_link = f"https://t.me/{bot_info.username}?start={deal_id}"
    share_text = f"{share_link}\nПо этой ссылке можно перейти на сделку со мной 🤝"

    text = (
        f"{tg_emoji('verified_badge', '✅')} <b>Сделка #{deal_id} создана</b>\n\n"
        f"{tg_emoji('ref_link', '🔗')} Перешлите второму участнику:\n"
        f"<code>{share_text}</code>"
    )
    await message.answer(text, reply_markup=deal_card_kb(deal_id))


@router.callback_query(F.data.startswith("deal:seller_view:"))
async def cb_seller_view(callback: CallbackQuery) -> None:
    deal_id = callback.data.split(":")[-1]
    deal = get_deal_record(deal_id)
    if not deal:
        await callback.answer("Сделка не найдена", show_alert=True)
        return
    set_deal_status(deal_id, "paid")
    d_id, _, currency, amount, description, _ = deal
    await render_screen(
        bot=callback.bot,
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        caption=seller_deal_text(d_id, currency, amount, description),
        reply_markup=seller_deal_kb(d_id),
    )
    await callback.answer("Статус обновлён: покупатель оплатил")


@router.callback_query(F.data.startswith("deal:confirm_transfer:"))
async def cb_confirm_transfer(callback: CallbackQuery) -> None:
    deal_id = callback.data.split(":")[-1]
    deal = get_deal_record(deal_id)
    if not deal:
        await callback.answer("Сделка не найдена", show_alert=True)
        return
    set_deal_status(deal_id, "transferred")
    await callback.answer("Передача подтверждена", show_alert=True)
    await render_screen(
        bot=callback.bot,
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        caption=(
            f"{tg_emoji('verified_badge', '✅')} <b>Передача по сделке #{deal_id} подтверждена.</b>\n\n"
            f"Ожидайте проверку оператором {SUPPORT_HANDLE}."
        ),
        reply_markup=back_only_kb("menu:main"),
    )


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    init_db()
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
