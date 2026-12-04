# «Космическая шахта» — бот для приёма оплаты Telegram Stars
# Сама игра лежит на GitHub Pages (файл index.html), а этот бот:
#   1) один раз создаёт ссылки на оплату и сохраняет их в файл links.js
#   2) показывает кнопку «Играть»
#   3) принимает оплату звёздами (пока бот запущен — магазин открыт)
#   4) считает игроков (/stats) и выдаёт подарки за приглашённых друзей
#
# Чтобы видеть статистику: после запуска первым напиши боту /owner (это закрепит тебя как владельца).
#
# Запуск:  BOT_TOKEN="токен" WEBAPP_URL="https://имя.github.io/space-mine/" python3 bot.py
#
# Хочешь поменять цены? Измени PACKS ниже, удали файл links.js,
# запусти бота заново и загрузи новый links.js на GitHub.

import asyncio
import csv
import json
import os
import secrets
import time
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    MenuButtonWebApp,
    Message,
    PreCheckoutQuery,
    WebAppInfo,
)

TOKEN = os.getenv("BOT_TOKEN") or "ВСТАВЬ_СЮДА_ТОКЕН_ОТ_BOTFATHER"
WEBAPP_URL = os.getenv("WEBAPP_URL") or "https://ИМЯ.github.io/space-mine/"

HERE = Path(__file__).parent
LINKS_FILE = HERE / "links.js"
PURCHASES_FILE = HERE / "purchases.csv"
USERS_FILE = HERE / "users.csv"
OWNER_FILE = HERE / "owner.txt"
BOT_NAME = ""          # имя бота, узнаём при запуске

# ====== НАБОРЫ ЗВЁЗДНОЙ ПЫЛИ ЗА TELEGRAM STARS ======
PACKS = {
    "p15":  {"name": "Горсть пыли",  "emoji": "✨", "stars": 15,  "dust": 100},
    "p25":  {"name": "Мешочек пыли", "emoji": "👝", "stars": 25,  "dust": 180},
    "p50":  {"name": "Сундук пыли",  "emoji": "🧰", "stars": 50,  "dust": 400},
    "p100": {"name": "Ящик пыли",    "emoji": "📦", "stars": 100, "dust": 900},
    "p250": {"name": "Склад пыли",   "emoji": "🏦", "stars": 250, "dust": 2500},
}

bot = Bot(TOKEN)
dp = Dispatcher()


async def make_links():
    """Создаёт постоянные ссылки на оплату и записывает их в links.js."""
    packs = []
    for pid, p in PACKS.items():
        link = await bot.create_invoice_link(
            title=f"{p['emoji']} {p['name']}",
            description=f"{p['dust']} ✨ звёздной пыли для Космической шахты",
            payload=pid,
            currency="XTR",                      # XTR = Telegram Stars
            prices=[LabeledPrice(label=p["name"], amount=p["stars"])],
            provider_token="",
        )
        packs.append({"id": pid, **p, "link": link})
    LINKS_FILE.write_text(
        "// Создано ботом автоматически. Загрузи этот файл на GitHub рядом с index.html\n"
        "window.PACKS = " + json.dumps(packs, ensure_ascii=False, indent=1) + ";\n",
        encoding="utf-8",
    )


def app_url(**params) -> str:
    """Адрес игры + параметры (имя бота, подарок)."""
    params = {"bot": BOT_NAME, **params}
    query = "&".join(f"{k}={v}" for k, v in params.items() if v)
    return WEBAPP_URL + ("&" if "?" in WEBAPP_URL else "?") + query if query else WEBAPP_URL


def play_kb(text="🪐 Играть", **params):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=text, web_app=WebAppInfo(url=app_url(**params)))
    ]])


# ====== ИГРОКИ ======
def load_users() -> dict:
    users = {}
    if USERS_FILE.exists():
        with USERS_FILE.open(newline="", encoding="utf-8") as f:
            for row in csv.reader(f):
                if row and row[0].isdigit():
                    users[int(row[0])] = {"date": row[2] if len(row) > 2 else "", "ref": row[3] if len(row) > 3 else ""}
    return users


USERS = load_users()


def add_user(uid: int, username: str, ref: str):
    new_file = not USERS_FILE.exists()
    date = time.strftime("%Y-%m-%d")
    with USERS_FILE.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["user_id", "username", "дата", "кто позвал"])
        w.writerow([uid, safe_cell(username), date, ref])
    USERS[uid] = {"date": date, "ref": ref}


def gift_code(kind: str) -> str:          # i — тому, кто позвал; w — новичку
    return kind + secrets.token_hex(4)


@dp.message(CommandStart())
async def start(msg: Message, command: CommandObject):
    uid = msg.from_user.id
    if uid not in USERS:
        ref = ""
        arg = command.args or ""
        if arg.startswith("ref_") and arg[4:].isdigit():
            inviter = int(arg[4:])
            if inviter != uid:
                ref = str(inviter)
        add_user(uid, msg.from_user.username or "", ref)
        if ref:
            await msg.answer("🎉 Тебя позвал друг! Держи подарок новичку: +25 ✨",
                             reply_markup=play_kb("🎁 Забрать подарок", gift=gift_code("w")))
            try:
                await bot.send_message(int(ref), "👥 По твоей ссылке пришёл друг! Держи +50 ✨",
                                       reply_markup=play_kb("🎁 Забрать +50 ✨", gift=gift_code("i")))
            except Exception:
                pass  # тот, кто позвал, мог заблокировать бота
    await msg.answer(
        "🪐 <b>Космическая шахта</b>\n\nКопай кристаллы, строй дронов и собирай "
        "редкие астероиды! Заходи каждый день за бесплатным бонусом 🎁",
        reply_markup=play_kb(), parse_mode="HTML",
    )


@dp.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    good = q.invoice_payload in PACKS
    await q.answer(ok=good, error_message=None if good else "Набор не найден")


def safe_cell(value) -> str:
    """Защита от CSV-инъекции: текст, начинающийся с = + - @ (или табуляции/переноса),
    Excel может принять за формулу. Ставим впереди апостроф, и это просто текст."""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r", "\n"):
        text = "'" + text
    return text


def load_seen_charges() -> set:
    """Номера уже записанных платежей, чтобы не записать один и тот же дважды."""
    if not PURCHASES_FILE.exists():
        return set()
    with PURCHASES_FILE.open(newline="", encoding="utf-8") as f:
        return {row[-1] for row in csv.reader(f) if row}


SEEN_CHARGES = load_seen_charges()


@dp.message(F.successful_payment)
async def paid(msg: Message):
    pay = msg.successful_payment
    charge_id = pay.telegram_payment_charge_id
    if charge_id in SEEN_CHARGES:        # повторная доставка того же платежа — игнорируем
        return
    SEEN_CHARGES.add(charge_id)
    pack = PACKS.get(pay.invoice_payload, {"name": pay.invoice_payload, "dust": "?"})
    # записываем покупку — пригодится, если кто-то напишет в поддержку
    new_file = not PURCHASES_FILE.exists()
    with PURCHASES_FILE.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["время", "user_id", "username", "набор", "звёзды", "charge_id"])
        w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), msg.from_user.id,
                    safe_cell(msg.from_user.username or ""), safe_cell(pay.invoice_payload),
                    pay.total_amount, charge_id])
    print(f"⭐ Покупка: {pack['name']} за {pay.total_amount} звёзд от {msg.from_user.id}")
    await msg.answer(
        f"Спасибо за поддержку! 🎉\n{pack['dust']} ✨ звёздной пыли уже в игре.\n\n"
        "Если пыль не появилась — напиши /paysupport",
        reply_markup=play_kb(),
    )


def get_owner() -> int:
    try:
        return int(OWNER_FILE.read_text().strip())
    except Exception:
        return 0


@dp.message(Command("owner"))
async def owner(msg: Message):
    if get_owner() and get_owner() != msg.from_user.id:
        return  # владелец уже назначен — молчим
    OWNER_FILE.write_text(str(msg.from_user.id))
    await msg.answer("👑 Ты владелец бота. Теперь пиши /stats, чтобы смотреть статистику.")


@dp.message(Command("stats"))
async def stats(msg: Message):
    if msg.from_user.id != get_owner():
        return  # для остальных команды как будто нет
    today = time.strftime("%Y-%m-%d")
    week = {time.strftime("%Y-%m-%d", time.localtime(time.time() - d * 86400)) for d in range(7)}
    total = len(USERS)
    new_today = sum(1 for u in USERS.values() if u["date"] == today)
    new_week = sum(1 for u in USERS.values() if u["date"] in week)
    by_friends = sum(1 for u in USERS.values() if u["ref"])
    buys, stars, buys_today = 0, 0, 0
    if PURCHASES_FILE.exists():
        with PURCHASES_FILE.open(newline="", encoding="utf-8") as f:
            for row in list(csv.reader(f))[1:]:
                if len(row) >= 5 and row[4].isdigit():
                    buys += 1
                    stars += int(row[4])
                    buys_today += row[0].startswith(today)
    await msg.answer(
        "📊 <b>Статистика</b>\n\n"
        f"👥 Всего игроков: <b>{total}</b>\n"
        f"🆕 Новых сегодня: <b>{new_today}</b>\n"
        f"📅 Новых за 7 дней: <b>{new_week}</b>\n"
        f"🤝 Пришли от друзей: <b>{by_friends}</b>\n\n"
        f"⭐ Покупок всего: <b>{buys}</b> на <b>{stars}</b> звёзд\n"
        f"⭐ Покупок сегодня: <b>{buys_today}</b>",
        parse_mode="HTML",
    )


@dp.message(Command("paysupport"))
async def paysupport(msg: Message):
    # Telegram требует от ботов с оплатой команду поддержки
    await msg.answer("Проблема с покупкой? Опиши, что случилось, и мы разберёмся.")


async def main():
    global BOT_NAME
    BOT_NAME = (await bot.get_me()).username
    if not LINKS_FILE.exists():
        await make_links()
        print("\n✅ Создан файл links.js — загрузи его на GitHub рядом с index.html!\n")
    await bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(text="Играть", web_app=WebAppInfo(url=app_url()))
    )
    print("🤖 Бот запущен. Пока это окно открыто — магазин работает.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
