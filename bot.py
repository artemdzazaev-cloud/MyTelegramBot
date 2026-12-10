import os
import sqlite3
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

TOKEN = os.getenv("BOT_TOKEN")
DB = "users.db"

keyboard = ReplyKeyboardMarkup(
    [
        ["🎁 Получить номер"],
        ["ℹ️ Информация", "🆘 Помощь"]
    ],
    resize_keyboard=True
)

def init_db():
    with sqlite3.connect(DB) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                received INTEGER DEFAULT 0
            )
        """)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Привет! 👋\nДобро пожаловать в нашего бота!",
        reply_markup=keyboard
    )

async def message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    choice = update.message.text

    if choice == "🎁 Получить номер":
        with sqlite3.connect(DB) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
                (user_id,)
            )
            received = conn.execute(
                "SELECT received FROM users WHERE user_id = ?",
                (user_id,)
            ).fetchone()[0]

            if received:
                await update.message.reply_text(
                    "Ты уже использовал свой бесплатный номер. 🎁"
                )
            else:
                await update.message.reply_text(
                    "🎁 Один бесплатный номер доступен каждому пользователю.\n\n"
                    "Сервис выдачи номеров пока подключается. Попробуй позже!"
                )

    elif choice == "ℹ️ Информация":
        await update.message.reply_text(
            "Здесь можно будет получить один бесплатный номер на пользователя."
        )

    elif choice == "🆘 Помощь":
        await update.message.reply_text(
            "Нажми «🎁 Получить номер», чтобы узнать о бесплатном номере."
        )

    else:
        await update.message.reply_text("Выбери кнопку в меню 👇", reply_markup=keyboard)

def main():
    if not TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN")

    init_db()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message))
    app.run_polling()

if __name__ == "__main__":
    main()
