import asyncio
import os
import re
import secrets
import sqlite3
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BotCommandScopeDefault,
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

# Токен лучше задавать через переменную окружения BOT_TOKEN
# (после тестов рекомендую перевыпустить его в @BotFather через /revoke)
BOT_TOKEN = os.getenv("BOT_TOKEN", "9011512448:AAFy9XK3FLiG0mR4132e0W1gGYpedp2YOyQ")
SUPPORT_USERNAME = "supp_deals"
BANNER_CANDIDATES = [
    Path("banner_custom"),
    Path("banner_custom.mp4"),
    Path("banner_custom.gif"),
]

TON_ADDR_RE = re.compile(r"^(UQ|EQ|kQ|0Q)[A-Za-z0-9_-]{46}$")

LANGS = {
    "ru": "🇷🇺 Русский",
    "en": "🇬🇧 English",
    "zh": "🇨🇳 中文",
    "ar": "🇸🇦 العربية",
}

TEXTS = {
    "ru": {
        "choose_lang": (
            "🇬🇧 Select language:\n"
            "🇷🇺 Выберите язык:\n"
            "🇨🇳 选择语言:\n"
            "🇸🇦 اختر اللغة:"
        ),
        "lang_saved": "✅ Язык сохранён: Русский",
        "main_menu": (
            "<b>Bot · Официальная OTC-платформа</b>\n\n"
            "🛡 Мы предоставляем полностью автоматизированный сервис гаранта "
            "для безопасного обмена цифровыми активами.\n\n"
            "📌 <b>Почему выбирают нас?</b>\n"
            "• Средства блокируются в блокчейне — прозрачно и безопасно\n"
            "• Автоматическая проверка оплаты и передачи товара\n"
            "• Система рейтинга покупателей и продавцов\n"
            "• Поддержка 24/7\n\n"
            f"💬 Поддержка: @{SUPPORT_USERNAME}"
        ),
        "ref_title": (
            "👥 <b>Реферальная программа:</b>\n\n"
            "<i>Приглашайте друзей и получайте вознаграждение!</i>\n\n"
            "🔗 <b>Ваша ссылка:</b>\n<code>{link}</code>\n\n"
            "<b>Приглашённые ({count}):</b>\n{refs}"
        ),
        "no_refs": "Пока никого нет.",
        "req_menu": "💳 <b>Выберите кошелёк для добавления:</b>",
        "ask_gram": "✏️ <b>Укажите адрес кошелька GRAM:</b>",
        "bad_gram": (
            "❌ <b>Вы указали неверный адрес кошелька GRAM!</b>\n\n"
            "✏️ <i>Формат: откройте кошелёк -> скопируйте точный адрес -> вставьте скопированный текст</i>"
        ),
        "ask_card": "✏️ <b>Укажите номер карты и банк (не обязательно):</b>",
        "bad_card": "❌ Укажите корректный номер карты (16 цифр), например: <code>4441114411112222 ПриватБанк</code>",
        "req_saved": "✅ Реквизиты сохранены!",
        "profile": (
            "👤 <b>Профиль:</b>\n\n"
            "💰 <b>Баланс:</b>\n—\n\n"
            "📊 <b>Успешные сделки:</b> {deals}\n\n"
            "⭐️ <b>Уровень:</b> {level}\n"
            "📈 <b>Рейтинг:</b> {stars} {rating:.1f}/5 ({reviews})"
        ),
        "withdraw_info": "💸 Для вывода средств свяжитесь с поддержкой: @{sup}",
        "choose_curr": "💱 <b>Выберите валюту сделки:</b>",
        "ask_amount": "💰 <b>Введите сумму сделки в {curr_label}:</b>",
        "bad_amount": "❌ Введите положительное число (например: <code>100</code>).",
        "ask_item": "📦 <b>Что вы предлагаете за {amount} {curr_label}?</b>",
        "deal_created": (
            "✅ <b>Сделка создана!</b>\n\n"
            "Номер сделки: <code>#{deal_id}</code>\n"
            "Сумма: <b>{amount} {curr_label}</b>\n"
            "Описание: <b>{item}</b>\n\n"
            "Ссылка для покупателя:\n<code>{link}</code>\n\n"
            "<i>Отправьте эту ссылку покупателю для совершения оплаты!</i>"
        ),
        "buy_info": (
            "⚖️ <b>Сделка #{deal_id}:</b>\n"
            "<blockquote>Сумма: {amount} {curr_label}\nОписание: {item}</blockquote>\n\n"
            "❔ <b>Оплата через поддержку:</b>\n"
            "<blockquote>Нажмите кнопку «Поддержка» ниже — оператор подскажет, как оплатить.\n\n"
            "👉 @{sup}</blockquote>\n\n"
            "<i>После успешной оплаты статус сделки изменится, и продавец получит уведомление о вашей успешной оплате!</i>"
        ),
        "buy_confirm_q": (
            "Вы уверены что хотите провести оплату по сделке <b>#{deal_id}</b>?\n\n"
            "<blockquote>Покупатель: {buyer} ({buyer_id})\n"
            "Сумма: {amount} {curr_label}\n"
            "Описание: {item}</blockquote>"
        ),
        "paid_buyer_top": "✅ <b>Оплата по сделке #{deal_id} успешно получена!</b>\n<blockquote>Продавец получил уведомление</blockquote>",
        "paid_buyer_card": (
            "⚖️ <b>Сделка #{deal_id}:</b>\n"
            "<blockquote>Сумма: {amount} {curr_label}\nОписание: {item}</blockquote>\n\n"
            "⭐️ Статус сделки: <u>покупатель успешно оплатил</u>\n\n"
            "⚠️ Дождитесь, пока продавец передаст товар на аккаунт @{sup}, а затем подтвердите это в боте!"
        ),
        "paid_seller": (
            "⚖️ <b>Сделка #{deal_id}:</b>\n"
            "<blockquote>Сумма: {amount} {curr_label}\nОписание: {item}</blockquote>\n\n"
            "⭐️ Статус сделки: <u>покупатель успешно оплатил</u>\n"
            "👇 ПЕРЕДАВАЙТЕ ТОВАР ТОЛЬКО 👇\n"
            "‼️ @{sup} ‼️\n"
            "☝️ ПЕРЕДАВАЙТЕ ТОВАР ТОЛЬКО ☝️\n\n"
            "<i>В противном случае покупатель не сможет подтвердить получение товара, а вы не сможете получить оплату. "
            "Рекомендуем записывать экран во время передачи товара.</i>"
        ),
        "support_transfer_menu": (
            "🎁 <b>Передача подарков через поддержку</b>\n\n"
            "Сделка: <b>#{deal_id}</b>\n"
            "Отправьте подарки в чат поддержки @{sup} и нажмите «Подтвердить передачу»."
        ),
        "seller_confirmed": (
            "⚖️ <b>Сделка #{deal_id}:</b>\n"
            "<blockquote>Сумма: {amount} {curr_label}\nОписание: {item}</blockquote>\n\n"
            "<i>Статус сделки: покупатель успешно оплатил, продавец подтвердил передачу товара</i>\n\n"
            "<i>Ожидайте проверки покупателем и подтверждения перевода на аккаунт @{sup}. "
            "Если товар не был передан на @{sup}, покупатель не сможет подтвердить получение, а вы не получите оплату!</i>"
        ),
        "buyer_confirm_prompt": (
            "⚖️ <b>Сделка #{deal_id}:</b>\n"
            "<blockquote>Сумма: {amount} {curr_label}\nОписание: {item}</blockquote>\n\n"
            "⭐️ Статус сделки: <u>покупатель оплатил, продавец подтвердил передачу товара</u>\n\n"
            "<i>Проверьте передачу товара на @{sup} и подтвердите это в системе бота. "
            "После подтверждения оплата будет безвозвратно отправлена продавцу, а товар — отправлен вам!</i>"
        ),
        "deal_done": (
            "⚖️ <b>Сделка #{deal_id}:</b>\n"
            "<blockquote>Сумма: {amount} {curr_label}\nОписание: {item}</blockquote>\n\n"
            "⭐️ Статус сделки: <u>СДЕЛКА УСПЕШНО ЗАВЕРШЕНА</u>\n\n"
            "Ожидайте поступления оплаты на указанный вами ранее кошелёк!"
        ),
        "back": "← Назад",
    },
    "en": {
        "choose_lang": "🇬🇧 Select language:\n🇷🇺 Выберите язык:\n🇨🇳 选择语言:\n🇸🇦 اختر اللغة:",
        "lang_saved": "✅ Language saved: English",
        "main_menu": f"<b>Bot · Official OTC Platform</b>\n\n💬 Support: @{SUPPORT_USERNAME}",
        "ref_title": "👥 <b>Referral program:</b>\n\n🔗 <code>{link}</code>\n\n<b>Invited ({count}):</b>\n{refs}",
        "no_refs": "No referrals yet.",
        "req_menu": "💳 <b>Choose wallet to add:</b>",
        "ask_gram": "✏️ <b>Enter GRAM wallet address:</b>",
        "bad_gram": "❌ <b>Invalid GRAM wallet address!</b>",
        "ask_card": "✏️ <b>Enter card number and bank (optional):</b>",
        "bad_card": "❌ Enter a valid 16-digit card number.",
        "req_saved": "✅ Payment details saved!",
        "profile": "👤 <b>Profile:</b>\n\n📊 <b>Deals:</b> {deals}\n⭐️ <b>Level:</b> {level}\n📈 <b>Rating:</b> {stars} {rating:.1f}/5 ({reviews})",
        "withdraw_info": "💸 Contact support: @{sup}",
        "choose_curr": "💱 <b>Choose deal currency:</b>",
        "ask_amount": "💰 <b>Enter deal amount in {curr_label}:</b>",
        "bad_amount": "❌ Enter a positive number.",
        "ask_item": "📦 <b>What do you offer for {amount} {curr_label}?</b>",
        "deal_created": "✅ <b>Deal created!</b>\nID: <code>#{deal_id}</code>\nAmount: <b>{amount} {curr_label}</b>\nDescription: <b>{item}</b>\nLink: <code>{link}</code>",
        "buy_info": "⚖️ <b>Deal #{deal_id}:</b> {amount} {curr_label} — {item}\nSupport: @{sup}",
        "buy_confirm_q": "Confirm payment for deal <b>#{deal_id}</b> ({amount} {curr_label})?",
        "paid_buyer_top": "✅ Payment for deal <b>#{deal_id}</b> received!",
        "paid_buyer_card": "⚖️ Deal <b>#{deal_id}</b>: paid. Wait for transfer to @{sup}.",
        "paid_seller": "⚖️ Deal <b>#{deal_id}</b>: buyer paid. Transfer only to @{sup}.",
        "support_transfer_menu": "🎁 Send gifts to @{sup} for deal <b>#{deal_id}</b>.",
        "seller_confirmed": "⚖️ Deal <b>#{deal_id}</b>: seller confirmed transfer.",
        "buyer_confirm_prompt": "⚖️ Deal <b>#{deal_id}</b>: confirm receipt.",
        "deal_done": "⚖️ Deal <b>#{deal_id}</b>: <u>COMPLETED</u>.",
        "back": "← Back",
    },
    "zh": {
        "choose_lang": "🇨🇳 选择语言 / Select language:",
        "lang_saved": "✅ 语言已保存：中文",
        "main_menu": f"<b>Bot · 官方 OTC 平台</b>\n\n💬 客服：@{SUPPORT_USERNAME}",
        "ref_title": "👥 <b>推荐计划：</b>\n\n🔗 <code>{link}</code>\n\n<b>已邀请 ({count})：</b>\n{refs}",
        "no_refs": "暂无邀请。",
        "req_menu": "💳 <b>选择要添加的钱包：</b>",
        "ask_gram": "✏️ <b>请输入 GRAM 钱包地址：</b>",
        "bad_gram": "❌ <b>GRAM 钱包地址无效！</b>",
        "ask_card": "✏️ <b>请输入卡号和银行（可选）：</b>",
        "bad_card": "❌ 请输入 16 位银行卡号。",
        "req_saved": "✅ 收款信息已保存！",
        "profile": "👤 <b>个人资料：</b>\n\n📊 <b>成交数：</b> {deals}\n⭐️ <b>等级：</b> {level}\n📈 <b>评分：</b> {stars} {rating:.1f}/5 ({reviews})",
        "withdraw_info": "💸 提现请联系客服：@{sup}",
        "choose_curr": "💱 <b>选择交易币种：</b>",
        "ask_amount": "💰 <b>请输入 {curr_label} 金额：</b>",
        "bad_amount": "❌ 请输入有效数字。",
        "ask_item": "📦 <b>{amount} {curr_label} 对应什么物品？</b>",
        "deal_created": "✅ <b>交易已创建！</b>\n编号：<code>#{deal_id}</code>\n金额：<b>{amount} {curr_label}</b>\n描述：<b>{item}</b>\n链接：<code>{link}</code>",
        "buy_info": "⚖️ <b>交易 #{deal_id}：</b> {amount} {curr_label} — {item}\n客服：@{sup}",
        "buy_confirm_q": "确认支付交易 <b>#{deal_id}</b>（{amount} {curr_label}）？",
        "paid_buyer_top": "✅ 交易 <b>#{deal_id}</b> 已收款！",
        "paid_buyer_card": "⚖️ 交易 <b>#{deal_id}</b>：已支付，请等待转交至 @{sup}。",
        "paid_seller": "⚖️ 交易 <b>#{deal_id}</b>：买家已支付，仅转交至 @{sup}。",
        "support_transfer_menu": "🎁 请向 @{sup} 发送礼物（交易 <b>#{deal_id}</b>）。",
        "seller_confirmed": "⚖️ 交易 <b>#{deal_id}</b>：卖家已确认转交。",
        "buyer_confirm_prompt": "⚖️ 交易 <b>#{deal_id}</b>：请确认收货。",
        "deal_done": "⚖️ 交易 <b>#{deal_id}</b>：<u>已完成</u>。",
        "back": "← 返回",
    },
    "ar": {
        "choose_lang": "🇸🇦 اختر اللغة / Select language:",
        "lang_saved": "✅ تم حفظ اللغة: العربية",
        "main_menu": f"<b>Bot · منصة OTC الرسمية</b>\n\n💬 الدعم: @{SUPPORT_USERNAME}",
        "ref_title": "👥 <b>برنامج الإحالة:</b>\n\n🔗 <code>{link}</code>\n\n<b>المدعوون ({count}):</b>\n{refs}",
        "no_refs": "لا توجد إحالات بعد.",
        "req_menu": "💳 <b>اختر المحفظة للإضافة:</b>",
        "ask_gram": "✏️ <b>أدخل عنوان محفظة GRAM:</b>",
        "bad_gram": "❌ <b>عنوان محفظة GRAM غير صحيح!</b>",
        "ask_card": "✏️ <b>أدخل رقم البطاقة والبنك (اختياري):</b>",
        "bad_card": "❌ أدخل رقم بطاقة صحيحًا من 16 رقمًا.",
        "req_saved": "✅ تم حفظ البيانات!",
        "profile": "👤 <b>الملف الشخصي:</b>\n\n📊 <b>الصفقات الناجحة:</b> {deals}\n⭐️ <b>المستوى:</b> {level}\n📈 <b>التقييم:</b> {stars} {rating:.1f}/5 ({reviews})",
        "withdraw_info": "💸 للسحب تواصل مع الدعم: @{sup}",
        "choose_curr": "💱 <b>اختر عملة الصفقة:</b>",
        "ask_amount": "💰 <b>أدخل مبلغ الصفقة بـ {curr_label}:</b>",
        "bad_amount": "❌ أدخل رقمًا صحيحًا.",
        "ask_item": "📦 <b>ماذا تقدم مقابل {amount} {curr_label}؟</b>",
        "deal_created": "✅ <b>تم إنشاء الصفقة!</b>\nالرقم: <code>#{deal_id}</code>\nالمبلغ: <b>{amount} {curr_label}</b>\nالوصف: <b>{item}</b>\nالرابط: <code>{link}</code>",
        "buy_info": "⚖️ <b>الصفقة #{deal_id}:</b> {amount} {curr_label} — {item}\nالدعم: @{sup}",
        "buy_confirm_q": "هل أنت متأكد من إتمام الدفع للصفقة <b>#{deal_id}</b>؟",
        "paid_buyer_top": "✅ تم استلام الدفع للصفقة <b>#{deal_id}</b>!",
        "paid_buyer_card": "⚖️ الصفقة <b>#{deal_id}</b>: تم الدفع، بانتظار التحويل إلى @{sup}.",
        "paid_seller": "⚖️ الصفقة <b>#{deal_id}</b>: دفع المشتري، حوّل فقط إلى @{sup}.",
        "support_transfer_menu": "🎁 أرسل الهدايا إلى @{sup} للصفقة <b>#{deal_id}</b>.",
        "seller_confirmed": "⚖️ الصفقة <b>#{deal_id}</b>: أكد البائع التسليم.",
        "buyer_confirm_prompt": "⚖️ الصفقة <b>#{deal_id}</b>: أكد الاستلام.",
        "deal_done": "⚖️ الصفقة <b>#{deal_id}</b>: <u>مكتملة بنجاح</u>.",
        "back": "← رجوع",
    },
}


def init_db() -> sqlite3.Connection:
    conn = sqlite3.connect("bot.db", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT,
            lang TEXT DEFAULT 'ru',
            referrer_id INTEGER,
            gram_wallet TEXT,
            card_details TEXT,
            deals_count INTEGER DEFAULT 0,
            rating REAL DEFAULT 0.0,
            reviews_count INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS deals (
            deal_id TEXT PRIMARY KEY,
            seller_id INTEGER NOT NULL,
            buyer_id INTEGER,
            currency TEXT NOT NULL,
            amount TEXT NOT NULL,
            item TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'created',
            seller_confirmed INTEGER DEFAULT 0,
            buyer_confirmed INTEGER DEFAULT 0
        );
        """
    )
    conn.commit()
    return conn


DB = init_db()


def ensure_user(user_id: int, username: Optional[str], full_name: str, ref_id: Optional[int] = None) -> sqlite3.Row:
    row = DB.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if not row:
        valid_ref = ref_id if (ref_id and ref_id != user_id) else None
        DB.execute(
            "INSERT INTO users (user_id, username, full_name, referrer_id) VALUES (?, ?, ?, ?)",
            (user_id, username or "", full_name or "", valid_ref),
        )
        DB.commit()
        row = DB.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    else:
        DB.execute(
            "UPDATE users SET username = ?, full_name = ? WHERE user_id = ?",
            (username or "", full_name or "", user_id),
        )
        DB.commit()
    return row


def resolve_user_id(token: str) -> Optional[int]:
    token = token.strip().lstrip("@")
    if token.isdigit():
        return int(token)
    row = DB.execute("SELECT user_id FROM users WHERE LOWER(username) = LOWER(?)", (token,)).fetchone()
    return int(row["user_id"]) if row else None


def get_lang(user_id: int) -> str:
    row = DB.execute("SELECT lang FROM users WHERE user_id = ?", (user_id,)).fetchone()
    return row["lang"] if row and row["lang"] in TEXTS else "ru"


def t(user_id: int, key: str) -> str:
    lang = get_lang(user_id)
    return TEXTS[lang].get(key, TEXTS["ru"].get(key, key))


def find_banner() -> Optional[Path]:
    for path in BANNER_CANDIDATES:
        if path.exists() and path.is_file():
            return path
    return None


def main_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎁 Создать сделку")],
            [KeyboardButton(text="👤 Профиль")],
            [KeyboardButton(text="💳 Вывод"), KeyboardButton(text="✨ Реквизиты")],
            [KeyboardButton(text="👥 Рефералы"), KeyboardButton(text="🌐 Язык")],
            [KeyboardButton(text="💬 Поддержка")],
        ],
        resize_keyboard=True,
    )


def back_inline_kb(target: str = "main", label: str = "← Назад") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=label, callback_data=f"back:{target}")]]
    )


def lang_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=title, callback_data=f"lang:{code}")]
            for code, title in LANGS.items()
        ]
        + [[InlineKeyboardButton(text="← Назад", callback_data="back:main")]]
    )


def req_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💎 Добавить GRAM", callback_data="req:gram")],
            [InlineKeyboardButton(text="💳 Добавить карту", callback_data="req:card")],
            [InlineKeyboardButton(text="← Назад", callback_data="back:main")],
        ]
    )


def curr_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💎 GRAM", callback_data="curr:gram")],
            [InlineKeyboardButton(text="💳 Карта", callback_data="curr:card")],
            [InlineKeyboardButton(text="⭐️ Звёзды", callback_data="curr:stars")],
            [InlineKeyboardButton(text="← Назад", callback_data="back:main")],
        ]
    )


def format_stars(rating: float) -> str:
    filled = max(0, min(5, round(rating)))
    return "★" * filled + "☆" * (5 - filled)


def format_level(deals: int) -> str:
    if deals >= 50:
        return "Эксперт"
    if deals >= 10:
        return "Проверенный"
    return "Новичок"


class BotStates(StatesGroup):
    waiting_gram = State()
    waiting_card = State()
    waiting_amount = State()
    waiting_item = State()


router = Router()


async def send_banner_or_text(message: Message, text: str, reply_markup=None) -> None:
    banner = find_banner()
    if banner:
        media = FSInputFile(banner)
        try:
            await message.answer_animation(media, caption=text, reply_markup=reply_markup)
            return
        except Exception:
            await message.answer_video(media, caption=text, reply_markup=reply_markup)
            return
    await message.answer(text, reply_markup=reply_markup)


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext) -> None:
    await state.clear()
    user = message.from_user
    args = (command.args or "").strip()

    ref_id: Optional[int] = None
    if args.startswith("ref_"):
        try:
            ref_id = int(args.removeprefix("ref_"))
        except ValueError:
            ref_id = None

    ensure_user(user.id, user.username, user.full_name, ref_id=ref_id)

    if args:
        deal_id = args.removeprefix("deal_")
        deal = DB.execute("SELECT deal_id FROM deals WHERE deal_id = ?", (deal_id,)).fetchone()
        if deal:
            await show_deal_for_buyer(message, deal_id)
            return

    await send_banner_or_text(message, t(user.id, "choose_lang"), reply_markup=lang_kb())


@router.callback_query(F.data.startswith("lang:"))
async def cb_set_lang(callback: CallbackQuery) -> None:
    lang = callback.data.split(":", 1)[1]
    if lang not in TEXTS:
        return
    uid = callback.from_user.id
    DB.execute("UPDATE users SET lang = ? WHERE user_id = ?", (lang, uid))
    DB.commit()
    await callback.answer(t(uid, "lang_saved"))
    await send_banner_or_text(callback.message, t(uid, "main_menu"), reply_markup=main_menu_kb())


@router.callback_query(F.data.startswith("back:"))
async def cb_back(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    target = callback.data.split(":", 1)[1]
    uid = callback.from_user.id
    if target == "req":
        await send_banner_or_text(callback.message, t(uid, "req_menu"), reply_markup=req_kb())
    else:
        await send_banner_or_text(callback.message, t(uid, "main_menu"), reply_markup=main_menu_kb())
    await callback.answer()


# --- Скрытые команды (доступны всем, в меню бота не отображаются) ---
@router.message(Command("set_sdel"))
async def cmd_set_sdel(message: Message, command: CommandObject) -> None:
    parts = (command.args or "").split()
    if len(parts) < 1:
        await message.answer("Использование: <code>/set_sdel &lt;кол-во&gt; [юз/айди]</code>")
        return
    try:
        count = int(parts[0])
        if count < 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Укажите число >= 0.")
        return
    target_id = resolve_user_id(parts[1]) if len(parts) > 1 else message.from_user.id
    if not target_id:
        await message.answer("❌ Пользователь не найден.")
        return
    ensure_user(target_id, None, str(target_id))
    DB.execute("UPDATE users SET deals_count = ? WHERE user_id = ?", (count, target_id))
    DB.commit()
    await message.answer(f"✅ Успешных сделок для <code>{target_id}</code>: <b>{count}</b>")


@router.message(Command("set_ret"))
async def cmd_set_ret(message: Message, command: CommandObject) -> None:
    parts = (command.args or "").split()
    if len(parts) < 1:
        await message.answer("Использование: <code>/set_ret &lt;0..5&gt; [отзывов] [юз/айди]</code>")
        return
    try:
        rating = float(parts[0].replace(",", "."))
        if not (0.0 <= rating <= 5.0):
            raise ValueError
        reviews = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
    except ValueError:
        await message.answer("❌ Рейтинг должен быть от 0 до 5.")
        return
    target_token = parts[2] if len(parts) > 2 else (parts[1] if len(parts) > 1 and not parts[1].isdigit() else str(message.from_user.id))
    target_id = resolve_user_id(target_token) or message.from_user.id
    ensure_user(target_id, None, str(target_id))
    DB.execute("UPDATE users SET rating = ?, reviews_count = ? WHERE user_id = ?", (rating, reviews, target_id))
    DB.commit()
    await message.answer(f"✅ Рейтинг для <code>{target_id}</code>: <b>{rating:.1f}/5 ({reviews})</b>")


@router.message(Command("twodeal"))
async def cmd_twodeal(message: Message, command: CommandObject, bot: Bot) -> None:
    token = (command.args or "").strip()
    if not token:
        await message.answer("Использование: <code>/twodeal &lt;юз/айди&gt;</code>")
        return
    target_id = resolve_user_id(token)
    if not target_id:
        await message.answer("❌ Пользователь не найден.")
        return
    await bot.send_message(target_id, "ℹ️ Уведомление о <b>второй сделке</b>.")
    await message.answer("✅ Отправлено.")


@router.message(Command("threedeal"))
async def cmd_threedeal(message: Message, command: CommandObject, bot: Bot) -> None:
    token = (command.args or "").strip()
    if not token:
        await message.answer("Использование: <code>/threedeal &lt;юз/айди&gt;</code>")
        return
    target_id = resolve_user_id(token)
    if not target_id:
        await message.answer("❌ Пользователь не найден.")
        return
    await bot.send_message(target_id, "ℹ️ Уведомление о <b>третьей сделке</b>.")
    await message.answer("✅ Отправлено.")


@router.message(Command("send"))
async def cmd_send(message: Message, command: CommandObject, bot: Bot) -> None:
    raw = (command.args or "").strip()
    if " " not in raw:
        await message.answer("Использование: <code>/send &lt;текст&gt; &lt;юз/айди&gt;</code>")
        return
    text, target_token = raw.rsplit(" ", 1)
    target_id = resolve_user_id(target_token)
    if not target_id:
        await message.answer("❌ Пользователь не найден.")
        return
    await bot.send_message(target_id, text)
    await message.answer("✅ Сообщение отправлено.")


# --- Главное меню ---
@router.message(F.text == "🌐 Язык")
async def menu_lang(message: Message) -> None:
    await send_banner_or_text(message, t(message.from_user.id, "choose_lang"), reply_markup=lang_kb())


@router.message(F.text == "💬 Поддержка")
async def menu_support(message: Message) -> None:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💬 Открыть поддержку", url=f"https://t.me/{SUPPORT_USERNAME}")],
            [InlineKeyboardButton(text=t(message.from_user.id, "back"), callback_data="back:main")],
        ]
    )
    await message.answer(f"💬 Поддержка: @{SUPPORT_USERNAME}", reply_markup=kb)


@router.message(F.text == "👥 Рефералы")
async def menu_refs(message: Message, bot: Bot) -> None:
    uid = message.from_user.id
    me = await bot.get_me()
    link = f"https://t.me/{me.username}?start=ref_{uid}"
    rows = DB.execute(
        "SELECT user_id, username, full_name FROM users WHERE referrer_id = ?", (uid,)
    ).fetchall()
    refs_text = (
        "\n".join(
            f"• {r['full_name'] or r['user_id']}" + (f" (@{r['username']})" if r["username"] else "")
            for r in rows
        )
        if rows
        else t(uid, "no_refs")
    )
    text = t(uid, "ref_title").format(link=link, count=len(rows), refs=refs_text)
    await send_banner_or_text(message, text, reply_markup=back_inline_kb("main", t(uid, "back")))


@router.message(F.text == "👤 Профиль")
async def menu_profile(message: Message) -> None:
    uid = message.from_user.id
    user = ensure_user(uid, message.from_user.username, message.from_user.full_name)
    deals = user["deals_count"]
    rating = user["rating"]
    reviews = user["reviews_count"]
    text = t(uid, "profile").format(
        deals=deals,
        level=format_level(deals),
        stars=format_stars(rating),
        rating=rating,
        reviews=reviews,
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💳 Вывод", callback_data="action:withdraw")],
            [InlineKeyboardButton(text=t(uid, "back"), callback_data="back:main")],
        ]
    )
    await send_banner_or_text(message, text, reply_markup=kb)


@router.message(F.text == "💳 Вывод")
@router.callback_query(F.data == "action:withdraw")
async def menu_withdraw(event: Message | CallbackQuery) -> None:
    msg = event.message if isinstance(event, CallbackQuery) else event
    uid = event.from_user.id
    await msg.answer(
        t(uid, "withdraw_info").format(sup=SUPPORT_USERNAME),
        reply_markup=back_inline_kb("main", t(uid, "back")),
    )
    if isinstance(event, CallbackQuery):
        await event.answer()


# --- Реквизиты ---
@router.message(F.text == "✨ Реквизиты")
async def menu_requisites(message: Message) -> None:
    uid = message.from_user.id
    await send_banner_or_text(message, t(uid, "req_menu"), reply_markup=req_kb())


@router.callback_query(F.data == "req:gram")
async def cb_req_gram(callback: CallbackQuery, state: FSMContext) -> None:
    uid = callback.from_user.id
    await state.set_state(BotStates.waiting_gram)
    await callback.message.answer(t(uid, "ask_gram"), reply_markup=back_inline_kb("req", t(uid, "back")))
    await callback.answer()


@router.message(BotStates.waiting_gram)
async def process_gram(message: Message, state: FSMContext) -> None:
    uid = message.from_user.id
    addr = (message.text or "").strip()
    if not TON_ADDR_RE.match(addr):
        await message.answer(t(uid, "bad_gram"), reply_markup=back_inline_kb("req", t(uid, "back")))
        return
    DB.execute("UPDATE users SET gram_wallet = ? WHERE user_id = ?", (addr, uid))
    DB.commit()
    await state.clear()
    await message.answer(t(uid, "req_saved"), reply_markup=main_menu_kb())


@router.callback_query(F.data == "req:card")
async def cb_req_card(callback: CallbackQuery, state: FSMContext) -> None:
    uid = callback.from_user.id
    await state.set_state(BotStates.waiting_card)
    await callback.message.answer(t(uid, "ask_card"), reply_markup=back_inline_kb("req", t(uid, "back")))
    await callback.answer()


@router.message(BotStates.waiting_card)
async def process_card(message: Message, state: FSMContext) -> None:
    uid = message.from_user.id
    raw = (message.text or "").strip()
    digits = re.sub(r"\D", "", raw)
    if raw and len(digits) != 16:
        await message.answer(t(uid, "bad_card"), reply_markup=back_inline_kb("req", t(uid, "back")))
        return
    DB.execute("UPDATE users SET card_details = ? WHERE user_id = ?", (raw, uid))
    DB.commit()
    await state.clear()
    await message.answer(t(uid, "req_saved"), reply_markup=main_menu_kb())


# --- Создание сделки ---
@router.message(F.text == "🎁 Создать сделку")
async def menu_create_deal(message: Message) -> None:
    uid = message.from_user.id
    await send_banner_or_text(message, t(uid, "choose_curr"), reply_markup=curr_kb())


@router.callback_query(F.data.startswith("curr:"))
async def cb_choose_curr(callback: CallbackQuery, state: FSMContext) -> None:
    uid = callback.from_user.id
    curr = callback.data.split(":", 1)[1]
    user = ensure_user(uid, callback.from_user.username, callback.from_user.full_name)

    if curr == "gram" and not user["gram_wallet"]:
        await callback.answer(
            "⛔️ У вас ещё не добавлен реквизит GRAM!\n\nДобавьте его здесь: Главное меню → Реквизиты → Добавить GRAM",
            show_alert=True,
        )
        return
    if curr == "card" and not user["card_details"]:
        await callback.answer(
            "⛔️ У вас ещё не добавлен реквизит Карта!\n\nДобавьте его здесь: Главное меню → Реквизиты → Добавить карту",
            show_alert=True,
        )
        return

    labels = {"gram": "GRAM", "card": "картах", "stars": "⭐️"}
    await state.update_data(currency=curr, curr_label=labels.get(curr, curr))
    await state.set_state(BotStates.waiting_amount)
    await send_banner_or_text(
        callback.message,
        t(uid, "ask_amount").format(curr_label=labels.get(curr, curr)),
        reply_markup=back_inline_kb("main", t(uid, "back")),
    )
    await callback.answer()


@router.message(BotStates.waiting_amount)
async def process_amount(message: Message, state: FSMContext) -> None:
    uid = message.from_user.id
    text = (message.text or "").replace(",", ".").strip()
    try:
        val = float(text)
        if val <= 0:
            raise ValueError
    except ValueError:
        await message.answer(t(uid, "bad_amount"), reply_markup=back_inline_kb("main", t(uid, "back")))
        return

    data = await state.get_data()
    await state.update_data(amount=text)
    await state.set_state(BotStates.waiting_item)
    await send_banner_or_text(
        message,
        t(uid, "ask_item").format(amount=text, curr_label=data["curr_label"]),
        reply_markup=back_inline_kb("main", t(uid, "back")),
    )


@router.message(BotStates.waiting_item)
async def process_item(message: Message, state: FSMContext, bot: Bot) -> None:
    uid = message.from_user.id
    item = (message.text or "").strip()
    if not item:
        return
    data = await state.get_data()
    await state.clear()

    deal_id = secrets.token_hex(4)
    me = await bot.get_me()
    link = f"https://t.me/{me.username}?start={deal_id}"

    DB.execute(
        "INSERT INTO deals (deal_id, seller_id, currency, amount, item) VALUES (?, ?, ?, ?, ?)",
        (deal_id, uid, data["currency"], data["amount"], item),
    )
    DB.commit()

    share_url = f"https://t.me/share/url?url={quote(link)}&text={quote(f'Сделка #{deal_id}')}"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔗 Поделиться ссылкой", url=share_url)],
            [InlineKeyboardButton(text="❌ Отмена", callback_data=f"cancel_deal:{deal_id}")],
        ]
    )
    text = t(uid, "deal_created").format(
        deal_id=deal_id,
        curr_label=data["curr_label"],
        amount=data["amount"],
        item=item,
        link=link,
    )
    await send_banner_or_text(message, text, reply_markup=kb)


@router.callback_query(F.data.startswith("cancel_deal:"))
async def cb_cancel_deal(callback: CallbackQuery) -> None:
    deal_id = callback.data.split(":", 1)[1]
    uid = callback.from_user.id
    DB.execute("DELETE FROM deals WHERE deal_id = ? AND seller_id = ? AND status = 'created'", (deal_id, uid))
    DB.commit()
    await send_banner_or_text(callback.message, t(uid, "main_menu"), reply_markup=main_menu_kb())
    await callback.answer("Сделка отменена")


# --- Покупка и жизненный цикл сделки ---
async def show_deal_for_buyer(message: Message, deal_id: str) -> None:
    uid = message.from_user.id
    deal_id = deal_id.lstrip("#")
    deal = DB.execute("SELECT * FROM deals WHERE deal_id = ?", (deal_id,)).fetchone()
    if not deal:
        await message.answer("❌ Сделка не найдена.")
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💬 Поддержка", url=f"https://t.me/{SUPPORT_USERNAME}")],
            [InlineKeyboardButton(text="✅ Подтвердить оплату", callback_data=f"confirm_pay:{deal_id}")],
        ]
    )
    await message.answer(
        t(uid, "buy_info").format(
            deal_id=deal_id,
            amount=deal["amount"],
            curr_label=deal["currency"].upper(),
            item=deal["item"],
            sup=SUPPORT_USERNAME,
        ),
        reply_markup=kb,
    )


@router.message(Command("buy"))
async def cmd_buy(message: Message, command: CommandObject) -> None:
    deal_id = (command.args or "").strip().lstrip("#")
    if not deal_id:
        await message.answer("Использование: <code>/buy &lt;код-сделки&gt;</code>")
        return
    deal = DB.execute("SELECT * FROM deals WHERE deal_id = ?", (deal_id,)).fetchone()
    if not deal:
        await message.answer("❌ Сделка не найдена.")
        return
    buyer = message.from_user
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Точно оплатить", callback_data=f"pay:{deal_id}")],
        ]
    )
    await message.answer(
        t(buyer.id, "buy_confirm_q").format(
            deal_id=deal_id,
            buyer=buyer.full_name,
            buyer_id=buyer.id,
            amount=deal["amount"],
            curr_label=deal["currency"].upper(),
            item=deal["item"],
        ),
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("confirm_pay:"))
async def cb_confirm_pay(callback: CallbackQuery) -> None:
    deal_id = callback.data.split(":", 1)[1]
    deal = DB.execute("SELECT * FROM deals WHERE deal_id = ?", (deal_id,)).fetchone()
    if not deal:
        await callback.answer("Сделка не найдена", show_alert=True)
        return
    buyer = callback.from_user
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Точно оплатить", callback_data=f"pay:{deal_id}")],
        ]
    )
    await callback.message.answer(
        t(buyer.id, "buy_confirm_q").format(
            deal_id=deal_id,
            buyer=buyer.full_name,
            buyer_id=buyer.id,
            amount=deal["amount"],
            curr_label=deal["currency"].upper(),
            item=deal["item"],
        ),
        reply_markup=kb,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("pay:"))
async def cb_pay(callback: CallbackQuery, bot: Bot) -> None:
    deal_id = callback.data.split(":", 1)[1]
    buyer_id = callback.from_user.id
    deal = DB.execute("SELECT * FROM deals WHERE deal_id = ?", (deal_id,)).fetchone()
    if not deal:
        await callback.answer("Сделка не найдена", show_alert=True)
        return
    if deal["status"] != "created":
        await callback.answer("Сделка уже оплачена или завершена", show_alert=True)
        return

    DB.execute(
        "UPDATE deals SET buyer_id = ?, status = 'paid' WHERE deal_id = ?",
        (buyer_id, deal_id),
    )
    DB.commit()

    await callback.message.answer(t(buyer_id, "paid_buyer_top").format(deal_id=deal_id))
    await callback.message.answer(
        t(buyer_id, "paid_buyer_card").format(
            deal_id=deal_id,
            amount=deal["amount"],
            curr_label=deal["currency"].upper(),
            item=deal["item"],
            sup=SUPPORT_USERNAME,
        )
    )

    seller_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎁 Передать", callback_data=f"to_sup:{deal_id}")],
            [InlineKeyboardButton(text="✅ Подтвердить передачу", callback_data=f"s_conf:{deal_id}")],
            [InlineKeyboardButton(text="💬 Поддержка", url=f"https://t.me/{SUPPORT_USERNAME}")],
        ]
    )
    await bot.send_message(
        deal["seller_id"],
        t(deal["seller_id"], "paid_seller").format(
            deal_id=deal_id,
            amount=deal["amount"],
            curr_label=deal["currency"].upper(),
            item=deal["item"],
            sup=SUPPORT_USERNAME,
        ),
        reply_markup=seller_kb,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("to_sup:"))
async def cb_to_support(callback: CallbackQuery) -> None:
    deal_id = callback.data.split(":", 1)[1]
    uid = callback.from_user.id
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💬 Перейти в поддержку", url=f"https://t.me/{SUPPORT_USERNAME}")],
            [InlineKeyboardButton(text="✅ Подтвердить передачу", callback_data=f"s_conf:{deal_id}")],
        ]
    )
    await callback.message.answer(
        t(uid, "support_transfer_menu").format(deal_id=deal_id, sup=SUPPORT_USERNAME),
        reply_markup=kb,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("s_conf:"))
async def cb_seller_confirm(callback: CallbackQuery, bot: Bot) -> None:
    deal_id = callback.data.split(":", 1)[1]
    deal = DB.execute("SELECT * FROM deals WHERE deal_id = ?", (deal_id,)).fetchone()
    if not deal:
        await callback.answer("Сделка не найдена", show_alert=True)
        return

    DB.execute("UPDATE deals SET seller_confirmed = 1, status = 'transferred' WHERE deal_id = ?", (deal_id,))
    DB.commit()

    seller_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💬 Поддержка", url=f"https://t.me/{SUPPORT_USERNAME}")],
        ]
    )
    await callback.message.answer(
        t(deal["seller_id"], "seller_confirmed").format(
            deal_id=deal_id,
            amount=deal["amount"],
            curr_label=deal["currency"].upper(),
            item=deal["item"],
            sup=SUPPORT_USERNAME,
        ),
        reply_markup=seller_kb,
    )
    if deal["buyer_id"]:
        buyer_kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="✅ Подтвердить передачу", callback_data=f"b_conf:{deal_id}")],
                [InlineKeyboardButton(text="💬 Поддержка", url=f"https://t.me/{SUPPORT_USERNAME}")],
            ]
        )
        await bot.send_message(
            deal["buyer_id"],
            t(deal["buyer_id"], "buyer_confirm_prompt").format(
                deal_id=deal_id,
                amount=deal["amount"],
                curr_label=deal["currency"].upper(),
                item=deal["item"],
                sup=SUPPORT_USERNAME,
            ),
            reply_markup=buyer_kb,
        )
    await callback.answer()


@router.callback_query(F.data.startswith("b_conf:"))
async def cb_buyer_confirm(callback: CallbackQuery, bot: Bot) -> None:
    deal_id = callback.data.split(":", 1)[1]
    deal = DB.execute("SELECT * FROM deals WHERE deal_id = ?", (deal_id,)).fetchone()
    if not deal or deal["status"] == "completed":
        await callback.answer("Уже завершено", show_alert=True)
        return

    DB.execute("UPDATE deals SET buyer_confirmed = 1, status = 'completed' WHERE deal_id = ?", (deal_id,))
    DB.execute("UPDATE users SET deals_count = deals_count + 1 WHERE user_id = ?", (deal["seller_id"],))
    DB.commit()

    done_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💬 Поддержка", url=f"https://t.me/{SUPPORT_USERNAME}")],
        ]
    )
    done_seller = t(deal["seller_id"], "deal_done").format(
        deal_id=deal_id,
        amount=deal["amount"],
        curr_label=deal["currency"].upper(),
        item=deal["item"],
    )
    await bot.send_message(deal["seller_id"], done_seller, reply_markup=done_kb)
    if deal["buyer_id"]:
        done_buyer = t(deal["buyer_id"], "deal_done").format(
            deal_id=deal_id,
            amount=deal["amount"],
            curr_label=deal["currency"].upper(),
            item=deal["item"],
        )
        await bot.send_message(deal["buyer_id"], done_buyer, reply_markup=done_kb)
    await callback.answer()


async def main() -> None:
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await bot.set_my_commands([], scope=BotCommandScopeDefault())

    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
