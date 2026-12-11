import os
import json
import random

from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = 8755199628
DB_FILE = "demo_numbers.json"

keyboard = ReplyKeyboardMarkup(
    [
        ["🎁 Получить номер"],
        ["📱 Мои номера", "ℹ️ Информация"],
        ["🆘 Помощь"],
    ],
    resize_keyboard=True,
)

def load_db():
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def save_db(db):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Добро пожаловать!\n\n"
        "Здесь можно получить вымышленный демо-номер "
        "и тестовый SMS-код.\n\n"
        "⚠️ Это имитация. Номер и код не работают "
        "для входа в реальные аккаунты.",
        reply_markup=keyboard,
    )

async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = update.message.text
    db = load_db()
    uid = str(user.id)

    if text == "🎁 Получить номер":
        if uid in db:
            await update.message.reply_text(
                "❌ Ты уже получал бесплатный демо-номер.",
                reply_markup=keyboard,
            )
            return

        number = "+999" + "".join(
            str(random.randint(0, 9)) for _ in range(9)
        )
        code = "".join(
            str(random.randint(0, 9)) for _ in range(6)
        )

        db[uid] = {"number": number, "code": code}
        save_db(db)

        await update.message.reply_text(
            "🎉 Твой демо-номер:\n\n"
            f"📱 {number}\n\n"
            "📩 Демонстрационное SMS:\n"
            f"Код: {code}\n\n"
            "⚠️ Это вымышленные данные, не настоящий номер.",
            reply_markup=keyboard,
        )

    elif text == "📱 Мои номера":
        if uid not in db:
            await update.message.reply_text("У тебя пока нет номера.")
        else:
            await update.message.reply_text(
                f"📱 Номер: {db[uid]['number']}\n"
                f"📩 Тестовый код: {db[uid]['code']}"
            )

    elif text == "ℹ️ Информация":
        await update.message.reply_text(
            "ℹ️ Номера и SMS-коды генерируются ботом случайно. "
            "Это демонстрация, а не реальный приём SMS."
        )

    elif text == "🆘 Помощь":
        await update.message.reply_text(
            "Нажми «🎁 Получить номер», чтобы получить демо-номер."
        )

async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return

    db = load_db()
    await update.message.reply_text(
        f"🔐 Панель администратора\n\n"
        f"👥 Пользователей с номерами: {len(db)}"
    )

def main():
    if not BOT_TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN")

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    app.run_polling()

if __name__ == "__main__":
    main()