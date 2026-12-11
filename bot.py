import os
import json
import re
import logging
from datetime import datetime
from pathlib import Path

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters,
)

# ================= НАСТРОЙКИ =================

BOT_TOKEN = os.getenv("BOT_TOKEN")
OWNER_ID = 8755199628
PAYMENT_USERNAME = "@Tyrbo_officiall"

# Курс: 100 звёзд StroGram = 5 настоящих Telegram Stars.
# Настоящие Stars проверяются и отправляются администратором вручную.
STARS_RATE_NUMERATOR = 5
STARS_RATE_DENOMINATOR = 100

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


# ================= БАЗА =================

def load_db():
    if DB_FILE.exists():
        try:
            data = json.loads(DB_FILE.read_text(encoding="utf-8"))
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
    return data


db = load_db()


def save_db():
    temp = DB_FILE.with_suffix(".tmp")
    temp.write_text(
        json.dumps(db, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    temp.replace(DB_FILE)


def get_user(uid):
    key = str(uid)
    db["users"].setdefault(key, {
        "balance": 0,
        "stars": 0,
        "free_number_used": False,
        "warnings": [],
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

USER_BUTTONS = [
    ["🎁 Бесплатный тестовый номер", "🛒 Магазин"],
    ["⭐ Купить звёзды", "💰 Мой баланс"],
    ["👤 Профиль", "📞 Поддержка"],
]
ADMIN_BUTTONS = [
    ["🛒 Запросы покупок", "⭐ Покупки звёзд", "📊 Статистика"],
    ["📦 Товары", "➕ Создать товар", "✏️ Изменить товар"],
    ["🔄 Активность товара", "🗑 Удалить товар", "💰 Начислить баланс"],
    ["⚠️ Выдать предупреждение", "🏪 Статус магазина"],
    ["👑 Выдать админку", "🚫 Снять админку"],
    ["🔐 Управление правами", "👥 Список админов"],
    ["⬅️ Выйти из админки"],
]

def main_keyboard(uid):
    rows = [row[:] for row in USER_BUTTONS]
    if is_admin(uid):
        rows.append(["👑 Админ-панель"])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)

def admin_keyboard(uid):
    rows = [row[:] for row in ADMIN_BUTTONS]
    if not is_owner(uid):
        rows = [row for row in rows if row not in (["👑 Выдать админку", "🚫 Снять админку"], ["🔐 Управление правами", "👥 Список админов"])]
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)

def back_menu():
    return InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Главное меню", callback_data="home")]])

# ================= СТАРТ / КОМАНДЫ =================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    get_user(update.effective_user.id)
    save_db()
    await update.message.reply_text(
        "👋 Добро пожаловать в StroGram!\nВыбери раздел:",
        reply_markup=main_keyboard(update.effective_user.id)
    )


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_admin(uid):
        await update.message.reply_text("⛔ Доступ запрещён.")
        return
    await update.message.reply_text("👑 Админ-панель. Выбери действие:", reply_markup=admin_keyboard(uid))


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
    await update.message.reply_text(
        f"✅ Админка выдана пользователю {uid}.\n"
        "По умолчанию доступна обработка заявок."
    )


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
        await update.message.reply_text(
            "Формат: /setrights ID products,balance,shop,warnings,stats,requests"
        )
        return
    uid = context.args[0]
    rights = set(context.args[1].split(","))
    if uid not in db["admins"]:
        await update.message.reply_text("Сначала выдай админку командой /grantadmin ID.")
        return
    if not rights.issubset(PERMISSIONS):
        await update.message.reply_text("Есть неизвестное право. Проверь список прав.")
        return
    db["admins"][uid]["permissions"] = sorted(rights)
    save_db()
    await update.message.reply_text("✅ Права обновлены.")


# ================= ПОКУПКА ЗВЁЗД =================

async def begin_stars(query, context):
    context.user_data["flow"] = {"kind": "stars", "step": "amount"}
    await query.edit_message_text(
        "⭐ ПОКУПКА ЗВЁЗД STROGRAM\n\n"
        "Курс: 100 звёзд StroGram = 5 настоящих Telegram Stars.\n"
        "Минимальный заказ — 100 звёзд StroGram.\n"
        "Количество должно быть кратно 20.\n\n"
        "Напиши количество звёзд, которое хочешь получить."
    )


async def stars_amount(update, context):
    try:
        amount = int(update.message.text.strip())
        if amount < 100 or amount > 100000 or amount % 20 != 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("❌ Введи число от 100 до 100000, кратное 20 (например, 100, 200 или 500).")
        return

    context.user_data["flow"] = {
        "kind": "stars",
        "step": "username",
        "amount": amount,
        "payment_amount": amount * STARS_RATE_NUMERATOR // STARS_RATE_DENOMINATOR,
    }
    await update.message.reply_text(
        f"⭐ Ты получишь: {amount} звёзд StroGram.\n"
        f"К оплате: {amount * STARS_RATE_NUMERATOR // STARS_RATE_DENOMINATOR} настоящих Telegram Stars.\n\n"
        "Теперь укажи свой Telegram username, на который нужно отправить Stars.\n"
        "Например: @username\n\n"
        "Если у тебя нет username, напиши «нет»."
    )


async def stars_username(update, context):
    flow = context.user_data.get("flow", {})
    username = update.message.text.strip()

    if username.lower() == "нет":
        username = ""
    elif not re.fullmatch(r"@?[A-Za-z0-9_]{5,32}", username):
        await update.message.reply_text(
            "❌ Неверный username. Напиши его в формате @username или «нет»."
        )
        return
    else:
        username = username.lstrip("@")

    flow["target_username"] = username
    flow["step"] = "photo"
    context.user_data["flow"] = flow

    await update.message.reply_text(
        f"Получатель Stars: {'@' + username if username else 'username не указан'}\n\n"
        f"Для оплаты переведи {flow['payment_amount']} настоящих Telegram Stars "
        f"получателю {PAYMENT_USERNAME}.\n\n"
        "После перевода отправь сюда скриншот подтверждения."
    )


# ================= ПОКУПКА ТОВАРОВ =================

async def show_shop(query):
    if not db["shop_active"]:
        await query.edit_message_text("🏪 Магазин временно закрыт.", reply_markup=back_menu())
        return

    rows = []
    for pid, product in db["products"].items():
        if product.get("active"):
            rows.append([InlineKeyboardButton(
                f"{product['name']} — {product['price']} ₽",
                callback_data=f"buy_product:{pid}"
            )])
    rows.append([InlineKeyboardButton("⬅️ Назад", callback_data="home")])
    await query.edit_message_text(
        "🛒 МАГАЗИН STROGRAM\nВыбери товар:",
        reply_markup=InlineKeyboardMarkup(rows)
    )


async def begin_product(query, context, pid):
    product = db["products"].get(pid)
    if not product or not product.get("active") or not db["shop_active"]:
        await query.message.reply_text("Товар недоступен.")
        return
    context.user_data["flow"] = {
        "kind": "product",
        "step": "photo",
        "product_id": pid,
    }
    await query.edit_message_text(
        f"🛒 Товар: {product['name']}\n"
        f"Цена: {product['price']} ₽\n"
        f"Получатель: {PAYMENT_USERNAME}\n\n"
        "После оплаты отправь скриншот, затем комментарий.\n"
        "Оплата проверяется вручную."
    )


# ================= ПРИЁМ СКРИНШОТА И ЗАЯВКИ =================

async def receive_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    flow = context.user_data.get("flow")
    if not flow or flow.get("step") != "photo":
        return

    flow["photo"] = update.message.photo[-1].file_id
    flow["step"] = "comment"
    context.user_data["flow"] = flow
    await update.message.reply_text(
        "✅ Скриншот получен.\n"
        "Теперь напиши комментарий к заявке или отправь «-», если комментария нет."
    )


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
            "user_id": user.id,
            "buyer_username": user.username or "",
            "target_username": flow.get("target_username", ""),
            "amount": int(flow["amount"]),
            "payment_amount": int(flow["payment_amount"]),
            "photo": flow["photo"],
            "comment": comment,
            "status": "pending",
            "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
        }
        db["star_requests"][rid] = request
        caption = (
            f"⭐ ЗАЯВКА НА STARS №{rid}\n\n"
            f"Покупатель: {user.full_name}\n"
            f"Telegram ID: {user.id}\n"
            f"Username покупателя: @{user.username or 'не указан'}\n"
            f"Куда отправить Stars: "
            f"{'@' + request['target_username'] if request['target_username'] else 'не указан'}\n"
            f"Количество к выдаче: {request['amount']} ⭐\n"
            f"Оплата: {request['payment_amount']} настоящих Telegram Stars\n"
            f"Комментарий: {comment}\n"
            f"Дата: {request['date']}\n\n"
            "Проверь перевод в своём аккаунте вручную."
        )
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✅ Подтвердить", callback_data=f"star_ok:{rid}"),
                InlineKeyboardButton("❌ Отказать", callback_data=f"star_no:{rid}"),
            ],
            [InlineKeyboardButton("✉️ Написать ответ", callback_data=f"star_reply:{rid}")],
        ])
        for admin_id in admins_for("requests"):
            try:
                await context.bot.send_photo(
                    admin_id, flow["photo"], caption=caption, reply_markup=keyboard
                )
            except Exception:
                log.exception("Не удалось доставить заявку администратору")

        await update.message.reply_text(
            "✅ Заявка отправлена администраторам!\n\n"
            "После проверки перевода ты получишь уведомление.\n"
            "Настоящие Telegram Stars отправляются вручную администратором."
        )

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
            "user_id": user.id,
            "product_id": pid,
            "product_name": product["name"],
            "price": product["price"],
            "photo": flow["photo"],
            "comment": comment,
            "status": "pending",
            "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
        }
        db["requests"][rid] = request
        caption = (
            f"🛒 ПОКУПКА ТОВАРА №{rid}\n\n"
            f"Покупатель: {user.full_name}\n"
            f"ID: {user.id}\n"
            f"Товар: {product['name']}\n"
            f"Цена: {product['price']} ₽\n"
            f"Комментарий: {comment}\n"
            f"Дата: {request['date']}"
        )
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✅ Подтвердить", callback_data=f"product_ok:{rid}"),
                InlineKeyboardButton("❌ Отказать", callback_data=f"product_no:{rid}"),
            ],
            [InlineKeyboardButton("✉️ Написать ответ", callback_data=f"product_reply:{rid}")],
        ])
        for admin_id in admins_for("requests"):
            try:
                await context.bot.send_photo(
                    admin_id, flow["photo"], caption=caption, reply_markup=keyboard
                )
            except Exception:
                log.exception("Не удалось доставить заявку администратору")

        await update.message.reply_text("✅ Заявка отправлена на проверку.")

    save_db()
    context.user_data.pop("flow", None)


# ================= ОБРАБОТКА ЗАЯВОК АДМИНОМ =================

async def handle_order_action(query, context, kind, action, rid):
    uid = query.from_user.id
    if not can(uid, "requests"):
        await query.message.reply_text("⛔ Нет доступа.")
        return

    collection = db["star_requests"] if kind == "star" else db["requests"]
    request = collection.get(rid)

    if not request or request.get("status") != "pending":
        await query.message.reply_text("Заявка уже обработана.")
        return

    if action == "reply":
        context.user_data["admin_reply"] = {"kind": kind, "rid": rid}
        await query.message.reply_text("✉️ Напиши ответ покупателю одним сообщением.")
        return

    if action == "ok":
        request["status"] = "approved"
        request["processed_by"] = uid
        request["processed_at"] = datetime.now().strftime("%d.%m.%Y %H:%M")
        save_db()

        if kind == "star":
            message = (
                "✅ Ваша покупка звёзд подтверждена!\n"
                "Ожидайте начисления.\n\n"
                "Администратор проверил оплату. Настоящие Telegram Stars "
                "будут отправлены вручную на указанный вами аккаунт."
            )
        else:
            message = "✅ Ваш заказ одобрен! Ожидайте выдачи."

    else:
        request["status"] = "rejected"
        request["processed_by"] = uid
        request["processed_at"] = datetime.now().strftime("%d.%m.%Y %H:%M")
        save_db()
        message = (
            "❌ Ваш заказ звёзд отклонён."
            if kind == "star"
            else "❌ Ваша покупка отклонена."
        )

    try:
        await context.bot.send_message(request["user_id"], message)
    except Exception:
        log.exception("Не удалось уведомить покупателя")

    status_text = "✅ ПОДТВЕРЖДЕНО" if action == "ok" else "❌ ОТКЛОНЕНО"
    try:
        await query.edit_message_caption(
            caption=(query.message.caption or "") + f"\n\n{status_text}",
            reply_markup=None
        )
    except Exception:
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass



async def admin_reply_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    data = context.user_data.get("admin_reply")
    if not data:
        return False

    if not can(update.effective_user.id, "requests"):
        return False

    collection = db["star_requests"] if data["kind"] == "star" else db["requests"]
    request = collection.get(data["rid"])

    if not request or request.get("status") != "pending":
        await update.message.reply_text("Заявка уже обработана или не найдена.")
        context.user_data.pop("admin_reply", None)
        return True

    try:
        await context.bot.send_message(
            request["user_id"],
            "✉️ Ответ администратора StroGram:\n\n" + update.message.text
        )
        await update.message.reply_text("✅ Ответ отправлен.")
    except Exception:
        await update.message.reply_text("❌ Не удалось отправить ответ.")

    context.user_data.pop("admin_reply", None)
    return True


# ================= СПИСКИ ЗАЯВОК =================

async def list_orders(query, kind):
    if not can(query.from_user.id, "requests"):
        await query.message.reply_text("Нет доступа.")
        return

    collection = db["star_requests"] if kind == "star" else db["requests"]
    rows = []

    for rid, item in collection.items():
        if item.get("status") != "pending":
            continue
        if kind == "star":
            label = f"⭐ #{rid} — {item['amount']} Stars"
        else:
            label = f"🛒 #{rid} — {item['product_name']}"
        rows.append([InlineKeyboardButton(label, callback_data=f"open_{kind}:{rid}")])

    rows.append([InlineKeyboardButton("⬅️ Назад", callback_data="admin")])
    await query.edit_message_text(
        "Заявки, ожидающие проверки:",
        reply_markup=InlineKeyboardMarkup(rows)
    )


async def open_order(query, kind, rid):
    if not can(query.from_user.id, "requests"):
        await query.message.reply_text("Нет доступа.")
        return

    collection = db["star_requests"] if kind == "star" else db["requests"]
    item = collection.get(rid)
    if not item:
        await query.message.reply_text("Заявка не найдена.")
        return

    if kind == "star":
        text = (
            f"⭐ ЗАЯВКА №{rid}\n\n"
            f"Покупатель ID: {item['user_id']}\n"
            f"Username покупателя: @{item.get('buyer_username') or 'не указан'}\n"
            f"Username для выдачи: @{item['target_username'] or 'не указан'}\n"
            f"К выдаче: {item['amount']} ⭐\n"
            f"Оплачено должно быть: {item['payment_amount']} настоящих Telegram Stars\n"
            f"Комментарий: {item['comment']}\n"
            f"Дата: {item['date']}\n"
            f"Статус: {item['status']}"
        )
        prefix = "star"
    else:
        text = (
            f"🛒 ЗАЯВКА №{rid}\n\n"
            f"Покупатель ID: {item['user_id']}\n"
            f"Товар: {item['product_name']}\n"
            f"Цена: {item['price']} ₽\n"
            f"Комментарий: {item['comment']}\n"
            f"Дата: {item['date']}\n"
            f"Статус: {item['status']}"
        )
        prefix = "product"

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Подтвердить", callback_data=f"{prefix}_ok:{rid}"),
            InlineKeyboardButton("❌ Отказать", callback_data=f"{prefix}_no:{rid}"),
        ],
        [InlineKeyboardButton("✉️ Написать ответ", callback_data=f"{prefix}_reply:{rid}")],
        [InlineKeyboardButton(
            "⬅️ К заявкам",
            callback_data="admin_star_orders" if kind == "star" else "admin_product_orders"
        )],
    ])
    await query.edit_message_text(text, reply_markup=keyboard)


# ================= ТОВАРЫ: УПРАВЛЕНИЕ =================

async def manage_products(query):
    if not can(query.from_user.id, "products"):
        await query.message.reply_text("Нет доступа.")
        return

    rows = []
    for pid, item in db["products"].items():
        status = "🟢" if item["active"] else "🔴"
        rows.append([InlineKeyboardButton(
            f"{status} {item['name']} — {item['price']} ₽",
            callback_data=f"edit_product:{pid}"
        )])

    rows.append([InlineKeyboardButton("➕ Добавить товар", callback_data="add_product")])
    rows.append([InlineKeyboardButton("⬅️ Назад", callback_data="admin")])
    await query.edit_message_text(
        "📦 Управление товарами:",
        reply_markup=InlineKeyboardMarkup(rows)
    )


async def edit_product(query, context, pid):
    if not can(query.from_user.id, "products"):
        await query.message.reply_text("Нет доступа.")
        return
    item = db["products"].get(pid)
    if not item:
        await query.message.reply_text("Товар не найден.")
        return

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔄 Вкл. / выкл.", callback_data=f"toggle_product:{pid}")],
        [InlineKeyboardButton("✏️ Название", callback_data=f"rename_product:{pid}")],
        [InlineKeyboardButton("💰 Цена", callback_data=f"price_product:{pid}")],
        [InlineKeyboardButton("🗑 Удалить", callback_data=f"delete_product:{pid}")],
        [InlineKeyboardButton("⬅️ Назад", callback_data="manage_products")],
    ])
    await query.edit_message_text(
        f"{item['name']}\nЦена: {item['price']} ₽\n"
        f"Статус: {'Активен' if item['active'] else 'Выключен'}",
        reply_markup=keyboard
    )



async def send_orders_reply(update, kind):
    collection = db["star_requests"] if kind == "star" else db["requests"]
    rows=[]
    for rid, item in collection.items():
        if item.get("status") == "pending":
            label = f"#{rid} — ID {item.get('user_id','?')}"
            rows.append([InlineKeyboardButton(label, callback_data=f"open_{'star' if kind=='star' else 'product'}:{rid}")])
    if not rows: await update.message.reply_text("Ожидающих заявок нет.")
    else: await update.message.reply_text("Ожидающие заявки:", reply_markup=InlineKeyboardMarkup(rows))

# ================= ТЕКСТОВЫЕ ДЕЙСТВИЯ =================

async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await admin_reply_text(update, context):
        return

    text = update.message.text.strip()
    uid = update.effective_user.id
    # Нижняя клавиатура: навигационные кнопки обрабатываются как команды, а не как ввод в чат.
    if text in {"👑 Админ-панель", "⬅️ Выйти из админки"}:
        context.user_data.pop("flow", None)
        context.user_data.pop("admin_mode", None)
        if text == "👑 Админ-панель":
            if not is_admin(uid):
                await update.message.reply_text("⛔ Доступ запрещён.", reply_markup=main_keyboard(uid))
                return
            await update.message.reply_text("👑 Админ-панель. Выбери действие:", reply_markup=admin_keyboard(uid))
        else:
            await update.message.reply_text("🏠 Главное меню StroGram", reply_markup=main_keyboard(uid))
        return

    if text in {"🎁 Бесплатный тестовый номер", "🛒 Магазин", "⭐ Купить звёзды", "💰 Мой баланс", "👤 Профиль", "📞 Поддержка"} and not context.user_data.get("flow") and not context.user_data.get("admin_mode"):
        if text == "🎁 Бесплатный тестовый номер":
            user = get_user(uid)
            if user["free_number_used"]:
                msg = "❌ Бесплатный тестовый номер уже использован."
            else:
                user["free_number_used"] = True; save_db()
                msg = "🎁 Тестовый номер: +999000000000\n\nЭто демонстрационный номер. Он не принимает реальные SMS."
            await update.message.reply_text(msg, reply_markup=main_keyboard(uid)); return
        if text == "🛒 Магазин":
            if not db["shop_active"]:
                await update.message.reply_text("🏪 Магазин временно закрыт."); return
            rows = [[InlineKeyboardButton(f"{v['name']} — {v['price']} ₽", callback_data=f"buy_product:{k}")] for k,v in db["products"].items() if v.get("active")]
            await update.message.reply_text("🛒 МАГАЗИН STROGRAM\nВыбери товар:", reply_markup=InlineKeyboardMarkup(rows or [[InlineKeyboardButton("Товаров пока нет", callback_data="home")]])); return
        if text == "⭐ Купить звёзды":
            context.user_data["flow"] = {"kind":"stars", "step":"amount"}
            await update.message.reply_text("⭐ Покупка звёзд StroGram\nКурс: 100 звёзд StroGram = 5 настоящих Telegram Stars.\nМинимум — 100, количество должно быть кратно 20.\n\nНапиши количество звёзд StroGram:"); return
        if text == "💰 Мой баланс":
            user=get_user(uid); await update.message.reply_text(f"💰 Внутренний баланс: {user['balance']} ₽\n⭐ Звёзды StroGram: {user['stars']} ⭐"); return
        if text == "👤 Профиль":
            user=get_user(uid); await update.message.reply_text(f"👤 Профиль\nID: {uid}\nБаланс: {user['balance']} ₽\nЗвёзды StroGram: {user['stars']} ⭐\nПредупреждений: {len(user['warnings'])}"); return
        await update.message.reply_text("Поддержка: @Tyrbo_officiall"); return

    admin_buttons = {"🛒 Запросы покупок", "⭐ Покупки звёзд", "📊 Статистика", "📦 Товары", "➕ Создать товар", "✏️ Изменить товар", "🔄 Активность товара", "🗑 Удалить товар", "💰 Начислить баланс", "⚠️ Выдать предупреждение", "🏪 Статус магазина", "👑 Выдать админку", "🚫 Снять админку", "🔐 Управление правами", "👥 Список админов"}
    if text in admin_buttons:
        if not is_admin(uid):
            await update.message.reply_text("⛔ Доступ запрещён.", reply_markup=main_keyboard(uid)); return
        if text == "🛒 Запросы покупок":
            if not can(uid,"requests"): await update.message.reply_text("⛔ Нет доступа."); return
            await update.message.reply_text("Выбери тип заявок:", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🛒 Покупки товаров",callback_data="admin_product_orders")],[InlineKeyboardButton("⭐ Покупки звёзд",callback_data="admin_star_orders")]])); return
        if text == "⭐ Покупки звёзд":
            if not can(uid,"requests"): await update.message.reply_text("⛔ Нет доступа."); return
            await send_orders_reply(update, "star"); return
        if text == "📊 Статистика":
            if not can(uid,"stats"): await update.message.reply_text("⛔ Нет доступа."); return
            await update.message.reply_text(f"📊 СТАТИСТИКА\nПользователей: {len(db['users'])}\nТоваров: {len(db['products'])}\nЗаявок товаров: {len(db['requests'])}\nЗаявок звёзд: {len(db['star_requests'])}"); return
        if text in {"📦 Товары","✏️ Изменить товар","🔄 Активность товара","🗑 Удалить товар"}:
            if not can(uid,"products"): await update.message.reply_text("⛔ Нет доступа."); return
            rows=[]
            for pid,item in db["products"].items():
                rows.append([InlineKeyboardButton(f"{item['name']} ({'вкл' if item.get('active') else 'выкл'})",callback_data=f"edit_product:{pid}")])
            if text == "📦 Товары": rows.append([InlineKeyboardButton("➕ Добавить товар",callback_data="add_product")])
            await update.message.reply_text("📦 Товары:",reply_markup=InlineKeyboardMarkup(rows or [[InlineKeyboardButton("Нет товаров",callback_data="admin")]])); return
        if text == "➕ Создать товар":
            if not can(uid,"products"): await update.message.reply_text("⛔ Нет доступа."); return
            context.user_data["admin_mode"]="add_product_name"; await update.message.reply_text("Напиши название нового товара:"); return
        if text == "💰 Начислить баланс":
            if not can(uid,"balance"): await update.message.reply_text("⛔ Нет доступа."); return
            context.user_data["admin_mode"]="credit"; await update.message.reply_text("Отправь Telegram ID и сумму через пробел:"); return
        if text == "⚠️ Выдать предупреждение":
            if not can(uid,"warnings"): await update.message.reply_text("⛔ Нет доступа."); return
            context.user_data["admin_mode"]="warning"; await update.message.reply_text("Отправь Telegram ID и причину:"); return
        if text == "🏪 Статус магазина":
            if not can(uid,"shop"): await update.message.reply_text("⛔ Нет доступа."); return
            db["shop_active"]=not db["shop_active"]; save_db(); await update.message.reply_text("Магазин " + ("включён" if db["shop_active"] else "выключен") + "."); return
        if text in {"👑 Выдать админку","🚫 Снять админку","🔐 Управление правами","👥 Список админов"}:
            if not is_owner(uid): await update.message.reply_text("⛔ Только владелец."); return
            if text == "👑 Выдать админку": context.user_data["admin_mode"]="grantadmin"; await update.message.reply_text("Отправь Telegram ID нового администратора:"); return
            if text == "🚫 Снять админку": context.user_data["admin_mode"]="revokeadmin"; await update.message.reply_text("Отправь Telegram ID администратора:"); return
            if text == "🔐 Управление правами": context.user_data["admin_mode"]="setrights"; await update.message.reply_text("Формат: ID products,balance,shop,warnings,stats,requests"); return
            names=[f"{aid}: {info.get('permissions',[])}" for aid,info in db["admins"].items()]
            await update.message.reply_text("👥 Администраторы:\n" + ("\n".join(names) if names else "Пока нет дополнительных администраторов.")); return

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
    if not mode:
        return

    uid = update.effective_user.id
    text = update.message.text.strip()

    if mode == "grantadmin":
        if not is_owner(uid): return
        if not text.isdigit():
            await update.message.reply_text("Нужен числовой Telegram ID."); return
        db["admins"][text] = {"permissions": ["requests"]}; save_db()
        await update.message.reply_text("✅ Админка выдана.")
    elif mode == "revokeadmin":
        if not is_owner(uid): return
        if not text.isdigit() or int(text) == OWNER_ID:
            await update.message.reply_text("Укажи ID другого администратора."); return
        db["admins"].pop(text, None); save_db(); await update.message.reply_text("✅ Админка снята.")
    elif mode == "setrights":
        if not is_owner(uid): return
        try:
            target, rights_text = text.split(maxsplit=1); rights=set(rights_text.split(","))
            if target not in db["admins"] or not rights.issubset(PERMISSIONS): raise ValueError
            db["admins"][target]["permissions"] = sorted(rights); save_db()
            await update.message.reply_text("✅ Права обновлены.")
        except Exception:
            await update.message.reply_text("Формат: ID products,balance,shop,warnings,stats,requests"); return
    elif mode == "credit":
        if not can(uid, "balance"):
            return
        try:
            target, amount = text.split()
            target, amount = int(target), int(amount)
            if amount <= 0:
                raise ValueError
            get_user(target)["balance"] += amount
            save_db()
            await update.message.reply_text("✅ Внутренний баланс начислен.")
            await context.bot.send_message(
                target, f"💰 Вам начислено {amount} ₽ внутреннего баланса StroGram."
            )
        except Exception:
            await update.message.reply_text("Формат: TELEGRAM_ID СУММА")
            return

    elif mode == "warning":
        if not can(uid, "warnings"):
            return
        try:
            target, reason = text.split(maxsplit=1)
            if not target.isdigit():
                raise ValueError
            get_user(int(target))["warnings"].append(reason)
            save_db()
            await update.message.reply_text("✅ Предупреждение выдано.")
            await context.bot.send_message(
                int(target), f"⚠️ Вам выдано предупреждение:\n{reason}"
            )
        except Exception:
            await update.message.reply_text("Формат: TELEGRAM_ID ПРИЧИНА")
            return

    elif mode == "add_product_name":
        if not can(uid, "products"):
            return
        context.user_data["new_product_name"] = text
        context.user_data["admin_mode"] = "add_product_price"
        await update.message.reply_text("Теперь отправь цену товара в рублях.")
        return

    elif mode == "add_product_price":
        if not can(uid, "products"):
            return
        try:
            price = int(text)
            if price <= 0:
                raise ValueError
            pid = str(max([int(x) for x in db["products"]] or [0]) + 1)
            db["products"][pid] = {
                "name": context.user_data.pop("new_product_name"),
                "price": price,
                "active": True,
            }
            save_db()
            await update.message.reply_text("✅ Товар добавлен.")
        except Exception:
            await update.message.reply_text("Введи целую положительную цену.")
            return

    elif mode.startswith("rename:"):
        if not can(uid, "products"):
            return
        pid = mode.split(":")[1]
        if pid in db["products"]:
            db["products"][pid]["name"] = text
            save_db()
            await update.message.reply_text("✅ Название изменено.")

    elif mode.startswith("price:"):
        if not can(uid, "products"):
            return
        pid = mode.split(":")[1]
        try:
            price = int(text)
            if price <= 0:
                raise ValueError
            if pid in db["products"]:
                db["products"][pid]["price"] = price
                save_db()
            await update.message.reply_text("✅ Цена изменена.")
        except ValueError:
            await update.message.reply_text("Введи целую положительную цену.")
            return

    context.user_data.pop("admin_mode", None)


# ================= ФОТО =================

async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await receive_photo(update, context)


# ================= CALLBACKS =================

async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    uid = query.from_user.id

    if data == "home":
        await query.message.reply_text("🏠 Главное меню StroGram", reply_markup=main_keyboard(uid))

    elif data == "shop":
        await show_shop(query)

    elif data == "stars_buy":
        await begin_stars(query, context)

    elif data.startswith("buy_product:"):
        await begin_product(query, context, data.split(":")[1])

    elif data == "balance":
        user = get_user(uid)
        await query.edit_message_text(
            f"💰 Внутренний баланс: {user['balance']} ₽\n"
            f"⭐ Звёзды StroGram: {user['stars']} ⭐",
            reply_markup=back_menu()
        )

    elif data == "profile":
        user = get_user(uid)
        await query.edit_message_text(
            f"👤 Профиль StroGram\n\n"
            f"ID: {uid}\n"
            f"Баланс: {user['balance']} ₽\n"
            f"Звёзды StroGram: {user['stars']} ⭐\n"
            f"Предупреждений: {len(user['warnings'])}",
            reply_markup=back_menu()
        )

    elif data == "free":
        user = get_user(uid)
        if user["free_number_used"]:
            await query.edit_message_text(
                "❌ Бесплатный тестовый номер уже использован.",
                reply_markup=back_menu()
            )
        else:
            user["free_number_used"] = True
            save_db()
            await query.edit_message_text(
                "🎁 Тестовый номер: +999000000000\n\n"
                "Это демонстрационный номер. Он не принимает реальные SMS.",
                reply_markup=back_menu()
            )

    elif data == "admin":
        if not is_admin(uid):
            await query.message.reply_text("Доступ запрещён.")
            return
        await query.message.reply_text("👑 АДМИН-ПАНЕЛЬ StroGram", reply_markup=admin_keyboard(uid))

    elif data == "admin_star_orders":
        await list_orders(query, "star")

    elif data == "admin_product_orders":
        await list_orders(query, "product")

    elif data.startswith("open_star:"):
        await open_order(query, "star", data.split(":")[1])

    elif data.startswith("open_product:"):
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
        await manage_products(query)

    elif data == "add_product":
        if not can(uid, "products"):
            await query.message.reply_text("Нет доступа.")
            return
        context.user_data["admin_mode"] = "add_product_name"
        await query.message.reply_text("Напиши название нового товара.")

    elif data.startswith("edit_product:"):
        await edit_product(query, context, data.split(":")[1])

    elif data.startswith("toggle_product:"):
        if not can(uid, "products"):
            return
        pid = data.split(":")[1]
        if pid in db["products"]:
            db["products"][pid]["active"] = not db["products"][pid]["active"]
            save_db()
        await manage_products(query)

    elif data.startswith("rename_product:"):
        if not can(uid, "products"):
            return
        pid = data.split(":")[1]
        context.user_data["admin_mode"] = f"rename:{pid}"
        await query.message.reply_text("Напиши новое название.")

    elif data.startswith("price_product:"):
        if not can(uid, "products"):
            return
        pid = data.split(":")[1]
        context.user_data["admin_mode"] = f"price:{pid}"
        await query.message.reply_text("Напиши новую цену в рублях.")

    elif data.startswith("delete_product:"):
        if not can(uid, "products"):
            return
        pid = data.split(":")[1]
        db["products"].pop(pid, None)
        save_db()
        await manage_products(query)

    elif data == "credit":
        if not can(uid, "balance"):
            await query.message.reply_text("Нет доступа.")
            return
        context.user_data["admin_mode"] = "credit"
        await query.message.reply_text("Отправь Telegram ID и сумму через пробел.")

    elif data == "warning":
        if not can(uid, "warnings"):
            await query.message.reply_text("Нет доступа.")
            return
        context.user_data["admin_mode"] = "warning"
        await query.message.reply_text("Отправь Telegram ID и причину предупреждения.")

    elif data == "toggle_shop":
        if not can(uid, "shop"):
            await query.message.reply_text("Нет доступа.")
            return
        db["shop_active"] = not db["shop_active"]
        save_db()
        await query.edit_message_text(
            "🏪 Магазин теперь " + ("включён." if db["shop_active"] else "выключен."),
            reply_markup=back_menu()
        )

    elif data == "stats":
        if not can(uid, "stats"):
            await query.message.reply_text("Нет доступа.")
            return
        await query.edit_message_text(
            "📊 СТАТИСТИКА\n\n"
            f"Пользователей: {len(db['users'])}\n"
            f"Товаров: {len(db['products'])}\n"
            f"Заявок товаров: {len(db['requests'])}\n"
            f"Заявок звёзд: {len(db['star_requests'])}",
            reply_markup=back_menu()
        )

    elif data == "admins_help":
        if not is_owner(uid):
            await query.message.reply_text("Только владелец.")
            return
        await query.edit_message_text(
            "👥 УПРАВЛЕНИЕ АДМИНИСТРАТОРАМИ\n\n"
            "/grantadmin ID — выдать админку\n"
            "/revokeadmin ID — снять админку\n"
            "/setrights ID products,balance,shop,warnings,stats,requests\n\n"
            "Только владелец может менять права.",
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
