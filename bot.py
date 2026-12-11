import os
import json
import re
import logging
import asyncio
from datetime import datetime
from pathlib import Path

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters,
)

# ================= НАСТРОЙКИ =================

BOT_TOKEN = os.getenv("BOT_TOKEN")
OWNER_ID = 8755199628
PAYMENT_USERNAME = "@Tyrbo_officiall"
STARS_RATE = 1
DB_FILE = Path("strogram_db.json")

PERMISSIONS = {
    "products", "balance", "shop", "admins",
    "warnings", "stats", "requests"
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)
log = logging.getLogger("StroGram")
ORDER_LOCK = asyncio.Lock()

# ================= ТЕКСТ НИЖНЕЙ АДМИН-ПАНЕЛИ =================

ADMIN_BUTTONS = {
    "warning": "⚠️ Выдать предупреждение",
    "shop": "🏪 Статус магазина",
    "requests": "📥 Запросы покупок",
    "stats": "📊 Статистика",
    "grant": "👑 Выдать админку",
    "revoke": "🚫 Снять админку",
    "rights": "🔐 Управление правами",
    "admins": "👥 Список админов",
    "exit": "⬅️ Выйти из админки",
    "products": "📦 Товары",
    "add_product": "➕ Создать товар",
    "edit_product": "✏️ Изменить товар",
    "toggle_product": "🔄 Активность товара",
    "delete_product": "🗑 Удалить товар",
    "credit": "💰 Начислить баланс",
}

def admin_reply_keyboard(uid):
    rows = []
    if can(uid, "warnings"):
        rows.append([KeyboardButton(ADMIN_BUTTONS["warning"])])
    if can(uid, "shop"):
        rows.append([KeyboardButton(ADMIN_BUTTONS["shop"])])
    if can(uid, "requests"):
        rows.append([KeyboardButton(ADMIN_BUTTONS["requests"])])
    if can(uid, "stats"):
        rows.append([KeyboardButton(ADMIN_BUTTONS["stats"])])
    if is_owner(uid):
        rows.extend([
            [KeyboardButton(ADMIN_BUTTONS["grant"]), KeyboardButton(ADMIN_BUTTONS["revoke"])],
            [KeyboardButton(ADMIN_BUTTONS["rights"]), KeyboardButton(ADMIN_BUTTONS["admins"])],
        ])
    if can(uid, "products"):
        rows.extend([
            [KeyboardButton(ADMIN_BUTTONS["products"])],
            [KeyboardButton(ADMIN_BUTTONS["add_product"]), KeyboardButton(ADMIN_BUTTONS["edit_product"])],
            [KeyboardButton(ADMIN_BUTTONS["toggle_product"]), KeyboardButton(ADMIN_BUTTONS["delete_product"])],
        ])
    if can(uid, "balance"):
        rows.append([KeyboardButton(ADMIN_BUTTONS["credit"])])
    rows.append([KeyboardButton(ADMIN_BUTTONS["exit"])])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


USER_BUTTONS = {
    "free": "🎁 Бесплатный тестовый номер",
    "shop": "🛒 Магазин",
    "stars": "⭐ Купить звёзды",
    "balance": "💰 Мой баланс",
    "profile": "👤 Профиль",
    "support": "📞 Поддержка",
    "admin": "👑 Админ-панель",
}

def user_reply_keyboard(uid):
    rows = [
        [KeyboardButton(USER_BUTTONS["free"])],
        [KeyboardButton(USER_BUTTONS["shop"]), KeyboardButton(USER_BUTTONS["stars"])],
        [KeyboardButton(USER_BUTTONS["balance"]), KeyboardButton(USER_BUTTONS["profile"])],
        [KeyboardButton(USER_BUTTONS["support"])],
    ]
    if is_admin(uid):
        rows.append([KeyboardButton(USER_BUTTONS["admin"])])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)

# ================= БАЗА =================

def load_db():
    if DB_FILE.exists():
        try:
            data = json.loads(DB_FILE.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except Exception:
            log.exception("Не удалось прочитать базу данных")
            data = {}
    else:
        data = {}

    defaults = {
        "users": {},
        "admins": {},
        "products": {
            "1": {"name": "Дополнительный номер", "price": 100, "active": True},
            "2": {"name": "Значок Hold", "price": 50, "active": True},
            "3": {"name": "Значок Major", "price": 75, "active": True},
            "4": {"name": "Номер +888", "price": 200, "active": False},
        },
        "requests": {},
        "star_requests": {},
        "shop_active": True,
        "next_request_id": 1,
        "next_star_request_id": 1,
    }
    for key, value in defaults.items():
        data.setdefault(key, value)
    for key in ("users", "admins", "products", "requests", "star_requests"):
        if not isinstance(data.get(key), dict):
            data[key] = {}
    return data

db = load_db()

def save_db():
    temp = DB_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(DB_FILE)

def get_user(uid):
    key = str(uid)
    db["users"].setdefault(key, {
        "balance": 0, "stars": 0, "free_number_used": False, "warnings": []
    })
    user = db["users"][key]
    user.setdefault("balance", 0)
    user.setdefault("stars", 0)
    user.setdefault("free_number_used", False)
    user.setdefault("warnings", [])
    return user

# ================= ДОСТУП =================

def is_owner(uid):
    return int(uid) == OWNER_ID

def is_admin(uid):
    return is_owner(uid) or str(uid) in db["admins"]

def can(uid, permission):
    if is_owner(uid):
        return True
    admin = db["admins"].get(str(uid), {})
    return permission in admin.get("permissions", [])

def admins_for(permission):
    result = [OWNER_ID]
    for uid, info in db["admins"].items():
        if permission in info.get("permissions", []):
            result.append(int(uid))
    return list(set(result))

# ================= КЛАВИАТУРЫ =================

def main_keyboard(uid):
    rows = [
        [InlineKeyboardButton("🎁 Бесплатный тестовый номер", callback_data="free")],
        [InlineKeyboardButton("🛒 Магазин", callback_data="shop")],
        [InlineKeyboardButton("⭐ Купить звёзды", callback_data="stars_buy")],
        [InlineKeyboardButton("💰 Мой баланс", callback_data="balance")],
        [InlineKeyboardButton("👤 Профиль", callback_data="profile")],
        [InlineKeyboardButton("📞 Поддержка", url="https://t.me/Tyrbo_officiall")],
    ]
    if is_admin(uid):
        rows.append([InlineKeyboardButton("👑 Админ-панель", callback_data="admin")])
    return InlineKeyboardMarkup(rows)

def back_menu():
    return InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Главное меню", callback_data="home")]])

def admin_inline_keyboard(uid):
    rows = [
        [InlineKeyboardButton("🛒 Покупки товаров", callback_data="admin_product_orders")],
        [InlineKeyboardButton("⭐ Покупки звёзд", callback_data="admin_star_orders")],
    ]
    if can(uid, "products"):
        rows.append([InlineKeyboardButton("📦 Управление товарами", callback_data="manage_products")])
    if can(uid, "balance"):
        rows.append([InlineKeyboardButton("💰 Начислить баланс", callback_data="credit")])
    if can(uid, "warnings"):
        rows.append([InlineKeyboardButton("⚠️ Выдать предупреждение", callback_data="warning")])
    if can(uid, "shop"):
        rows.append([InlineKeyboardButton("🏪 Переключить магазин", callback_data="toggle_shop")])
    if can(uid, "stats"):
        rows.append([InlineKeyboardButton("📊 Статистика", callback_data="stats")])
    if is_owner(uid):
        rows.append([InlineKeyboardButton("👥 Администраторы и права", callback_data="admins_help")])
    rows.append([InlineKeyboardButton("⬅️ Главное меню", callback_data="home")])
    return InlineKeyboardMarkup(rows)

# ================= СТАРТ И КОМАНДЫ =================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    get_user(uid)
    save_db()

    # Нижняя админ-панель сразу появляется владельцу и администраторам.
    if is_admin(uid):
        await update.message.reply_text(
            "👋 Добро пожаловать в StroGram!\\n"
            "Нижняя клавиатура — админ-панель.",
            reply_markup=admin_reply_keyboard(uid)
        )
    else:
        await update.message.reply_text(
            "👋 Добро пожаловать в StroGram!\\nВыбери раздел:"
        )

    await update.message.reply_text(
        "Главное меню:",
        reply_markup=main_keyboard(uid)
    )

async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_admin(uid):
        await update.message.reply_text("⛔ Доступ запрещён.")
        return
    await update.message.reply_text(
        "👑 Админ-панель StroGram. Используй кнопки снизу:",
        reply_markup=admin_reply_keyboard(uid)
    )
    await update.message.reply_text("Дополнительные разделы:", reply_markup=admin_inline_keyboard(uid))

async def grantadmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("⛔ Только владелец может выдавать админку.")
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /grantadmin TELEGRAM_ID")
        return
    uid = context.args[0]
    if int(uid) == OWNER_ID:
        await update.message.reply_text("Это ID владельца.")
        return
    db["admins"][uid] = {"permissions": ["requests"]}
    save_db()
    await update.message.reply_text(f"✅ Админка выдана пользователю {uid}. Доступно право обработки заявок.")

async def revokeadmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("⛔ Только владелец может снимать админку.")
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /revokeadmin TELEGRAM_ID")
        return
    uid = context.args[0]
    if int(uid) == OWNER_ID:
        await update.message.reply_text("Нельзя снять права владельца.")
        return
    db["admins"].pop(uid, None)
    save_db()
    await update.message.reply_text(f"✅ Админка пользователя {uid} снята.")

async def setrights(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("⛔ Только владелец может менять права.")
        return
    if len(context.args) < 2 or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /setrights ID products,balance,shop,admins,warnings,stats,requests")
        return
    uid = context.args[0]
    rights = set(x.strip() for x in context.args[1].split(",") if x.strip())
    if uid not in db["admins"]:
        await update.message.reply_text("Сначала выдай админку командой /grantadmin ID.")
        return
    if not rights.issubset(PERMISSIONS):
        await update.message.reply_text("Неизвестное право. Допустимые: " + ", ".join(sorted(PERMISSIONS)))
        return
    db["admins"][uid]["permissions"] = sorted(rights)
    save_db()
    await update.message.reply_text("✅ Права обновлены.")

# ================= ПОКУПКА ЗВЁЗД =================

async def begin_stars(query, context):
    context.user_data["flow"] = {"kind": "stars", "step": "amount"}
    await query.edit_message_text(
        "⭐ ПОКУПКА ЗВЁЗД STROGRAM\n\n"
        "Курс: 1 Telegram Star к выдаче = 1 Telegram Star к оплате.\n"
        "Минимальный заказ — 20 звёзд.\n\n"
        "Напиши количество звёзд, которое хочешь получить."
    )

async def stars_amount(update, context):
    try:
        amount = int(update.message.text.strip())
        if amount < 20 or amount > 100000:
            raise ValueError
    except ValueError:
        await update.message.reply_text("❌ Введи целое число от 20 до 100000.")
        return
    context.user_data["flow"] = {
        "kind": "stars", "step": "username", "amount": amount,
        "payment_amount": amount * STARS_RATE,
    }
    await update.message.reply_text(
        f"⭐ К выдаче: {amount} звёзд.\nК оплате: {amount * STARS_RATE} Telegram Stars.\n\n"
        "Укажи Telegram username, на который нужно отправить Stars (например @username).\n"
        "Если username нет, напиши «нет»."
    )

async def stars_username(update, context):
    flow = context.user_data.get("flow", {})
    username = update.message.text.strip()
    if username.lower() == "нет":
        username = ""
    elif not re.fullmatch(r"@?[A-Za-z0-9_]{5,32}", username):
        await update.message.reply_text("❌ Неверный username. Напиши @username или «нет».")
        return
    else:
        username = username.lstrip("@")
    flow["target_username"] = username
    flow["step"] = "photo"
    context.user_data["flow"] = flow
    await update.message.reply_text(
        f"Получатель Stars: {'@' + username if username else 'не указан'}\n\n"
        f"Переведи {flow['payment_amount']} Telegram Stars получателю {PAYMENT_USERNAME}.\n"
        "Затем отправь сюда скриншот. Оплата проверяется администратором вручную."
    )

# ================= МАГАЗИН И ТОВАРЫ =================

async def show_shop(query):
    if not db["shop_active"]:
        await query.edit_message_text("🏪 Магазин временно закрыт.", reply_markup=back_menu())
        return
    rows = []
    for pid, product in db["products"].items():
        if product.get("active"):
            rows.append([InlineKeyboardButton(
                f"{product['name']} — {product['price']} ₽", callback_data=f"buy_product:{pid}"
            )])
    rows.append([InlineKeyboardButton("⬅️ Назад", callback_data="home")])
    await query.edit_message_text("🛒 МАГАЗИН STROGRAM\nВыбери товар:", reply_markup=InlineKeyboardMarkup(rows))

async def begin_product(query, context, pid):
    product = db["products"].get(pid)
    if not product or not product.get("active") or not db["shop_active"]:
        await query.answer("Товар недоступен.", show_alert=True)
        return
    context.user_data["flow"] = {"kind": "product", "step": "photo", "product_id": pid}
    await query.edit_message_text(
        f"🛒 Товар: {product['name']}\nЦена: {product['price']} ₽\nПолучатель: {PAYMENT_USERNAME}\n\n"
        "После оплаты отправь скриншот, затем комментарий. Оплата проверяется вручную."
    )

async def manage_products(query):
    if not can(query.from_user.id, "products"):
        await query.answer("Нет доступа.", show_alert=True)
        return
    rows = []
    for pid, item in db["products"].items():
        status = "🟢" if item.get("active") else "🔴"
        rows.append([InlineKeyboardButton(
            f"{status} {item['name']} — {item['price']} ₽", callback_data=f"edit_product:{pid}"
        )])
    rows.append([InlineKeyboardButton("➕ Добавить товар", callback_data="add_product")])
    rows.append([InlineKeyboardButton("⬅️ Назад", callback_data="admin")])
    await query.edit_message_text("📦 Управление товарами:", reply_markup=InlineKeyboardMarkup(rows))

async def edit_product(query, pid):
    if not can(query.from_user.id, "products"):
        await query.answer("Нет доступа.", show_alert=True)
        return
    item = db["products"].get(pid)
    if not item:
        await query.answer("Товар не найден.", show_alert=True)
        return
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔄 Вкл. / выкл.", callback_data=f"toggle_product:{pid}")],
        [InlineKeyboardButton("✏️ Название", callback_data=f"rename_product:{pid}")],
        [InlineKeyboardButton("💰 Цена", callback_data=f"price_product:{pid}")],
        [InlineKeyboardButton("🗑 Удалить", callback_data=f"delete_product:{pid}")],
        [InlineKeyboardButton("⬅️ Назад", callback_data="manage_products")],
    ])
    await query.edit_message_text(
        f"{item['name']}\nЦена: {item['price']} ₽\nСтатус: {'Активен' if item.get('active') else 'Выключен'}",
        reply_markup=keyboard
    )

# ================= ЗАЯВКИ =================

async def receive_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    flow = context.user_data.get("flow")
    if not flow or flow.get("step") != "photo":
        return
    flow["photo"] = update.message.photo[-1].file_id
    flow["step"] = "comment"
    context.user_data["flow"] = flow
    await update.message.reply_text("✅ Скриншот получен. Напиши комментарий или отправь «-».")

async def finish_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    flow = context.user_data.get("flow")
    if not flow or flow.get("step") != "comment":
        return
    user = update.effective_user
    comment = update.message.text.strip()
    if comment == "-":
        comment = "Без комментария"

    if flow.get("kind") == "stars":
        rid = str(db["next_star_request_id"])
        db["next_star_request_id"] += 1
        request = {
            "user_id": user.id, "buyer_username": user.username or "",
            "target_username": flow.get("target_username", ""),
            "amount": int(flow["amount"]), "payment_amount": int(flow["payment_amount"]),
            "photo": flow["photo"], "comment": comment, "status": "pending",
            "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
        }
        db["star_requests"][rid] = request
        caption = (
            f"⭐ ЗАЯВКА НА STARS №{rid}\n\nПокупатель: {user.full_name}\nTelegram ID: {user.id}\n"
            f"Username покупателя: @{user.username or 'не указан'}\n"
            f"Куда отправить Stars: {'@' + request['target_username'] if request['target_username'] else 'не указан'}\n"
            f"Количество: {request['amount']} ⭐\nОплата: {request['payment_amount']} Telegram Stars\n"
            f"Комментарий: {comment}\nДата: {request['date']}\n\nПроверь перевод вручную."
        )
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Подтвердить", callback_data=f"star_ok:{rid}"),
             InlineKeyboardButton("❌ Отказать", callback_data=f"star_no:{rid}")],
            [InlineKeyboardButton("✉️ Написать ответ", callback_data=f"star_reply:{rid}")],
        ])
        collection_kind = "star"
        user_message = "✅ Заявка отправлена администраторам. Настоящие Stars отправляются вручную после проверки."
    else:
        pid = flow["product_id"]
        product = db["products"].get(pid)
        if not product:
            await update.message.reply_text("❌ Товар больше недоступен.")
            context.user_data.pop("flow", None)
            return
        rid = str(db["next_request_id"])
        db["next_request_id"] += 1
        request = {
            "user_id": user.id, "product_id": pid, "product_name": product["name"],
            "price": product["price"], "photo": flow["photo"], "comment": comment,
            "status": "pending", "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
        }
        db["requests"][rid] = request
        caption = (
            f"🛒 ПОКУПКА ТОВАРА №{rid}\n\nПокупатель: {user.full_name}\nID: {user.id}\n"
            f"Товар: {product['name']}\nЦена: {product['price']} ₽\n"
            f"Комментарий: {comment}\nДата: {request['date']}"
        )
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Подтвердить", callback_data=f"product_ok:{rid}"),
             InlineKeyboardButton("❌ Отказать", callback_data=f"product_no:{rid}")],
            [InlineKeyboardButton("✉️ Написать ответ", callback_data=f"product_reply:{rid}")],
        ])
        collection_kind = "product"
        user_message = "✅ Заявка отправлена на проверку."

    save_db()
    delivered = False
    for admin_id in admins_for("requests"):
        try:
            await context.bot.send_photo(admin_id, flow["photo"], caption=caption, reply_markup=keyboard)
            delivered = True
        except Exception:
            log.exception("Не удалось доставить заявку администратору %s", admin_id)
    await update.message.reply_text(user_message if delivered else
        "Заявка сохранена, но уведомление администратору не доставлено. Администратор должен сначала открыть бота и нажать /start.")
    context.user_data.pop("flow", None)

async def handle_order_action(query, context, kind, action, rid):
    uid = query.from_user.id
    if not can(uid, "requests"):
        await query.answer("⛔ Нет доступа.", show_alert=True)
        return
    collection = db["star_requests"] if kind == "star" else db["requests"]
    async with ORDER_LOCK:
        request = collection.get(rid)
        if not request or request.get("status") != "pending":
            await query.answer("Заявка уже обработана.", show_alert=True)
            return
        if action == "reply":
            context.user_data["admin_reply"] = {"kind": kind, "rid": rid}
            await query.message.reply_text("✉️ Напиши ответ покупателю одним сообщением.")
            await query.answer()
            return
        request["status"] = "approved" if action == "ok" else "rejected"
        request["processed_by"] = uid
        request["processed_at"] = datetime.now().strftime("%d.%m.%Y %H:%M")
        save_db()

    if action == "ok":
        if kind == "star":
            message = (
                "✅ Ваша покупка звёзд подтверждена!\nОжидайте отправки.\n"
                "Настоящие Telegram Stars администратор отправляет вручную."
            )
        else:
            message = "✅ Ваш заказ одобрен! Ожидайте выдачи."
    else:
        message = "❌ Ваш заказ звёзд отклонён." if kind == "star" else "❌ Ваша покупка отклонена."
    try:
        await context.bot.send_message(request["user_id"], message)
    except Exception:
        log.exception("Не удалось уведомить покупателя")
    try:
        await query.edit_message_caption(
            caption=(query.message.caption or "") + ("\n\n✅ ПОДТВЕРЖДЕНО" if action == "ok" else "\n\n❌ ОТКЛОНЕНО"),
            reply_markup=None
        )
    except Exception:
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass
    await query.answer("Заявка обработана.")

async def admin_reply_text(update, context):
    data = context.user_data.get("admin_reply")
    if not data:
        return False
    if not can(update.effective_user.id, "requests"):
        await update.message.reply_text("⛔ Нет доступа.")
        context.user_data.pop("admin_reply", None)
        return True
    collection = db["star_requests"] if data["kind"] == "star" else db["requests"]
    request = collection.get(data["rid"])
    if not request:
        await update.message.reply_text("Заявка не найдена.")
    else:
        try:
            await context.bot.send_message(request["user_id"], "✉️ Ответ администратора StroGram:\n\n" + update.message.text)
            await update.message.reply_text("✅ Ответ отправлен.")
        except Exception:
            await update.message.reply_text("❌ Не удалось отправить ответ.")
    context.user_data.pop("admin_reply", None)
    return True

async def list_orders(query, kind):
    if not can(query.from_user.id, "requests"):
        await query.answer("Нет доступа.", show_alert=True)
        return
    collection = db["star_requests"] if kind == "star" else db["requests"]
    rows = []
    for rid, item in collection.items():
        if item.get("status") != "pending":
            continue
        label = f"⭐ #{rid} — {item.get('amount')} Stars" if kind == "star" else f"🛒 #{rid} — {item.get('product_name')}"
        rows.append([InlineKeyboardButton(label, callback_data=f"open_{kind}:{rid}")])
    rows.append([InlineKeyboardButton("⬅️ Назад", callback_data="admin")])
    await query.edit_message_text("Заявки, ожидающие проверки:", reply_markup=InlineKeyboardMarkup(rows))

async def open_order(query, kind, rid):
    if not can(query.from_user.id, "requests"):
        await query.answer("Нет доступа.", show_alert=True)
        return
    collection = db["star_requests"] if kind == "star" else db["requests"]
    item = collection.get(rid)
    if not item:
        await query.answer("Заявка не найдена.", show_alert=True)
        return
    if kind == "star":
        text = (
            f"⭐ ЗАЯВКА №{rid}\nПокупатель ID: {item['user_id']}\n"
            f"Username покупателя: @{item.get('buyer_username') or 'не указан'}\n"
            f"Username для выдачи: @{item.get('target_username') or 'не указан'}\n"
            f"К выдаче: {item['amount']} ⭐\nОплата: {item['payment_amount']} Telegram Stars\n"
            f"Комментарий: {item['comment']}\nДата: {item['date']}\nСтатус: {item['status']}"
        )
        prefix = "star"
    else:
        text = (
            f"🛒 ЗАЯВКА №{rid}\nПокупатель ID: {item['user_id']}\n"
            f"Товар: {item['product_name']}\nЦена: {item['price']} ₽\n"
            f"Комментарий: {item['comment']}\nДата: {item['date']}\nСтатус: {item['status']}"
        )
        prefix = "product"
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Подтвердить", callback_data=f"{prefix}_ok:{rid}"),
         InlineKeyboardButton("❌ Отказать", callback_data=f"{prefix}_no:{rid}")],
        [InlineKeyboardButton("✉️ Написать ответ", callback_data=f"{prefix}_reply:{rid}")],
        [InlineKeyboardButton("⬅️ К заявкам", callback_data="admin_star_orders" if kind == "star" else "admin_product_orders")],
    ])
    await query.edit_message_text(text, reply_markup=keyboard)

# ================= ОБРАБОТКА НИЖНЕЙ ПАНЕЛИ =================

async def show_admins(update):
    lines = ["👥 Список администраторов:"]
    if not db["admins"]:
        lines.append("Пока дополнительных администраторов нет.")
    for uid, info in db["admins"].items():
        lines.append(f"ID: {uid}\nПрава: {', '.join(info.get('permissions', [])) or 'нет'}")
    await update.message.reply_text("\n\n".join(lines))

async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg or not msg.text:
        return
    if await admin_reply_text(update, context):
        return

    text = msg.text.strip()
    flow = context.user_data.get("flow")
    if flow:
        if flow.get("kind") == "stars" and flow.get("step") == "amount":
            await stars_amount(update, context)
            return
        if flow.get("kind") == "stars" and flow.get("step") == "username":
            await stars_username(update, context)
            return
        if flow.get("step") == "comment":
            await finish_order(update, context)
            return

    mode = context.user_data.get("admin_mode")
    uid = update.effective_user.id

    # Нижние кнопки пользовательского меню
    user_actions = {value: key for key, value in USER_BUTTONS.items()}
    user_action = user_actions.get(text)
    if user_action:
        if user_action == "admin":
            if not is_admin(uid):
                await msg.reply_text("⛔ Доступ запрещён.", reply_markup=user_reply_keyboard(uid))
                return
            await msg.reply_text("👑 Админ-панель открыта. Управление — кнопками снизу.", reply_markup=admin_reply_keyboard(uid))
            await msg.reply_text("Дополнительные разделы:", reply_markup=admin_inline_keyboard(uid))
            return
        if user_action == "shop":
            if not db["shop_active"]:
                await msg.reply_text("🏪 Магазин временно закрыт.")
                return
            rows = [[InlineKeyboardButton(f"{v['name']} — {v['price']} ₽", callback_data=f"buy_product:{k}")] for k, v in db["products"].items() if v.get("active")]
            rows.append([InlineKeyboardButton("⬅️ Главное меню", callback_data="home")])
            await msg.reply_text("🛒 МАГАЗИН STROGRAM\nВыбери товар:", reply_markup=InlineKeyboardMarkup(rows))
            return
        if user_action == "stars":
            context.user_data["flow"] = {"kind": "stars", "step": "amount"}
            await msg.reply_text("⭐ Сколько звёзд хочешь купить? Минимум 20. Курс 1:1.")
            return
        if user_action == "balance":
            user = get_user(uid)
            await msg.reply_text(f"💰 Внутренний баланс: {user['balance']} ₽\n⭐ Звёзды StroGram: {user['stars']} ⭐")
            return
        if user_action == "profile":
            user = get_user(uid)
            await msg.reply_text(f"👤 Профиль StroGram\nID: {uid}\nБаланс: {user['balance']} ₽\nЗвёзды StroGram: {user['stars']} ⭐\nПредупреждений: {len(user['warnings'])}")
            return
        if user_action == "free":
            user = get_user(uid)
            if user["free_number_used"]:
                await msg.reply_text("❌ Бесплатный тестовый номер уже использован.")
            else:
                user["free_number_used"] = True
                save_db()
                await msg.reply_text("🎁 Тестовый номер: +999000000000\nЭто демонстрационный номер, он не принимает реальные SMS.")
            return
        if user_action == "support":
            await msg.reply_text("📞 Поддержка: https://t.me/Tyrbo_officiall")
            return

    # Нижние кнопки админ-панели
    button_actions = {value: key for key, value in ADMIN_BUTTONS.items()}
    action = button_actions.get(text)
    if action:
        if not is_admin(uid):
            await msg.reply_text("⛔ Доступ запрещён.")
            return
        if action == "exit":
            context.user_data.pop("admin_mode", None)
            await msg.reply_text("Ты вышел из админ-панели.", reply_markup=user_reply_keyboard(uid))
            await msg.reply_text("Главное меню:", reply_markup=main_keyboard(uid))
            return
        if action == "warning":
            if not can(uid, "warnings"):
                await msg.reply_text("⛔ Нет доступа.")
                return
            context.user_data["admin_mode"] = "warning"
            await msg.reply_text("Отправь Telegram ID и причину предупреждения.\nПример: 123456789 Нарушение правил")
            return
        if action == "shop":
            if not can(uid, "shop"):
                await msg.reply_text("⛔ Нет доступа.")
                return
            db["shop_active"] = not db["shop_active"]
            save_db()
            await msg.reply_text("🏪 Магазин теперь " + ("ВКЛЮЧЁН." if db["shop_active"] else "ВЫКЛЮЧЕН."))
            return
        if action == "requests":
            if not can(uid, "requests"):
                await msg.reply_text("⛔ Нет доступа.")
                return
            await msg.reply_text("Выбери тип заявок:", reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🛒 Заявки товаров", callback_data="admin_product_orders")],
                [InlineKeyboardButton("⭐ Заявки Stars", callback_data="admin_star_orders")],
            ]))
            return
        if action == "stats":
            if not can(uid, "stats"):
                await msg.reply_text("⛔ Нет доступа.")
                return
            await msg.reply_text(
                "📊 СТАТИСТИКА\n\n"
                f"Пользователей: {len(db['users'])}\nТоваров: {len(db['products'])}\n"
                f"Заявок товаров: {len(db['requests'])}\nЗаявок Stars: {len(db['star_requests'])}"
            )
            return
        if action in ("grant", "revoke", "rights"):
            if not is_owner(uid):
                await msg.reply_text("⛔ Только владелец может управлять администраторами.")
                return
            context.user_data["admin_mode"] = action
            prompts = {
                "grant": "Отправь Telegram ID пользователя, которому выдать админку.",
                "revoke": "Отправь Telegram ID пользователя, у которого снять админку.",
                "rights": "Отправь ID и права через пробел.\nПример: 123456789 products,balance,requests\nПрава: " + ",".join(sorted(PERMISSIONS)),
            }
            await msg.reply_text(prompts[action])
            return
        if action == "admins":
            if not is_owner(uid):
                await msg.reply_text("⛔ Только владелец.")
                return
            await show_admins(update)
            return
        if action == "products":
            if not can(uid, "products"):
                await msg.reply_text("⛔ Нет доступа.")
                return
            if not db["products"]:
                await msg.reply_text("Товаров пока нет.")
            else:
                lines = ["📦 Товары:"]
                for pid, p in db["products"].items():
                    lines.append(f"ID {pid}: {p['name']} — {p['price']} ₽ — {'активен' if p.get('active') else 'выключен'}")
                await msg.reply_text("\n".join(lines))
            return
        if action == "add_product":
            if not can(uid, "products"):
                await msg.reply_text("⛔ Нет доступа.")
                return
            context.user_data["admin_mode"] = "add_product_name"
            await msg.reply_text("Напиши название нового товара.")
            return
        if action in ("edit_product", "toggle_product", "delete_product"):
            if not can(uid, "products"):
                await msg.reply_text("⛔ Нет доступа.")
                return
            context.user_data["admin_mode"] = action
            prompt = {
                "edit_product": "Отправь ID и новое название. Можно добавить цену через |.\nПример: 2 Новый значок | 150",
                "toggle_product": "Отправь ID товара, чтобы переключить активность.",
                "delete_product": "Отправь ID товара, который нужно удалить.",
            }
            await msg.reply_text(prompt[action])
            return
        if action == "credit":
            if not can(uid, "balance"):
                await msg.reply_text("⛔ Нет доступа.")
                return
            context.user_data["admin_mode"] = "credit"
            await msg.reply_text("Отправь Telegram ID и сумму через пробел. Например: 123456789 100")
            return

    # Ввод данных для выбранного действия
    if not mode:
        return

    if mode == "credit":
        if not can(uid, "balance"):
            context.user_data.pop("admin_mode", None)
            await msg.reply_text("⛔ Нет доступа.")
            return
        try:
            target_s, amount_s = text.split()
            target, amount = int(target_s), int(amount_s)
            if target <= 0 or amount <= 0:
                raise ValueError
            get_user(target)["balance"] += amount
            save_db()
            await msg.reply_text(f"✅ Начислено {amount} ₽ пользователю {target}.")
            try:
                await context.bot.send_message(target, f"💰 Вам начислено {amount} ₽ внутреннего баланса StroGram.")
            except Exception:
                await msg.reply_text("Пользователь ещё не запускал бота, уведомление не доставлено.")
        except Exception:
            await msg.reply_text("Неверный формат. Пример: 123456789 100")
            return

    elif mode == "warning":
        if not can(uid, "warnings"):
            context.user_data.pop("admin_mode", None)
            await msg.reply_text("⛔ Нет доступа.")
            return
        try:
            target_s, reason = text.split(maxsplit=1)
            target = int(target_s)
            if target <= 0 or not reason.strip():
                raise ValueError
            get_user(target)["warnings"].append(reason.strip())
            save_db()
            await msg.reply_text("✅ Предупреждение сохранено.")
            try:
                await context.bot.send_message(target, f"⚠️ Вам выдано предупреждение:\n{reason}")
            except Exception:
                await msg.reply_text("Пользователь ещё не запускал бота, уведомление не доставлено.")
        except Exception:
            await msg.reply_text("Формат: TELEGRAM_ID ПРИЧИНА")
            return

    elif mode == "grant":
        if not is_owner(uid):
            await msg.reply_text("⛔ Только владелец.")
            return
        if not text.isdigit() or int(text) == OWNER_ID:
            await msg.reply_text("Отправь корректный Telegram ID.")
            return
        db["admins"][text] = {"permissions": ["requests"]}
        save_db()
        await msg.reply_text(f"✅ Админка выдана ID {text}. По умолчанию право: requests.")

    elif mode == "revoke":
        if not is_owner(uid):
            await msg.reply_text("⛔ Только владелец.")
            return
        if not text.isdigit() or int(text) == OWNER_ID:
            await msg.reply_text("Отправь корректный ID другого администратора.")
            return
        db["admins"].pop(text, None)
        save_db()
        await msg.reply_text(f"✅ Админка пользователя {text} снята.")

    elif mode == "rights":
        if not is_owner(uid):
            await msg.reply_text("⛔ Только владелец.")
            return
        try:
            target, rights_text = text.split(maxsplit=1)
            rights = set(x.strip() for x in rights_text.split(",") if x.strip())
            if not target.isdigit() or target not in db["admins"] or not rights.issubset(PERMISSIONS):
                raise ValueError
            db["admins"][target]["permissions"] = sorted(rights)
            save_db()
            await msg.reply_text("✅ Права обновлены.")
        except Exception:
            await msg.reply_text("Формат: ID products,balance,shop,admins,warnings,stats,requests")
            return

    elif mode == "add_product_name":
        if not can(uid, "products"):
            await msg.reply_text("⛔ Нет доступа.")
            return
        context.user_data["new_product_name"] = text
        context.user_data["admin_mode"] = "add_product_price"
        await msg.reply_text("Теперь отправь цену товара целым числом в рублях.")
        return

    elif mode == "add_product_price":
        if not can(uid, "products"):
            await msg.reply_text("⛔ Нет доступа.")
            return
        try:
            price = int(text)
            if price <= 0:
                raise ValueError
            pid = str(max([int(x) for x in db["products"] if str(x).isdigit()] or [0]) + 1)
            db["products"][pid] = {"name": context.user_data.pop("new_product_name", "Новый товар"), "price": price, "active": True}
            save_db()
            await msg.reply_text(f"✅ Товар добавлен. ID: {pid}")
        except Exception:
            await msg.reply_text("Введи целую положительную цену.")
            return

    elif mode == "edit_product":
        try:
            pid, details = text.split(maxsplit=1)
            if pid not in db["products"] or not details.strip():
                raise ValueError
            parts = details.split("|", 1)
            new_name = parts[0].strip()
            if not new_name:
                raise ValueError
            db["products"][pid]["name"] = new_name
            if len(parts) == 2:
                new_price = int(parts[1].strip())
                if new_price <= 0:
                    raise ValueError
                db["products"][pid]["price"] = new_price
            save_db()
            await msg.reply_text("✅ Товар изменён.")
        except Exception:
            await msg.reply_text("Формат: ID Новое название | ЦЕНА\nПример: 2 Новый значок | 150")
            return

    elif mode.startswith("price:"):
        pid = mode.split(":", 1)[1]
        try:
            price = int(text)
            if price <= 0 or pid not in db["products"]:
                raise ValueError
            db["products"][pid]["price"] = price
            save_db()
            await msg.reply_text("✅ Цена товара изменена.")
        except Exception:
            await msg.reply_text("Введи целую положительную цену.")
            return

    elif mode == "toggle_product":
        if text not in db["products"]:
            await msg.reply_text("Товар с таким ID не найден.")
            return
        db["products"][text]["active"] = not db["products"][text].get("active", False)
        save_db()
        await msg.reply_text("✅ Статус товара: " + ("активен." if db["products"][text]["active"] else "выключен."))

    elif mode == "delete_product":
        if text not in db["products"]:
            await msg.reply_text("Товар с таким ID не найден.")
            return
        removed = db["products"].pop(text)
        save_db()
        await msg.reply_text(f"✅ Товар «{removed['name']}» удалён.")

    context.user_data.pop("admin_mode", None)

# ================= ФОТО =================

async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await receive_photo(update, context)

# ================= INLINE CALLBACKS =================

async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    uid = query.from_user.id

    # Не отвечаем заранее: отдельные обработчики сами вызывают query.answer().
    if data == "home":
        await query.answer()
        await query.edit_message_text("🏠 Главное меню StroGram", reply_markup=main_keyboard(uid))
    elif data == "shop":
        await query.answer()
        await show_shop(query)
    elif data == "stars_buy":
        await query.answer()
        await begin_stars(query, context)
    elif data.startswith("buy_product:"):
        await query.answer()
        await begin_product(query, context, data.split(":")[1])
    elif data == "balance":
        await query.answer()
        user = get_user(uid)
        await query.edit_message_text(
            f"💰 Внутренний баланс: {user['balance']} ₽\n⭐ Звёзды StroGram: {user['stars']} ⭐",
            reply_markup=back_menu()
        )
    elif data == "profile":
        await query.answer()
        user = get_user(uid)
        await query.edit_message_text(
            f"👤 Профиль StroGram\n\nID: {uid}\nБаланс: {user['balance']} ₽\n"
            f"Звёзды StroGram: {user['stars']} ⭐\nПредупреждений: {len(user['warnings'])}",
            reply_markup=back_menu()
        )
    elif data == "free":
        await query.answer()
        user = get_user(uid)
        if user["free_number_used"]:
            await query.edit_message_text("❌ Бесплатный тестовый номер уже использован.", reply_markup=back_menu())
        else:
            user["free_number_used"] = True
            save_db()
            await query.edit_message_text(
                "🎁 Тестовый номер: +999000000000\n\nЭто демонстрационный номер. Он не принимает реальные SMS.",
                reply_markup=back_menu()
            )
    elif data == "admin":
        if not is_admin(uid):
            await query.answer("Доступ запрещён.", show_alert=True)
            return
        await query.answer()
        await query.message.reply_text("👑 Админ-панель StroGram. Кнопки управления находятся снизу:", reply_markup=admin_reply_keyboard(uid))
        await query.message.reply_text("Дополнительные разделы:", reply_markup=admin_inline_keyboard(uid))
    elif data == "admin_star_orders":
        await query.answer()
        await list_orders(query, "star")
    elif data == "admin_product_orders":
        await query.answer()
        await list_orders(query, "product")
    elif data.startswith("open_star:"):
        await query.answer()
        await open_order(query, "star", data.split(":")[1])
    elif data.startswith("open_product:"):
        await query.answer()
        await open_order(query, "product", data.split(":")[1])
    elif data.startswith("star_ok:"):
        await handle_order_action(query, context, "star", "ok", data.split(":")[1])
    elif data.startswith("star_no:"):
        await handle_order_action(query, context, "star", "no", data.split(":")[1])
    elif data.startswith("star_reply:"):
        await handle_order_action(query, context, "star", "reply", data.split(":")[1])
    elif data.startswith("product_ok:"):
        await handle_order_action(query, context, "product", "ok", data.split(":")[1])
    elif data.startswith("product_no:"):
        await handle_order_action(query, context, "product", "no", data.split(":")[1])
    elif data.startswith("product_reply:"):
        await handle_order_action(query, context, "product", "reply", data.split(":")[1])
    elif data == "manage_products":
        await query.answer()
        await manage_products(query)
    elif data == "add_product":
        await query.answer()
        if not can(uid, "products"):
            await query.message.reply_text("⛔ Нет доступа.")
            return
        context.user_data["admin_mode"] = "add_product_name"
        await query.message.reply_text("Напиши название нового товара.")
    elif data.startswith("edit_product:"):
        await query.answer()
        await edit_product(query, data.split(":")[1])
    elif data.startswith("toggle_product:"):
        await query.answer()
        if not can(uid, "products"):
            await query.message.reply_text("⛔ Нет доступа.")
            return
        pid = data.split(":")[1]
        if pid in db["products"]:
            db["products"][pid]["active"] = not db["products"][pid].get("active", False)
            save_db()
        await manage_products(query)
    elif data.startswith("rename_product:"):
        await query.answer()
        if not can(uid, "products"):
            await query.message.reply_text("⛔ Нет доступа.")
            return
        pid = data.split(":")[1]
        context.user_data["admin_mode"] = "edit_product"
        context.user_data["edit_product_id"] = pid
        await query.message.reply_text(f"Отправь ID и новое название. Можно добавить цену через |.\nПример: {pid} Новое название | 150")
    elif data.startswith("price_product:"):
        await query.answer()
        if not can(uid, "products"):
            await query.message.reply_text("⛔ Нет доступа.")
            return
        pid = data.split(":")[1]
        context.user_data["admin_mode"] = f"price:{pid}"
        await query.message.reply_text(f"Отправь новую цену для товара ID {pid} в рублях.")
    elif data.startswith("delete_product:"):
        await query.answer()
        if not can(uid, "products"):
            await query.message.reply_text("⛔ Нет доступа.")
            return
        pid = data.split(":")[1]
        db["products"].pop(pid, None)
        save_db()
        await manage_products(query)
    elif data == "credit":
        await query.answer()
        if not can(uid, "balance"):
            await query.message.reply_text("⛔ Нет доступа.")
            return
        context.user_data["admin_mode"] = "credit"
        await query.message.reply_text("Отправь Telegram ID и сумму через пробел.")
    elif data == "warning":
        await query.answer()
        if not can(uid, "warnings"):
            await query.message.reply_text("⛔ Нет доступа.")
            return
        context.user_data["admin_mode"] = "warning"
        await query.message.reply_text("Отправь Telegram ID и причину предупреждения.")
    elif data == "toggle_shop":
        await query.answer()
        if not can(uid, "shop"):
            await query.message.reply_text("⛔ Нет доступа.")
            return
        db["shop_active"] = not db["shop_active"]
        save_db()
        await query.edit_message_text(
            "🏪 Магазин теперь " + ("включён." if db["shop_active"] else "выключен."),
            reply_markup=back_menu()
        )
    elif data == "stats":
        await query.answer()
        if not can(uid, "stats"):
            await query.message.reply_text("⛔ Нет доступа.")
            return
        await query.edit_message_text(
            "📊 СТАТИСТИКА\n\n"
            f"Пользователей: {len(db['users'])}\nТоваров: {len(db['products'])}\n"
            f"Заявок товаров: {len(db['requests'])}\nЗаявок звёзд: {len(db['star_requests'])}",
            reply_markup=back_menu()
        )
    elif data == "admins_help":
        await query.answer()
        if not is_owner(uid):
            await query.message.reply_text("⛔ Только владелец.")
            return
        await query.edit_message_text(
            "👥 УПРАВЛЕНИЕ АДМИНИСТРАТОРАМИ\n\n"
            "/grantadmin ID — выдать админку\n/revokeadmin ID — снять админку\n"
            "/setrights ID products,balance,shop,admins,warnings,stats,requests",
            reply_markup=back_menu()
        )

# ================= ЗАПУСК =================

def main():
    if not BOT_TOKEN:
        raise RuntimeError("В настройках FadeHost не задан BOT_TOKEN.")
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_command))
    app.add_handler(CommandHandler("grantadmin", grantadmin))
    app.add_handler(CommandHandler("revokeadmin", revokeadmin))
    app.add_handler(CommandHandler("setrights", setrights))
    app.add_handler(CallbackQueryHandler(callbacks))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    log.info("StroGram запущен.")
    app.run_polling()

if __name__ == "__main__":
    main()
