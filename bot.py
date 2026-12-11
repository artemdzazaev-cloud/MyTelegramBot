import os
import logging
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ContextTypes, filters
)

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = 8755199628

users = set()

MENU = ReplyKeyboardMarkup(
    [
        ["🎁 Получить номер"],
        ["ℹ️ Информация", "🆘 Помощь"]
    ],
    resize_keyboard=True
)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Привет! Это тестовый сервис номеров.\nВыбери действие:",
        reply_markup=MENU
    )

async def message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    text = update.message.text

    if text == "🎁 Получить номер":
        if uid in users:
            await update.message.reply_text(
                "Бесплатный тест уже использован. "
                "Настоящие номера пока не подключены."
            )
        else:
            users.add(uid)
            await update.message.reply_text(
                "🧪 ТЕСТОВЫЙ НОМЕР\n\n"
                "+00000000000\n\n"
                "📩 Тестовое SMS:\n"
                "Ваш проверочный код: 123456\n\n"
                "Это демонстрация. Номер и SMS ненастоящие."
            )

    elif text == "ℹ️ Информация":
        await update.message.reply_text(
            "Сервис находится в тестовом режиме.\n"
            "Номера и SMS пока демонстрационные."
        )

    elif text == "🆘 Помощь":
        await update.message.reply_text(
            "Нажми «🎁 Получить номер», чтобы проверить тест."
        )

async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text(
        f"Панель администратора\nПользователей: {len(users)}"
    )

def main():
    if not TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN")
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message))
    app.run_polling()

if __name__ == "__main__":
    main()