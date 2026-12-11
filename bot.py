import os
import json
import random

from telegram import (
    Update,
    ReplyKeyboardMarkup,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    LabeledPrice,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    PreCheckoutQueryHandler,
    ContextTypes,
    filters,
)

# ---------------- НАСТРОЙКИ ----------------

BOT_TOKEN = os.getenv("BOT_TOKEN")
OWNER_ID = 8755199628
DB_FILE = "strogram_db.json"

PERMISSIONS = {
    "products": "📦 Управление товарами",
    "balance": "💰 Начисление баланса",
    "shop": "🏪 Управление магазином",
    "admins": "👥 Управление администраторами",
    "warnings": "⚠️ Выдача предупреждений",
    "stats": "📊 Просмотр статистики",
}

DEFAULT_PRODUCTS = {
    "1": {"name": "Дополнительный номер", "price": 100, "active": False},
    "2": {"name": "Значок Hold", "price": 50, "active": False},
    "3": {"name": "Значок Major", "price": 75, "active": False},
    "4": {"name": "Номер +888", "price": 200, "active": False},
}


# ---------------- БАЗА ДАННЫХ ----------------

def load_db():
    if not os.path.exists(DB_FILE):
        return {}

    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def save_db(db):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=4)


def setup_db(db):
    db.setdefault("_settings", {})
    settings = db["_settings"]
    settings.setdefault("shop_active", True)
    settings.setdefault("products", {})
    settings.setdefault("admins", {})

    # Перенос старого списка администраторов в новый формат
    if isinstance(settings["admins"], list):
        settings["admins"] = {
            str(admin_id): list(PERMISSIONS.keys())
            for admin_id in settings["admins"]
        }

    for product_id, product in DEFAULT_PRODUCTS.items():
        settings["products"].setdefault(product_id, product.copy())


def get_user(db, user_id):
    key = str(user_id)

    if key not in db:
        db[key] = {
            "balance": 0,
            "number": None,
            "free_used": False,
            "purchases": [],
            "warnings": [],
        }

    user = db[key]
    user.setdefault("balance", 0)
    user.setdefault("number", None)
    user.setdefault("free_used", False)
    user.setdefault("purchases", [])
    user.setdefault("warnings", [])
    return user


# ---------------- ПРАВА ----------------

def is_owner(user_id):
    return int(user_id) == OWNER_ID


def get_permissions(db, user_id):
    setup_db(db)

    if is_owner(user_id):
        return list(PERMISSIONS.keys())

    admins = db["_settings"]["admins"]
    return admins.get(str(user_id), [])


def is_admin(db, user_id):
    return is_owner(user_id) or str(user_id) in db["_settings"]["admins"]


def has_permission(db, user_id, permission):
    return permission in get_permissions(db, user_id)


# ---------------- МЕНЮ ----------------

def make_menu(db, user_id):
    buttons = [
        ["📱 Получить номер", "📋 Мои номера"],
        ["🛒 Магазин", "💰 Мой баланс"],
        ["➕ Пополнить", "👤 Мой профиль"],
        ["🆘 Поддержка"],
    ]

    if is_admin(db, user_id):
        buttons.append(["👑 Админ-панель"])

    return ReplyKeyboardMarkup(buttons, resize_keyboard=True)


def make_admin_menu(db, user_id):
    buttons = []

    if has_permission(db, user_id, "products"):
        buttons += [
            ["📦 Товары", "➕ Создать товар"],
            ["✏️ Изменить товар", "🔄 Активность товара"],
            ["🗑 Удалить товар"],
        ]

    if has_permission(db, user_id, "balance"):
        buttons.append(["💰 Начислить баланс"])

    if has_permission(db, user_id, "warnings"):
        buttons.append(["⚠️ Выдать предупреждение"])

    if has_permission(db, user_id, "shop"):
        buttons.append(["🏪 Статус магазина"])

    if has_permission(db, user_id, "stats"):
        buttons.append(["📊 Статистика"])

    if is_owner(user_id):
        buttons += [
            ["👥 Выдать админку", "🚫 Снять админку"],
            ["🔐 Выдать или забрать права", "📋 Список админов"],
        ]

    buttons.append(["⬅️ Выйти из админки"])
    return ReplyKeyboardMarkup(buttons, resize_keyboard=True)


# ---------------- ЗАПУСК ----------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    db = load_db()
    setup_db(db)
    get_user(db, user_id)
    save_db(db)

    context.user_data["admin_mode"] = False

    await update.message.reply_text(
        "👋 Добро пожаловать в StroGram!\n\n"
        "🎁 Один бесплатный тестовый номер доступен каждому.\n"
        "⭐ Покупки в магазине оплачиваются Telegram Stars.",
        reply_markup=make_menu(db, user_id),
    )


async def open_admin(update, context):
    user_id = update.effective_user.id
    db = load_db()
    setup_db(db)

    if not is_admin(db, user_id):
        await update.message.reply_text("⛔ Доступ запрещён.")
        return

    context.user_data["admin_mode"] = True
    context.user_data.pop("admin_action", None)

    await update.message.reply_text(
        "👑 StroGram — АДМИН-ПАНЕЛЬ\n\n"
        "Выбери нужное действие.",
        reply_markup=make_admin_menu(db, user_id),
    )


# ---------------- ТОВАРЫ ----------------

async def show_products(update, context, db):
    products = db["_settings"]["products"]
    lines = ["📦 ТОВАРЫ StroGram\n"]

    for product_id, product in products.items():
        status = "🟢 Активен" if product["active"] else "🔴 Выключен"
        lines.append(
            f"ID: {product_id}\n"
            f"Название: {product['name']}\n"
            f"Цена: {product['price']} ⭐\n"
            f"Статус: {status}\n"
        )

    if not products:
        lines.append("Товаров пока нет.")

    await update.message.reply_text("\n".join(lines))


# ---------------- АДМИН-ДЕЙСТВИЯ ----------------

async def handle_admin(update, context, text, db):
    user_id = update.effective_user.id
    settings = db["_settings"]
    products = settings["products"]
    action = context.user_data.get("admin_action")

    if text == "⬅️ Выйти из админки":
        context.user_data["admin_mode"] = False
        context.user_data.pop("admin_action", None)
        await update.message.reply_text(
            "Ты вышел из админ-панели.",
            reply_markup=make_menu(db, user_id),
        )
        return

    # Показать права
    if text == "🔐 Выдать или забрать права":
        if not is_owner(user_id):
            await update.message.reply_text("⛔ Только владелец может менять права.")
            return

        context.user_data["admin_action"] = "permissions_id"
        await update.message.reply_text(
            "Отправь Telegram ID администратора, которому нужно изменить права."
        )
        return

    # Выдать админку
    if text == "👥 Выдать админку":
        if not is_owner(user_id):
            await update.message.reply_text("⛔ Только владелец может выдавать админку.")
            return

        context.user_data["admin_action"] = "grant_admin"
        await update.message.reply_text("Отправь Telegram ID нового администратора.")
        return

    # Снять админку
    if text == "🚫 Снять админку":
        if not is_owner(user_id):
            await update.message.reply_text("⛔ Только владелец может снимать админку.")
            return

        context.user_data["admin_action"] = "revoke_admin"
        await update.message.reply_text("Отправь Telegram ID администратора.")
        return

    # Список администраторов
    if text == "📋 Список админов":
        if not is_owner(user_id):
            await update.message.reply_text("⛔ Только владелец может смотреть этот список.")
            return

        admins = settings["admins"]
        if not admins:
            await update.message.reply_text("Администраторов пока нет.")
            return

        lines = ["👥 АДМИНИСТРАТОРЫ\n"]
        for admin_id, rights in admins.items():
            lines.append(f"ID: {admin_id}")
            lines.append("Права: " + (", ".join(rights) if rights else "нет прав"))
            lines.append("")
        await update.message.reply_text("\n".join(lines))
        return

    # Просмотр товаров
    if text == "📦 Товары":
        if not has_permission(db, user_id, "products"):
            await update.message.reply_text("⛔ Нет права управлять товарами.")
            return
        await show_products(update, context, db)
        return

    # Создание товара
    if text == "➕ Создать товар":
        if not has_permission(db, user_id, "products"):
            await update.message.reply_text("⛔ Нет такого права.")
            return
        context.user_data["admin_action"] = "new_name"
        await update.message.reply_text("Отправь название нового товара.")
        return

    # Изменение товара
    if text == "✏️ Изменить товар":
        if not has_permission(db, user_id, "products"):
            await update.message.reply_text("⛔ Нет такого права.")
            return
        context.user_data["admin_action"] = "edit_id"
        await update.message.reply_text("Отправь ID товара.")
        return

    # Включение / выключение товара
    if text == "🔄 Активность товара":
        if not has_permission(db, user_id, "products"):
            await update.message.reply_text("⛔ Нет такого права.")
            return
        context.user_data["admin_action"] = "toggle_id"
        await update.message.reply_text("Отправь ID товара.")
        return

    # Удаление товара
    if text == "🗑 Удалить товар":
        if not has_permission(db, user_id, "products"):
            await update.message.reply_text("⛔ Нет такого права.")
            return
        context.user_data["admin_action"] = "delete_id"
        await update.message.reply_text("Отправь ID товара.")
        return

    # Начисление баланса
    if text == "💰 Начислить баланс":
        if not has_permission(db, user_id, "balance"):
            await update.message.reply_text("⛔ Нет такого права.")
            return
        context.user_data["admin_action"] = "credit_id"
        await update.message.reply_text("Отправь Telegram ID пользователя.")
        return

    # Предупреждение
    if text == "⚠️ Выдать предупреждение":
        if not has_permission(db, user_id, "warnings"):
            await update.message.reply_text("⛔ Нет такого права.")
            return
        context.user_data["admin_action"] = "warn_id"
        await update.message.reply_text("Отправь Telegram ID пользователя.")
        return

    # Статус магазина
    if text == "🏪 Статус магазина":
        if not has_permission(db, user_id, "shop"):
            await update.message.reply_text("⛔ Нет такого права.")
            return
        settings["shop_active"] = not settings["shop_active"]
        save_db(db)
        status = "🟢 Активен" if settings["shop_active"] else "🔴 Неактивен"
        await update.message.reply_text(f"Статус магазина: {status}")
        return

    # Статистика
    if text == "📊 Статистика":
        if not has_permission(db, user_id, "stats"):
            await update.message.reply_text("⛔ Нет такого права.")
            return
        users = [k for k in db if k != "_settings" and k.isdigit()]
        await update.message.reply_text(
            f"📊 СТАТИСТИКА\n\n"
            f"Пользователей: {len(users)}\n"
            f"Товаров: {len(products)}\n"
            f"Администраторов: {len(settings['admins'])}"
        )
        return

    # Обработка ввода ID для выдачи / снятия админки
    if action in ("grant_admin", "revoke_admin", "permissions_id"):
        if not is_owner(user_id):
            context.user_data.pop("admin_action", None)
            await update.message.reply_text("⛔ Доступ запрещён.")
            return

        try:
            target_id = int(text.strip())
            if target_id <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Нужен корректный числовой Telegram ID.")
            return

        if target_id == OWNER_ID:
            await update.message.reply_text("Владелец уже имеет все права.")
            context.user_data.pop("admin_action", None)
            return

        target = str(target_id)

        if action == "grant_admin":
            settings["admins"].setdefault(target, [])
            save_db(db)
            context.user_data.pop("admin_action", None)
            await update.message.reply_text(
                f"✅ Пользователь {target_id} назначен администратором.\n"
                "Теперь можно выдать ему отдельные права через «Выдать или забрать права»."
            )
            return

        if action == "revoke_admin":
            if target in settings["admins"]:
                del settings["admins"][target]
                save_db(db)
                answer = f"🚫 Админка пользователя {target_id} снята."
            else:
                answer = "Этот пользователь не является администратором."
            context.user_data.pop("admin_action", None)
            await update.message.reply_text(answer)
            return

        if action == "permissions_id":
            if target not in settings["admins"]:
                context.user_data.pop("admin_action", None)
                await update.message.reply_text("Сначала выдай этому человеку админку.")
                return

            context.user_data["permission_target"] = target
            context.user_data["admin_action"] = "permissions_value"

            lines = [
                "🔐 ПРАВА АДМИНИСТРАТОРА",
                "",
                "Отправь номера прав через запятую.",
                "Например: products,warnings",
                "",
                "Доступные права:",
            ]
            for key, name in PERMISSIONS.items():
                lines.append(f"{key} — {name}")

            lines += [
                "",
                "all — выдать все права",
                "none — забрать все права",
            ]
            await update.message.reply_text("\n".join(lines))
            return

    # Сохранение выбранных прав
    if action == "permissions_value":
        if not is_owner(user_id):
            context.user_data.pop("admin_action", None)
            await update.message.reply_text("⛔ Доступ запрещён.")
            return

        target = context.user_data.get("permission_target")
        if not target or target not in settings["admins"]:
            context.user_data.pop("admin_action", None)
            await update.message.reply_text("Администратор не найден.")
            return

        value = text.strip().lower()

        if value == "all":
            rights = list(PERMISSIONS.keys())
        elif value == "none":
            rights = []
        else:
            rights = [item.strip() for item in value.split(",") if item.strip()]
            invalid = [item for item in rights if item not in PERMISSIONS]
            if invalid:
                await update.message.reply_text(
                    "Неизвестное право: " + ", ".join(invalid)
                    + "\nПопробуй ещё раз."
                )
                return

        settings["admins"][target] = list(dict.fromkeys(rights))
        save_db(db)
        context.user_data.pop("admin_action", None)
        context.user_data.pop("permission_target", None)

        await update.message.reply_text(
            f"✅ Права администратора {target} обновлены.\n"
            + ("Выданы: " + ", ".join(rights) if rights else "У него нет активных прав.")
        )
        return

    # Создание товара: название
    if action == "new_name":
        if not text.strip():
            await update.message.reply_text("Название не может быть пустым.")
            return
        context.user_data["new_name"] = text.strip()[:60]
        context.user_data["admin_action"] = "new_price"
        await update.message.reply_text("Отправь цену товара в Telegram Stars.")
        return

    # Создание товара: цена
    if action == "new_price":
        try:
            price = int(text)
            if price < 1:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Введи целое число больше нуля.")
            return

        context.user_data["new_price"] = price
        context.user_data["admin_action"] = "new_active"
        await update.message.reply_text("Активировать товар? Отправь 1 или 0.")
        return

    # Создание товара: активность
    if action == "new_active":
        if text not in ("0", "1"):
            await update.message.reply_text("Отправь 1 или 0.")
            return

        ids = [int(k) for k in products if k.isdigit()]
        product_id = str(max(ids, default=0) + 1)

        products[product_id] = {
            "name": context.user_data.pop("new_name"),
            "price": context.user_data.pop("new_price"),
            "active": text == "1",
        }
        save_db(db)
        context.user_data.pop("admin_action", None)
        await update.message.reply_text(f"✅ Товар создан. ID: {product_id}")
        return

    # Изменение товара: ID
    if action == "edit_id":
        if text not in products:
            await update.message.reply_text("Товар с таким ID не найден.")
            return
        context.user_data["edit_product_id"] = text
        context.user_data["admin_action"] = "edit_name"
        await update.message.reply_text("Отправь новое название товара.")
        return

    if action == "edit_name":
        if not text.strip():
            await update.message.reply_text("Название не может быть пустым.")
            return
        target = context.user_data["edit_product_id"]
        products[target]["name"] = text.strip()[:60]
        context.user_data["admin_action"] = "edit_price"
        await update.message.reply_text("Отправь новую цену в Stars.")
        return

    if action == "edit_price":
        try:
            price = int(text)
            if price < 1:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Введи целое число больше нуля.")
            return

        target = context.user_data.pop("edit_product_id")
        products[target]["price"] = price
        save_db(db)
        context.user_data.pop("admin_action", None)
        await update.message.reply_text("✅ Товар изменён.")
        return

    # Переключение товара
    if action == "toggle_id":
        if text not in products:
            await update.message.reply_text("Товар не найден.")
            return
        products[text]["active"] = not products[text]["active"]
        save_db(db)
        context.user_data.pop("admin_action", None)
        status = "активирован" if products[text]["active"] else "выключен"
        await update.message.reply_text(f"✅ Товар {status}.")
        return

    # Удаление товара
    if action == "delete_id":
        if text not in products:
            await update.message.reply_text("Товар не найден.")
            return
        del products[text]
        save_db(db)
        context.user_data.pop("admin_action", None)
        await update.message.reply_text("🗑 Товар удалён.")
        return

    # Начисление баланса: ID
    if action == "credit_id":
        try:
            target_id = int(text)
            if target_id <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Введи корректный Telegram ID.")
            return

        context.user_data["credit_target"] = target_id
        context.user_data["admin_action"] = "credit_amount"
        await update.message.reply_text("Отправь сумму для начисления.")
        return

    if action == "credit_amount":
        try:
            amount = int(text)
            if amount <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Сумма должна быть положительным числом.")
            return

        target_id = context.user_data.pop("credit_target")
        target_user = get_user(db, target_id)
        target_user["balance"] += amount
        save_db(db)
        context.user_data.pop("admin_action", None)
        await update.message.reply_text(
            f"✅ Пользователю {target_id} начислено {amount}."
        )
        return

    # Предупреждение: ID
    if action == "warn_id":
        try:
            target_id = int(text)
            if target_id <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Введи корректный Telegram ID.")
            return

        if target_id == OWNER_ID:
            await update.message.reply_text("Нельзя выдать предупреждение владельцу.")
            context.user_data.pop("admin_action", None)
            return

        context.user_data["warn_target"] = target_id
        context.user_data["admin_action"] = "warn_reason"
        await update.message.reply_text("Напиши причину предупреждения.")
        return

    if action == "warn_reason":
        target_id = context.user_data.pop("warn_target")
        target_user = get_user(db, target_id)
        target_user["warnings"].append({
            "reason": text[:300],
            "by": user_id,
        })
        save_db(db)
        context.user_data.pop("admin_action", None)
        await update.message.reply_text(
            f"⚠️ Пользователю {target_id} добавлено предупреждение."
        )

        try:
            await context.bot.send_message(
                chat_id=target_id,
                text=f"⚠️ Тебе выдано предупреждение.\nПричина: {text[:300]}",
            )
        except Exception:
            pass
        return

    await update.message.reply_text(
        "Выбери действие кнопкой ниже.",
        reply_markup=make_admin_menu(db, user_id),
    )


# ---------------- МАГАЗИН И ПОКУПКИ ----------------

async def show_shop(update, db):
    settings = db["_settings"]

    if not settings["shop_active"]:
        await update.message.reply_text("🏪 Магазин временно закрыт.")
        return

    products = settings["products"]
    buttons = []

    for product_id, product in products.items():
        if product["active"]:
            buttons.append([
                InlineKeyboardButton(
                    f"{product['name']} — {product['price']} ⭐",
                    callback_data=f"buy:{product_id}",
                )
            ])

    if not buttons:
        await update.message.reply_text("Сейчас нет доступных товаров.")
        return

    await update.message.reply_text(
        "🛒 Магазин StroGram\n\nВыбери товар:",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def buy_product(update, context):
    query = update.callback_query
    await query.answer()

    db = load_db()
    setup_db(db)
    settings = db["_settings"]

    if not settings["shop_active"]:
        await query.message.reply_text("Магазин закрыт.")
        return

    product_id = query.data.split(":", 1)[1]
    product = settings["products"].get(product_id)

    if not product or not product["active"]:
        await query.message.reply_text("Этот товар больше недоступен.")
        return

    user_id = query.from_user.id

    await context.bot.send_invoice(
        chat_id=query.message.chat_id,
        title=product["name"][:32],
        description=f"Покупка товара StroGram: {product['name']}"[:255],
        payload=f"strogram:{product_id}:{user_id}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(product["name"][:32], product["price"])],
    )


async def precheckout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.pre_checkout_query

    try:
        parts = query.invoice_payload.split(":")
        if len(parts) != 3 or parts[0] != "strogram":
            raise ValueError

        product_id = parts[1]
        buyer_id = int(parts[2])

        db = load_db()
        setup_db(db)
        product = db["_settings"]["products"].get(product_id)

        valid = (
            buyer_id == query.from_user.id
            and db["_settings"]["shop_active"]
            and product is not None
            and product["active"]
            and query.currency == "XTR"
            and query.total_amount == product["price"]
        )

        if not valid:
            raise ValueError

        await query.answer(ok=True)

    except (ValueError, TypeError):
        await query.answer(
            ok=False,
            error_message="Не удалось проверить покупку. Попробуй позже.",
        )


async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    payment = update.message.successful_payment
    user_id = update.effective_user.id

    db = load_db()
    setup_db(db)
    user = get_user(db, user_id)

    user["purchases"].append({
        "currency": payment.currency,
        "amount": payment.total_amount,
        "payload": payment.invoice_payload,
    })
    save_db(db)

    await update.message.reply_text(
        "✅ Оплата получена!\n\n"
        "Покупка записана в историю StroGram.\n"
        "Выдачу самого товара нужно подключить отдельно.",
        reply_markup=make_menu(db, user_id),
    )


# ---------------- ПОЛЬЗОВАТЕЛЬСКИЕ КОМАНДЫ ----------------

async def handle_user(update, context, text, db):
    user_id = update.effective_user.id
    user = get_user(db, user_id)

    if text == "📱 Получить номер":
        if user["free_used"]:
            await update.message.reply_text(
                "Ты уже использовал бесплатный тестовый номер."
            )
            return

        # Это демонстрационный номер, не настоящий номер для SMS.
        number = "+999" + "".join(
            str(random.randint(0, 9)) for _ in range(9)
        )
        user["number"] = number
        user["free_used"] = True
        save_db(db)

        await update.message.reply_text(
            f"🎁 Твой бесплатный тестовый номер:\n{number}\n\n"
            "Это демонстрационный номер. SMS на него не принимаются."
        )

    elif text == "📋 Мои номера":
        if user["number"]:
            await update.message.reply_text(
                f"📱 Твой тестовый номер: {user['number']}"
            )
        else:
            await update.message.reply_text("У тебя пока нет номеров.")

    elif text == "🛒 Магазин":
        await show_shop(update, db)

    elif text == "💰 Мой баланс":
        await update.message.reply_text(
            f"💰 Твой внутренний баланс: {user['balance']}"
        )

    elif text == "➕ Пополнить":
        await update.message.reply_text(
            "Пополнение внутреннего баланса пока недоступно."
        )

    elif text == "👤 Мой профиль":
        await update.message.reply_text(
            f"👤 Профиль StroGram\n\n"
            f"ID: {user_id}\n"
            f"Баланс: {user['balance']}\n"
            f"Предупреждений: {len(user['warnings'])}\n"
            f"Покупок: {len(user['purchases'])}"
        )

    elif text == "🆘 Поддержка":
        await update.message.reply_text(
            "🆘 По вопросам работы StroGram обратись к владельцу бота."
        )

    else:
        await update.message.reply_text(
            "Выбери действие в меню.",
            reply_markup=make_menu(db, user_id),
        )


# ---------------- ОБРАБОТЧИКИ ----------------

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return

    user_id = update.effective_user.id
    text = update.message.text or ""

    db = load_db()
    setup_db(db)
    get_user(db, user_id)

    if text == "👑 Админ-панель":
        if not is_admin(db, user_id):
            await update.message.reply_text("⛔ Доступ запрещён.")
            return
        await open_admin(update, context)
        return

    if context.user_data.get("admin_mode"):
        if not is_admin(db, user_id):
            context.user_data["admin_mode"] = False
            await update.message.reply_text("⛔ Доступ запрещён.")
            return

        await handle_admin(update, context, text, db)
        return

    if text.startswith("/"):
        return

    await handle_user(update, context, text, db)
    save_db(db)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "/start — главное меню\n"
        "/admin — админ-панель (только администраторы)\n"
        "/help — помощь"
    )


# ---------------- ЗАПУСК БОТА ----------------

def main():
    if not BOT_TOKEN:
        raise RuntimeError(
            "Не задан BOT_TOKEN. Добавь токен в переменные окружения хостинга."
        )

    db = load_db()
    setup_db(db)
    save_db(db)

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", open_admin))
    app.add_handler(CommandHandler("help", help_command))

    app.add_handler(PreCheckoutQueryHandler(precheckout))
    app.add_handler(
        MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment)
    )
    app.add_handler(CallbackQueryHandler(buy_product, pattern=r"^buy:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    print("StroGram запущен.")
    app.run_polling()


if __name__ == "__main__":
    main()
