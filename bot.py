import os
import json
import random
from datetime import datetime, timezone

from telegram import (
    Update,
    ReplyKeyboardMarkup,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

# =============== НАСТРОЙКИ ===============

BOT_TOKEN = os.getenv("BOT_TOKEN")
OWNER_ID = 8755199628
PAYMENT_USERNAME = "@Tyrbo_officiall"
DB_FILE = "strogram_db.json"

PERMISSIONS = {
    "products": "Товары",
    "balance": "Баланс",
    "shop": "Магазин",
    "admins": "Администраторы",
    "warnings": "Предупреждения",
    "stats": "Статистика",
    "requests": "Запросы покупок",
}

DEFAULT_PRODUCTS = {
    "1": {"name": "Дополнительный номер", "price": 100, "active": False},
    "2": {"name": "Значок Hold", "price": 50, "active": False},
    "3": {"name": "Значок Major", "price": 75, "active": False},
    "4": {"name": "Номер +888", "price": 200, "active": False},
}


# =============== БАЗА ДАННЫХ ===============

def load_db():
    if not os.path.exists(DB_FILE):
        return {}

    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_db(db):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=4)


def setup_db(db):
    db.setdefault("_settings", {})
    s = db["_settings"]

    s.setdefault("shop_active", True)
    s.setdefault("products", {})
    s.setdefault("admins", {})
    s.setdefault("requests", {})
    s.setdefault("next_request_id", 1)

    # Перенос старого списка администраторов
    if isinstance(s["admins"], list):
        s["admins"] = {
            str(admin_id): []
            for admin_id in s["admins"]
        }

    for pid, product in DEFAULT_PRODUCTS.items():
        s["products"].setdefault(pid, product.copy())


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


# =============== ПРАВА ===============

def is_owner(user_id):
    return int(user_id) == OWNER_ID


def get_permissions(db, user_id):
    setup_db(db)

    if is_owner(user_id):
        return list(PERMISSIONS.keys())

    return db["_settings"]["admins"].get(str(user_id), [])


def is_admin(db, user_id):
    return is_owner(user_id) or str(user_id) in db["_settings"]["admins"]


def has_permission(db, user_id, permission):
    return permission in get_permissions(db, user_id)


# =============== МЕНЮ ===============

def user_menu(db, user_id):
    rows = [
        ["📱 Получить номер", "📋 Мои номера"],
        ["🛒 Магазин", "💰 Мой баланс"],
        ["➕ Пополнить", "👤 Мой профиль"],
        ["🆘 Поддержка"],
    ]

    if is_admin(db, user_id):
        rows.append(["👑 Админ-панель"])

    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def admin_menu(db, user_id):
    rows = []

    if has_permission(db, user_id, "products"):
        rows += [
            ["📦 Товары", "➕ Создать товар"],
            ["✏️ Изменить товар", "🔄 Активность товара"],
            ["🗑 Удалить товар"],
        ]

    if has_permission(db, user_id, "balance"):
        rows.append(["💰 Начислить баланс"])

    if has_permission(db, user_id, "warnings"):
        rows.append(["⚠️ Выдать предупреждение"])

    if has_permission(db, user_id, "shop"):
        rows.append(["🏪 Статус магазина"])

    if has_permission(db, user_id, "requests"):
        rows.append(["📥 Запросы покупок"])

    if has_permission(db, user_id, "stats"):
        rows.append(["📊 Статистика"])

    if is_owner(user_id):
        rows += [
            ["👥 Выдать админку", "🚫 Снять админку"],
            ["🔐 Управление правами", "📋 Список админов"],
        ]

    rows.append(["⬅️ Выйти из админки"])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


# =============== СТАРТ ===============

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    db = load_db()
    setup_db(db)
    get_user(db, user_id)
    save_db(db)

    context.user_data.clear()

    await update.message.reply_text(
        "👋 Добро пожаловать в StroGram!\n\n"
        "🎁 Один бесплатный тестовый номер доступен каждому.\n"
        "🛒 В магазине можно посмотреть доступные товары.",
        reply_markup=user_menu(db, user_id),
    )


async def open_admin(update, context):
    user_id = update.effective_user.id
    db = load_db()
    setup_db(db)

    if not is_admin(db, user_id):
        await update.effective_message.reply_text("⛔ Доступ запрещён.")
        return

    context.user_data["admin_mode"] = True
    context.user_data.pop("admin_action", None)

    await update.effective_message.reply_text(
        "👑 StroGram — АДМИН-ПАНЕЛЬ",
        reply_markup=admin_menu(db, user_id),
    )


# =============== МАГАЗИН ===============

async def show_shop(update, db):
    settings = db["_settings"]

    if not settings["shop_active"]:
        await update.message.reply_text("🏪 Магазин временно закрыт.")
        return

    buttons = []

    for pid, product in settings["products"].items():
        if product["active"]:
            buttons.append([
                InlineKeyboardButton(
                    f"{product['name']} — {product['price']} ⭐",
                    callback_data=f"buy:{pid}",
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

    if not db["_settings"]["shop_active"]:
        await query.message.reply_text("Магазин временно закрыт.")
        return

    pid = query.data.split(":", 1)[1]
    product = db["_settings"]["products"].get(pid)

    if not product or not product["active"]:
        await query.message.reply_text("Этот товар больше недоступен.")
        return

    context.user_data["awaiting_proof"] = pid

    await query.message.reply_text(
        f"🛒 Покупка: {product['name']}\n\n"
        f"💫 Цена: {product['price']} ⭐\n\n"
        f"👤 Получатель оплаты: {PAYMENT_USERNAME}\n\n"
        f"Переведи {product['price']} Stars получателю "
        f"{PAYMENT_USERNAME} доступным способом.\n\n"
        "После оплаты отправь сюда фотографию подтверждения.\n\n"
        "⚠️ Скриншот проверяется владельцем вручную. "
        "Не отправляй пароли, коды входа или личные данные."
    )


# =============== ПРИЁМ ФОТО ОПЛАТЫ ===============

async def receive_photo(update, context):
    user_id = update.effective_user.id
    pid = context.user_data.get("awaiting_proof")

    if not pid:
        await update.message.reply_text(
            "Сначала выбери товар в магазине."
        )
        return

    db = load_db()
    setup_db(db)

    product = db["_settings"]["products"].get(pid)

    if not product or not product["active"]:
        context.user_data.pop("awaiting_proof", None)
        await update.message.reply_text("Этот товар больше недоступен.")
        return

    photo_id = update.message.photo[-1].file_id
    settings = db["_settings"]

    request_id = str(settings["next_request_id"])
    settings["next_request_id"] += 1

    settings["requests"][request_id] = {
        "user_id": user_id,
        "product_id": pid,
        "product_name": product["name"],
        "price": product["price"],
        "photo_id": photo_id,
        "status": "pending",
        "created": datetime.now(timezone.utc).isoformat(),
        "message": None,
    }

    save_db(db)
    context.user_data.pop("awaiting_proof", None)

    await update.message.reply_text(
        f"✅ Фото получено!\n\n"
        f"Твой запрос №{request_id} отправлен владельцу StroGram.\n"
        "Ожидай проверки."
    )

    # Уведомляем всех администраторов с правом обработки запросов
    admin_ids = [str(OWNER_ID)]

    for aid, rights in settings["admins"].items():
        if "requests" in rights:
            admin_ids.append(aid)

    for aid in set(admin_ids):
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "✅ Подтвердить",
                    callback_data=f"req:approve:{request_id}",
                ),
                InlineKeyboardButton(
                    "❌ Отказать",
                    callback_data=f"req:reject:{request_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    "✍️ Написать ответ",
                    callback_data=f"req:custom:{request_id}",
                )
            ],
        ])

        try:
            await context.bot.send_photo(
                chat_id=int(aid),
                photo=photo_id,
                caption=(
                    f"📥 НОВЫЙ ЗАПРОС №{request_id}\n\n"
                    f"👤 Покупатель: {user_id}\n"
                    f"📦 Товар: {product['name']}\n"
                    f"💫 Цена: {product['price']} ⭐\n"
                    f"👤 Получатель: {PAYMENT_USERNAME}\n"
                    f"🕒 Дата: {settings['requests'][request_id]['created']}"
                ),
                reply_markup=keyboard,
            )
        except Exception:
            pass


# =============== ОБРАБОТКА ЗАПРОСОВ ===============

async def request_action(update, context):
    query = update.callback_query
    await query.answer()

    admin_id = query.from_user.id
    db = load_db()
    setup_db(db)

    if not has_permission(db, admin_id, "requests"):
        await query.message.reply_text("⛔ У тебя нет права обрабатывать запросы.")
        return

    _, action, request_id = query.data.split(":", 2)
    request = db["_settings"]["requests"].get(request_id)

    if not request:
        await query.message.reply_text("Запрос не найден.")
        return

    if request["status"] != "pending":
        await query.message.reply_text("Этот запрос уже обработан.")
        return

    if action == "custom":
        context.user_data["admin_action"] = "request_custom"
        context.user_data["custom_request_id"] = request_id

        await query.message.reply_text(
            f"✍️ Напиши сообщение для покупателя по запросу №{request_id}."
        )
        return

    buyer_id = request["user_id"]

    if action == "approve":
        request["status"] = "approved"
        request["handled_by"] = admin_id
        save_db(db)

        await context.bot.send_message(
            chat_id=buyer_id,
            text=(
                "✅ Ваш товар одобрен!\n"
                "Ожидайте выдачи."
            ),
        )

        await query.message.reply_text(
            f"✅ Запрос №{request_id} подтверждён."
        )

    elif action == "reject":
        request["status"] = "rejected"
        request["handled_by"] = admin_id
        save_db(db)

        await context.bot.send_message(
            chat_id=buyer_id,
            text=(
                "❌ Ваша покупка отклонена.\n\n"
                "Если оплата была отправлена напрямую получателю, "
                "возврат необходимо согласовать с владельцем StroGram."
            ),
        )

        await query.message.reply_text(
            f"❌ Запрос №{request_id} отклонён. "
            "Проверь возврат оплаты отдельно."
        )


# =============== ЗАПРОСЫ ПОКУПОК ===============

async def show_requests(update, db):
    requests = db["_settings"]["requests"]

    pending = [
        (rid, req)
        for rid, req in requests.items()
        if req["status"] == "pending"
    ]

    if not pending:
        await update.message.reply_text("📥 Новых запросов пока нет.")
        return

    await update.message.reply_text(
        f"📥 Ожидают проверки: {len(pending)}"
    )

    for rid, req in pending:
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "Открыть запрос",
                    callback_data=f"req:open:{rid}",
                )
            ]
        ])

        await update.message.reply_text(
            f"Запрос №{rid}\n"
            f"Покупатель: {req['user_id']}\n"
            f"Товар: {req['product_name']}\n"
            f"Цена: {req['price']} ⭐",
            reply_markup=keyboard,
        )


async def open_request(update, context):
    query = update.callback_query
    await query.answer()

    admin_id = query.from_user.id
    db = load_db()
    setup_db(db)

    if not has_permission(db, admin_id, "requests"):
        await query.message.reply_text("⛔ Доступ запрещён.")
        return

    request_id = query.data.split(":")[2]
    req = db["_settings"]["requests"].get(request_id)

    if not req:
        await query.message.reply_text("Запрос не найден.")
        return

    if req["status"] != "pending":
        await query.message.reply_text("Запрос уже обработан.")
        return

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ Подтвердить",
                callback_data=f"req:approve:{request_id}",
            ),
            InlineKeyboardButton(
                "❌ Отказать",
                callback_data=f"req:reject:{request_id}",
            ),
        ],
        [
            InlineKeyboardButton(
                "✍️ Написать ответ",
                callback_data=f"req:custom:{request_id}",
            )
        ],
    ])

    await context.bot.send_photo(
        chat_id=admin_id,
        photo=req["photo_id"],
        caption=(
            f"📥 ЗАПРОС №{request_id}\n\n"
            f"Покупатель: {req['user_id']}\n"
            f"Товар: {req['product_name']}\n"
            f"Цена: {req['price']} ⭐\n"
            f"Статус: ожидает проверки"
        ),
        reply_markup=keyboard,
    )


# =============== АДМИНКА ===============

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
            reply_markup=user_menu(db, user_id),
        )
        return

    # Показать товары
    if text == "📦 Товары":
        if not has_permission(db, user_id, "products"):
            await update.message.reply_text("⛔ Нет права.")
            return

        lines = ["📦 ТОВАРЫ\n"]
        for pid, p in products.items():
            status = "🟢 Активен" if p["active"] else "🔴 Выключен"
            lines.append(
                f"ID: {pid}\n{p['name']}\nЦена: {p['price']} ⭐\n{status}\n"
            )

        await update.message.reply_text("\n".join(lines))
        return

    # Создать товар
    if text == "➕ Создать товар":
        if not has_permission(db, user_id, "products"):
            await update.message.reply_text("⛔ Нет права.")
            return
        context.user_data["admin_action"] = "new_name"
        await update.message.reply_text("Отправь название товара.")
        return

    # Изменить товар
    if text == "✏️ Изменить товар":
        if not has_permission(db, user_id, "products"):
            await update.message.reply_text("⛔ Нет права.")
            return
        context.user_data["admin_action"] = "edit_id"
        await update.message.reply_text("Отправь ID товара.")
        return

    # Переключить товар
    if text == "🔄 Активность товара":
        if not has_permission(db, user_id, "products"):
            await update.message.reply_text("⛔ Нет права.")
            return
        context.user_data["admin_action"] = "toggle_id"
        await update.message.reply_text("Отправь ID товара.")
        return

    # Удалить товар
    if text == "🗑 Удалить товар":
        if not has_permission(db, user_id, "products"):
            await update.message.reply_text("⛔ Нет права.")
            return
        context.user_data["admin_action"] = "delete_id"
        await update.message.reply_text("Отправь ID товара.")
        return

    # Запросы
    if text == "📥 Запросы покупок":
        if not has_permission(db, user_id, "requests"):
            await update.message.reply_text("⛔ Нет права.")
            return
        await show_requests(update, db)
        return

    # Баланс
    if text == "💰 Начислить баланс":
        if not has_permission(db, user_id, "balance"):
            await update.message.reply_text("⛔ Нет права.")
            return
        context.user_data["admin_action"] = "credit_id"
        await update.message.reply_text("Отправь Telegram ID пользователя.")
        return

    # Предупреждение
    if text == "⚠️ Выдать предупреждение":
        if not has_permission(db, user_id, "warnings"):
            await update.message.reply_text("⛔ Нет права.")
            return
        context.user_data["admin_action"] = "warn_id"
        await update.message.reply_text("Отправь Telegram ID пользователя.")
        return

    # Магазин
    if text == "🏪 Статус магазина":
        if not has_permission(db, user_id, "shop"):
            await update.message.reply_text("⛔ Нет права.")
            return

        settings["shop_active"] = not settings["shop_active"]
        save_db(db)

        status = "🟢 Активен" if settings["shop_active"] else "🔴 Выключен"
        await update.message.reply_text(f"Магазин: {status}")
        return

    # Статистика
    if text == "📊 Статистика":
        if not has_permission(db, user_id, "stats"):
            await update.message.reply_text("⛔ Нет права.")
            return

        users = [k for k in db if k != "_settings" and k.isdigit()]
        requests = settings["requests"]
        pending = sum(1 for r in requests.values() if r["status"] == "pending")

        await update.message.reply_text(
            f"📊 СТАТИСТИКА StroGram\n\n"
            f"Пользователей: {len(users)}\n"
            f"Товаров: {len(products)}\n"
            f"Администраторов: {len(settings['admins'])}\n"
            f"Всего запросов: {len(requests)}\n"
            f"Ожидают проверки: {pending}"
        )
        return

    # Выдать админку
    if text == "👥 Выдать админку":
        if not is_owner(user_id):
            await update.message.reply_text("⛔ Только владелец.")
            return
        context.user_data["admin_action"] = "grant_admin"
        await update.message.reply_text("Отправь Telegram ID.")
        return

    # Снять админку
    if text == "🚫 Снять админку":
        if not is_owner(user_id):
            await update.message.reply_text("⛔ Только владелец.")
            return
        context.user_data["admin_action"] = "revoke_admin"
        await update.message.reply_text("Отправь Telegram ID.")
        return

    # Изменить права
    if text == "🔐 Управление правами":
        if not is_owner(user_id):
            await update.message.reply_text("⛔ Только владелец.")
            return
        context.user_data["admin_action"] = "permission_id"
        await update.message.reply_text("Отправь Telegram ID администратора.")
        return

    # Список администраторов
    if text == "📋 Список админов":
        if not is_owner(user_id):
            await update.message.reply_text("⛔ Только владелец.")
            return

        if not settings["admins"]:
            await update.message.reply_text("Администраторов пока нет.")
            return

        lines = ["👥 АДМИНИСТРАТОРЫ\n"]
        for aid, rights in settings["admins"].items():
            lines.append(f"ID: {aid}")
            lines.append("Права: " + (", ".join(rights) if rights else "нет прав"))
            lines.append("")
        await update.message.reply_text("\n".join(lines))
        return

    # Ввод ID для админки
    if action in ("grant_admin", "revoke_admin", "permission_id"):
        if not is_owner(user_id):
            context.user_data.pop("admin_action", None)
            await update.message.reply_text("⛔ Доступ запрещён.")
            return

        try:
            target = str(int(text.strip()))
            if int(target) <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Введи корректный Telegram ID.")
            return

        if int(target) == OWNER_ID:
            await update.message.reply_text("Нельзя менять права владельца.")
            context.user_data.pop("admin_action", None)
            return

        if action == "grant_admin":
            settings["admins"].setdefault(target, [])
            save_db(db)
            context.user_data.pop("admin_action", None)
            await update.message.reply_text(f"✅ Админка выдана пользователю {target}.")
            return

        if action == "revoke_admin":
            settings["admins"].pop(target, None)
            save_db(db)
            context.user_data.pop("admin_action", None)
            await update.message.reply_text(f"🚫 Админка пользователя {target} снята.")
            return

        if action == "permission_id":
            if target not in settings["admins"]:
                await update.message.reply_text("Сначала выдай этому человеку админку.")
                context.user_data.pop("admin_action", None)
                return

            context.user_data["permission_target"] = target
            context.user_data["admin_action"] = "permission_value"

            lines = ["🔐 ПРАВА\n"]
            for key, name in PERMISSIONS.items():
                lines.append(f"{key} — {name}")
            lines += [
                "",
                "Отправь нужные права через запятую.",
                "Например: products,requests,warnings",
                "all — все права",
                "none — забрать все права",
            ]
            await update.message.reply_text("\n".join(lines))
            return

    # Сохранить права
    if action == "permission_value":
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
            rights = [x.strip() for x in value.split(",") if x.strip()]
            invalid = [x for x in rights if x not in PERMISSIONS]
            if invalid:
                await update.message.reply_text(
                    "Неизвестные права: " + ", ".join(invalid)
                )
                return

        settings["admins"][target] = list(dict.fromkeys(rights))
        save_db(db)
        context.user_data.pop("admin_action", None)
        context.user_data.pop("permission_target", None)

        await update.message.reply_text(
            f"✅ Права пользователя {target} обновлены."
        )
        return

    # Создание товара
    if action == "new_name":
        context.user_data["new_name"] = text.strip()[:60]
        context.user_data["admin_action"] = "new_price"
        await update.message.reply_text("Отправь цену в Stars.")
        return

    if action == "new_price":
        try:
            price = int(text)
            if price < 1:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Цена должна быть числом больше нуля.")
            return

        context.user_data["new_price"] = price
        context.user_data["admin_action"] = "new_active"
        await update.message.reply_text("Активировать товар? Отправь 1 или 0.")
        return

    if action == "new_active":
        if text not in ("0", "1"):
            await update.message.reply_text("Отправь 1 или 0.")
            return

        ids = [int(x) for x in products if x.isdigit()]
        pid = str(max(ids, default=0) + 1)

        products[pid] = {
            "name": context.user_data.pop("new_name"),
            "price": context.user_data.pop("new_price"),
            "active": text == "1",
        }

        save_db(db)
        context.user_data.pop("admin_action", None)
        await update.message.reply_text(f"✅ Товар создан. ID: {pid}")
        return

    # Изменение товара
    if action == "edit_id":
        if text not in products:
            await update.message.reply_text("Товар не найден.")
            return

        context.user_data["edit_id"] = text
        context.user_data["admin_action"] = "edit_name"
        await update.message.reply_text("Отправь новое название.")
        return

    if action == "edit_name":
        context.user_data["edit_name"] = text.strip()[:60]
        context.user_data["admin_action"] = "edit_price"
        await update.message.reply_text("Отправь новую цену.")
        return

    if action == "edit_price":
        try:
            price = int(text)
            if price < 1:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Цена должна быть числом больше нуля.")
            return

        pid = context.user_data.pop("edit_id")
        products[pid]["name"] = context.user_data.pop("edit_name")
        products[pid]["price"] = price
        save_db(db)

        context.user_data.pop("admin_action", None)
        await update.message.reply_text("✅ Товар изменён.")
        return

    # Активность товара
    if action == "toggle_id":
        if text not in products:
            await update.message.reply_text("Товар не найден.")
            return

        products[text]["active"] = not products[text]["active"]
        save_db(db)
        context.user_data.pop("admin_action", None)
        await update.message.reply_text("✅ Статус товара изменён.")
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

    # Начисление баланса
    if action == "credit_id":
        try:
            target = int(text)
            if target <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Неверный Telegram ID.")
            return

        context.user_data["credit_target"] = target
        context.user_data["admin_action"] = "credit_amount"
        await update.message.reply_text("Отправь сумму начисления.")
        return

    if action == "credit_amount":
        try:
            amount = int(text)
            if amount <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Сумма должна быть больше нуля.")
            return

        target = context.user_data.pop("credit_target")
        get_user(db, target)["balance"] += amount
        save_db(db)
        context.user_data.pop("admin_action", None)
        await update.message.reply_text(f"✅ Начислено пользователю {target}.")
        return

    # Предупреждения
    if action == "warn_id":
        try:
            target = int(text)
            if target <= 0 or target == OWNER_ID:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Неверный ID или запрещённая цель.")
            return

        context.user_data["warn_target"] = target
        context.user_data["admin_action"] = "warn_reason"
        await update.message.reply_text("Напиши причину предупреждения.")
        return

    if action == "warn_reason":
        target = context.user_data.pop("warn_target")
        get_user(db, target)["warnings"].append({
            "reason": text[:300],
            "by": user_id,
        })
        save_db(db)
        context.user_data.pop("admin_action", None)

        await update.message.reply_text("⚠️ Предупреждение добавлено.")

        try:
            await context.bot.send_message(
                chat_id=target,
                text=f"⚠️ Тебе выдано предупреждение.\nПричина: {text[:300]}",
            )
        except Exception:
            pass
        return

    # Ответ покупателю
    if action == "request_custom":
        request_id = context.user_data.pop("custom_request_id", None)
        req = settings["requests"].get(request_id) if request_id else None

        if not req or req["status"] != "pending":
            context.user_data.pop("admin_action", None)
            await update.message.reply_text("Запрос уже обработан или не найден.")
            return

        await context.bot.send_message(
            chat_id=req["user_id"],
            text=text[:3000],
        )

        req["status"] = "answered"
        req["handled_by"] = user_id
        req["message"] = text[:3000]
        save_db(db)

        context.user_data.pop("admin_action", None)
        await update.message.reply_text(
            f"✉️ Ответ отправлен покупателю по запросу №{request_id}."
        )
        return

    await update.message.reply_text(
        "Выбери действие в админ-панели.",
        reply_markup=admin_menu(db, user_id),
    )


# =============== ПОЛЬЗОВАТЕЛЬСКИЕ ФУНКЦИИ ===============

async def handle_user(update, context, text, db):
    user_id = update.effective_user.id
    user = get_user(db, user_id)

    if text == "📱 Получить номер":
        if user["free_used"]:
            await update.message.reply_text(
                "Ты уже использовал бесплатный тестовый номер."
            )
            return

        number = "+999" + "".join(
            str(random.randint(0, 9)) for _ in range(9)
        )

        user["number"] = number
        user["free_used"] = True
        save_db(db)

        await update.message.reply_text(
            f"🎁 Твой тестовый номер: {number}\n\n"
            "Это демонстрационный номер, SMS на него не принимаются."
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
            f"🆘 Поддержка StroGram\nВладелец: {PAYMENT_USERNAME}"
        )

    else:
        await update.message.reply_text(
            "Выбери действие в меню.",
            reply_markup=user_menu(db, user_id),
        )


# =============== ОБЩИЙ ТЕКСТОВЫЙ ОБРАБОТЧИК ===============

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


async def help_command(update, context):
    await update.message.reply_text(
        "/start — главное меню\n"
        "/admin — админ-панель\n"
        "/help — помощь"
    )


# =============== ЗАПУСК ===============

def main():
    if not BOT_TOKEN:
        raise RuntimeError(
            "Не задан BOT_TOKEN в переменных окружения хостинга."
        )

    db = load_db()
    setup_db(db)
    save_db(db)

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", open_admin))
    app.add_handler(CommandHandler("help", help_command))

    app.add_handler(
        CallbackQueryHandler(buy_product, pattern=r"^buy:")
    )
    app.add_handler(
        CallbackQueryHandler(request_action, pattern=r"^req:(approve|reject|custom):")
    )
    app.add_handler(
        CallbackQueryHandler(open_request, pattern=r"^req:open:")
    )

    app.add_handler(
        MessageHandler(filters.PHOTO, receive_photo)
    )
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text)
    )

    print("StroGram запущен.")
    app.run_polling()


if __name__ == "__main__":
    main()
