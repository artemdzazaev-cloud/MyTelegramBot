import os
import json
import random

from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = os.getenv("BOT_TOKEN")

# Только эти пользователи могут открыть админ-панель
ADMIN_IDS = {8755199628}

DB_FILE = "strogram_db.json"

MENU = ReplyKeyboardMarkup(
    [
        ["📱 Получить номер", "🔐 Получить SMS-код"],
        ["📋 Мои номера", "🛒 Магазин"],
        ["💰 Мой баланс", "👤 Мой профиль"],
        ["🆘 Поддержка"],
    ],
    resize_keyboard=True,
)


def load_db():
    if not os.path.exists(DB_FILE):
        return {}

    try:
        with open(DB_FILE, "r", encoding="utf-8") as file:
            return json.load(file)
    except (json.JSONDecodeError, OSError):
        return {}


def save_db(db):
    with open(DB_FILE, "w", encoding="utf-8") as file:
        json.dump(db, file, ensure_ascii=False, indent=4)


def get_user(db, user_id):
    user_id = str(user_id)

    if user_id not in db:
        db[user_id] = {
            "balance": 0,
            "number": None,
            "code": None,
            "free_used": False,
        }

    return db[user_id]


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Добро пожаловать в StroGram!\n\n"
        "📱 Здесь ты можешь посмотреть доступные номера.\n"
        "🎁 Каждому пользователю доступен один тестовый номер.\n\n"
        "Выбери действие в меню:",
        reply_markup=MENU,
    )


async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    user_id = update.effective_user.id

    db = load_db()
    user = get_user(db, user_id)

    if text == "📱 Получить номер":
        if user["free_used"]:
            await update.message.reply_text(
                "❌ Ты уже использовал бесплатный тестовый номер.\n\n"
                "Повторная выдача недоступна.",
                reply_markup=MENU,
            )
        else:
            number = "+999" + str(random.randint(100000000, 999999999))
            code = str(random.randint(100000, 999999))

            user["number"] = number
            user["code"] = code
            user["free_used"] = True

            await update.message.reply_text(
                "🎁 ТЕСТОВЫЙ НОМЕР ВЫДАН!\n\n"
                f"📱 Номер: {number}\n"
                f"🔐 Тестовый SMS-код: {code}\n\n"
                "⚠️ Это демонстрационные данные. "
                "Номер и код не работают для настоящих аккаунтов.",
                reply_markup=MENU,
            )

    elif text == "🔐 Получить SMS-код":
        if user["code"] is None:
            await update.message.reply_text(
                "❌ Сначала получи тестовый номер.",
                reply_markup=MENU,
            )
        else:
            await update.message.reply_text(
                "🔐 ТВОЙ ТЕСТОВЫЙ КОД\n\n"
                f"Код: {user['code']}\n\n"
                "⚠️ Это демонстрационный код, не настоящий SMS.",
                reply_markup=MENU,
            )

    elif text == "📋 Мои номера":
        if user["number"] is None:
            await update.message.reply_text(
                "📋 У тебя пока нет номеров.",
                reply_markup=MENU,
            )
        else:
            await update.message.reply_text(
                "📋 МОИ НОМЕРА\n\n"
                f"📱 {user['number']}\n"
                "Статус: тестовый",
                reply_markup=MENU,
            )

    elif text == "🛒 Магазин":
        shop_keyboard = ReplyKeyboardMarkup(
            [
                ["🇺🇳 Купить номер +888"],
                ["⬅️ Назад"],
            ],
            resize_keyboard=True,
        )

        await update.message.reply_text(
            "🛒 МАГАЗИН StroGram\n\n"
            "🇺🇳 Виртуальный номер +888\n"
            "Статус: ❌ Недоступно\n\n"
            "Выбери товар:",
            reply_markup=shop_keyboard,
        )

    elif text == "🇺🇳 Купить номер +888":
        await update.message.reply_text(
            "❌ Номер +888 сейчас недоступен.\n\n"
            "Попробуй позже.",
            reply_markup=MENU,
        )

    elif text == "⬅️ Назад":
        await update.message.reply_text(
            "Главное меню StroGram:",
            reply_markup=MENU,
        )

    elif text == "💰 Мой баланс":
        await update.message.reply_text(
            "💰 ТВОЙ БАЛАНС\n\n"
            f"Баланс: {user['balance']} ₽",
            reply_markup=MENU,
        )

    elif text == "👤 Мой профиль":
        await update.message.reply_text(
            "👤 МОЙ ПРОФИЛЬ\n\n"
            f"🆔 ID: {user_id}\n"
            f"💰 Баланс: {user['balance']} ₽\n"
            f"📱 Номер: {user['number'] or 'Нет'}\n"
            f"🎁 Бесплатный номер: "
            f"{'Использован' if user['free_used'] else 'Доступен'}",
            reply_markup=MENU,
        )

    elif text == "🆘 Поддержка":
        await update.message.reply_text(
            "🆘 ПОДДЕРЖКА StroGram\n\n"
            "Если возникла проблема, обратись к администратору.",
            reply_markup=MENU,
        )

    else:
        await update.message.reply_text(
            "Выбери действие с помощью кнопок меню.",
            reply_markup=MENU,
        )

    save_db(db)


async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if user_id not in ADMIN_IDS:
        await update.message.reply_text("⛔ Доступ запрещён.")
        return

    db = load_db()

    total_users = len(db)
    total_numbers = sum(
        1 for user in db.values()
        if user.get("number") is not None
    )

    await update.message.reply_text(
        "👑 АДМИН-ПАНЕЛЬ StroGram\n\n"
        f"👥 Пользователей: {total_users}\n"
        f"📱 Выдано тестовых номеров: {total_numbers}\n\n"
        "Доступ разрешён только администраторам."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "ℹ️ StroGram\n\n"
        "/start — главное меню\n"
        "/admin — админ-панель\n"
        "/help — помощь"
    )


def main():
    if not BOT_TOKEN:
        raise RuntimeError("Не задана переменная BOT_TOKEN!")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle)
    )

    print("StroGram запущен!")
    app.run_polling()


if __name__ == "__main__":
    main()
