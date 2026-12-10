import os
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

TOKEN = os.getenv("BOT_TOKEN")

keyboard = ReplyKeyboardMarkup(
    [["🎁 Получить номер"], ["ℹ️ Информация", "🆘 Помощь"]],
    resize_keyboard=True
)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Привет! Добро пожаловать! 🤖",
        reply_markup=keyboard
    )

async def message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    choice = update.message.text

    if choice == "🎁 Получить номер":
        await update.message.reply_text(
            "Бесплатно доступен один номер на пользователя. "
            "Подключение сервиса выдачи номеров ещё не завершено."
        )
    elif choice == "ℹ️ Информация":
        await update.message.reply_text("Это наш бот!")
    elif choice == "🆘 Помощь":
        await update.message.reply_text("Напиши /start для открытия меню.")
    else:
        await update.message.reply_text("Выбери кнопку в меню 👇")

def main():
    if not TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN")

    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message))
    app.run_polling()

if __name__ == "__main__":
    main()
