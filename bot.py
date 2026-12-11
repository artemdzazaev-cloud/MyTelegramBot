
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

ADMIN_MENU = ReplyKeyboardMarkup(
    [
        ["🛍 Товары", "➕ Добавить товар"],
        ["✏️ Изменить товар", "🗑 Удалить товар"],
        ["🏪 Статус магазина", "💳 Настройки пополнения"],
        ["📊 Статистика", "⬅️ Выйти из админки"],
    ],
    resize_keyboard=True,
)

DEFAULT_PRODUCTS = {
    "1": {
        "name": "Дополнительный номер",
        "price": 100,
        "active": False,
    },
    "2": {
        "name": "Значок Hold",
        "price": 50,
        "active": False,
    },
    "3": {
        "name": "Значок Major",
        "price": 75,
        "active": False,
    },
}


def load_db():
    if not os.path.exists(DB_FILE):
        return {}

    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def save_db(db):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=4)


def setup_db(db):
    db.setdefault("_settings", {
        "shop_active": True,
        "topup_active": False,
        "products": DEFAULT_PRODUCTS.copy(),
    })
    settings = db["_settings"]
    settings.setdefault("shop_active", True)
    settings.setdefault("topup_active", False)
    settings.setdefault("products", DEFAULT_PRODUCTS.copy())
    settings["products"].setdefault("1", DEFAULT_PRODUCTS["1"].copy())
    settings["products"].setdefault("2", DEFAULT_PRODUCTS["2"].copy())
    settings["products"].setdefault("3", DEFAULT_PRODUCTS["3"].copy())


def get_user(db, user_id):
    key = str(user_id)
    if key not in db:
        db[key] = {
            "balance": 0,
            "number": None,
            "code": None,
            "free_used": False,
            "purchases": [],
        }

    user = db[key]
    user.setdefault("balance", 0)
    user.setdefault("number", None)
    user.setdefault("code", None)
    user.setdefault("free_used", False)
    user.setdefault("purchases", [])
    return user


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Добро пожаловать в StroGram!\n\n"
        "🎁 Один бесплатный тестовый номер доступен каждому.\n"
        "Выбери действие:",
        reply_markup=MENU,
    )


async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("⛔ Доступ запрещён.")
        return

    db = load_db()
    setup_db(db)
    save_db(db)

    context.user_data["admin_mode"] = True
    context.user_data.pop("admin_action", None)

    await update.message.reply_text(
        "👑 StroGram — АДМИН-ПАНЕЛЬ\n\n"
        "Здесь ты можешь управлять магазином, товарами и ценами.",
        reply_markup=ADMIN_MENU,
    )


async def handle_admin(update, context, text, db):
    settings = db["_settings"]
    products = settings["products"]

    if text == "⬅️ Выйти из админки":
        context.user_data["admin_mode"] = False
        context.user_data.pop("admin_action", None)
        await update.message.reply_text(
            "Ты вышел из админ-панели.",
            reply_markup=MENU,
        )
        return

    if text == "🛍 Товары":
        lines = ["🛍 ТОВАРЫ StroGram\n"]
        for product_id, product in products.items():
            status = "🟢 Активен" if product["active"] else "🔴 Неактивен"
            lines.append(
                f"ID: {product_id}\n"
                f"Название: {product['name']}\n"
                f"Цена: {product['price']} ₽\n"
                f"Статус: {status}\n"
            )
        await update.message.reply_text("\n".join(lines), reply_markup=ADMIN_MENU)
        return

    if text == "➕ Добавить товар":
        context.user_data["admin_action"] = "add_product"
        await update.message.reply_text(
            "Отправь название нового товара.",
            reply_markup=ADMIN_MENU,
        )
        return

    if text == "✏️ Изменить товар":
        context.user_data["admin_action"] = "edit_product"
        await update.message.reply_text(
            "Отправь ID товара, который хочешь изменить.",
            reply_markup=ADMIN_MENU,
        )
        return

    if text == "🗑 Удалить товар":
        context.user_data["admin_action"] = "delete_product"
        await update.message.reply_text(
            "Отправь ID товара для удаления.",
            reply_markup=ADMIN_MENU,
        )
        return

    if text == "🏪 Статус магазина":
        settings["shop_active"] = not settings["shop_active"]
        status = "АКТИВЕН 🟢" if settings["shop_active"] else "НЕАКТИВЕН 🔴"
        save_db(db)
        await update.message.reply_text(
            f"Статус магазина изменён: {status}",
            reply_markup=ADMIN_MENU,
        )
        return

    if text == "💳 Настройки пополнения":
        settings["topup_active"] = not settings["topup_active"]
        save_db(db)
        status = "активна" if settings["topup_active"] else "неактивна"
        await update.message.reply_text(
            f"Кнопка пополнения теперь {status}.",
            reply_markup=ADMIN_MENU,
        )
        return

    if text == "📊 Статистика":
        users = [k for k in db if not k.startswith("_")]
        numbers = sum(
            1 for k in users if db[k].get("number")
        )
        await update.message.reply_text(
            f"📊 СТАТИСТИКА\n\n"
            f"Пользователей: {len(users)}\n"
            f"Тестовых номеров: {numbers}\n"
            f"Товаров в магазине: {len(products)}",
            reply_markup=ADMIN_MENU,
        )
        return

    action = context.user_data.get("admin_action")

    if action == "add_product":
        product_id = str(max([int(k) for k in products] or [0]) + 1)
        products[product_id] = {
            "name": text[:60],
            "price": 0,
            "active": False,
        }
        context.user_data["admin_action"] = "add_price"
        context.user_data["new_product_id"] = product_id
        save_db(db)
        await update.message.reply_text(
            f"Товар добавлен. Его ID: {product_id}\n"
            "Теперь отправь цену в рублях.",
            reply_markup=ADMIN_MENU,
        )
        return

    if action == "add_price":
        try:
            price = int(text)
            if price < 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Введи целую цену от 0.")
            return

        product_id = context.user_data["new_product_id"]
        products[product_id]["price"] = price
        context.user_data.pop("admin_action", None)
        context.user_data.pop("new_product_id", None)
        save_db(db)
        await update.message.reply_text(
            "Цена сохранена. Товар пока выключен. "
            "Включить его можно через изменение товара.",
            reply_markup=ADMIN_MENU,
        )
        return

    if action == "edit_product":
        if text not in products:
            await update.message.reply_text("Такого ID нет. Посмотри список товаров.")
            return
        context.user_data["edit_product_id"] = text
        context.user_data["admin_action"] = "edit_name"
        await update.message.reply_text("Отправь новое название товара.")
        return

    if action == "edit_name":
        product_id = context.user_data["edit_product_id"]
        products[product_id]["name"] = text[:60]
        context.user_data["admin_action"] = "edit_price"
        await update.message.reply_text("Теперь отправь новую цену в рублях.")
        return

    if action == "edit_price":
        try:
            price = int(text)
            if price < 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Введи целую цену от 0.")
            return

        product_id = context.user_data["edit_product_id"]
        products[product_id]["price"] = price
        context.user_data["admin_action"] = "edit_status"
        await update.message.reply_text(
            "Отправь 1, чтобы включить товар, или 0, чтобы выключить."
        )
        return

    if action == "edit_status":
        if text not in ("0", "1"):
            await update.message.reply_text("Отправь только 1 или 0.")
            return

        product_id = context.user_data["edit_product_id"]
        products[product_id]["active"] = text == "1"
        context.user_data.pop("admin_action", None)
        context.user_data.pop("edit_product_id", None)
        save_db(db)
        await update.message.reply_text("Товар обновлён.", reply_markup=ADMIN_MENU)
        return

    if action == "delete_product":
        if text not in products:
            await update.message.reply_text("Товар с таким ID не найден.")
            return
        del products[text]
        context.user_data.pop("admin_action", None)
        save_db(db)
        await update.message.reply_text("Товар удалён.", reply_markup=ADMIN_MENU)
        return

    await update.message.reply_text(
        "Выбери команду кнопками админ-панели.",
        reply_markup=ADMIN_MENU,
    )


async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    user_id = update.effective_user.id

    db = load_db()
    setup_db(db)
    user = get_user(db, user_id)

    if user_id in ADMIN_IDS and context.user_data.get("admin_mode"):
        await handle_admin(update, context, text, db)
        return

    if text == "📱 Получить номер":
        if user["free_used"]:
            await update.message.reply_text(
                "❌ Бесплатный тестовый номер уже использован.",
                reply_markup=MENU,
            )
        else:
            number = "+999" + str(random.randint(100000000, 999999999))
            code = str(random.randint(100000, 999999))
            user["number"] = number
            user["code"] = code
            user["free_used"] = True
            await update.message.reply_text(
                f"🎁 ТЕСТОВЫЙ НОМЕР\n\n"
                f"📱 {number}\n"
                f"🔐 Тестовый код: {code}\n\n"
                "⚠️ Это демонстрационные данные, "
                "они не работают для настоящих аккаунтов.",
                reply_markup=MENU,
            )

    elif text == "🔐 Получить SMS-код":
        if not user["code"]:
            await update.message.reply_text(
                "Сначала получи тестовый номер.",
                reply_markup=MENU,
            )
        else:
            await update.message.reply_text(
                f"🔐 Тестовый код: {user['code']}\n"
                "Это не настоящее SMS.",
                reply_markup=MENU,
            )

    elif text == "📋 Мои номера":
        await update.message.reply_text(
            f"📋 Твой номер: {user['number'] or 'Пока нет'}",
            reply_markup=MENU,
        )

    elif text == "🛒 Магазин":
        if not db["_settings"]["shop_active"]:
            await update.message.reply_text(
                "🔴 Магазин StroGram временно неактивен.",
                reply_markup=MENU,
            )
        else:
            lines = ["🛒 МАГАЗИН StroGram\n"]
            for product_id, product in db["_settings"]["products"].items():
                if product["active"]:
                    lines.append(
                        f"{product['name']}\n"
                        f"Цена: {product['price']} ₽\n"
                        f"ID товара: {product_id}\n"
                    )
            if len(lines) == 1:
                lines.append("Пока нет доступных товаров.")

            shop_keyboard = ReplyKeyboardMarkup(
                [["💳 Пополнить"], ["⬅️ Назад"]],
                resize_keyboard=True,
            )
            await update.message.reply_text(
                "\n".join(lines),
                reply_markup=shop_keyboard,
            )

    elif text == "💳 Пополнить":
        await update.message.reply_text(
            "⏳ Пополнение баланса пока недоступно.",
            reply_markup=MENU,
        )

    elif text == "⬅️ Назад":
        await update.message.reply_text("Главное меню:", reply_markup=MENU)

    elif text == "💰 Мой баланс":
        await update.message.reply_text(
            f"💰 Баланс: {user['balance']} ₽",
            reply_markup=MENU,
        )

    elif text == "👤 Мой профиль":
        await update.message.reply_text(
            f"👤 ПРОФИЛЬ\n\n"
            f"ID: {user_id}\n"
            f"Баланс: {user['balance']} ₽\n"
            f"Номер: {user['number'] or 'Нет'}\n"
            f"Бесплатный номер: "
            f"{'Использован' if user['free_used'] else 'Доступен'}",
            reply_markup=MENU,
        )

    elif text == "🆘 Поддержка":
        await update.message.reply_text(
            "🆘 Поддержка StroGram\n"
            "Обратись к администратору.",
            reply_markup=MENU,
        )

    else:
        await update.message.reply_text(
            "Выбери действие кнопками меню.",
            reply_markup=MENU,
        )

    save_db(db)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "/start — главное меню\n"
        "/admin — админ-панель (только администратор)\n"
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
