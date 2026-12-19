"""Booking / registration bot for restaurants and learning centres. One code, one config per client.

Run:  BOT_CONFIG=configs/restaurant.json python3 bot.py   (token in .env, variable named by config "token_env")
On Render (RENDER_EXTERNAL_URL is set) the bot serves a webhook instead of polling.
"""
import asyncio
import hashlib
import html
import logging
import os
import sqlite3
from datetime import datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove,
)
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

import logic

HERE = os.path.dirname(os.path.abspath(__file__))


def load_dotenv(path: str) -> None:
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        key, sep, value = line.strip().partition("=")
        if sep and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip())


load_dotenv(os.path.join(HERE, ".env"))
CFG = logic.load_config(os.environ.get("BOT_CONFIG", os.path.join(HERE, "configs/restaurant.json")))
T = CFG["texts"]
logic.setup_locale(CFG)
ADMIN = int(os.environ.get("ADMIN_CHAT_ID") or CFG["admin_chat_id"])  # env wins, so a deploy needs no config edit
MAX_PENDING = 3
SLOTS = logic.booking_settings(CFG)

CONFIG_STEM = os.path.splitext(os.path.basename(os.environ.get("BOT_CONFIG", "restaurant")))[0]
# shortcut: Render's free disk is wiped on every sleep/restart, fine for a demo;
# move storage to Turso (see rbis-peermentoring-bot/db.py) before a paying client goes live.
db = sqlite3.connect(os.environ.get("BOT_DB", os.path.join(HERE, f"bookings-{CONFIG_STEM}.db")))
db.execute(
    "CREATE TABLE IF NOT EXISTS bookings (id INTEGER PRIMARY KEY, user_id INTEGER, name TEXT, phone TEXT,"
    " choice TEXT, when_iso TEXT, status TEXT DEFAULT 'new', reminded INTEGER DEFAULT 0, extra TEXT DEFAULT '')"
)
if "extra" not in [c[1] for c in db.execute("PRAGMA table_info(bookings)")]:  # migrate older DBs
    db.execute("ALTER TABLE bookings ADD COLUMN extra TEXT DEFAULT ''")
db.commit()
router = Router()


class Book(StatesGroup):
    name = State()
    extra = State()
    phone = State()
    choice = State()
    when = State()
    confirm = State()


def main_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=T["btn_book"])],
                  [KeyboardButton(text=T["btn_items"]), KeyboardButton(text=T["btn_address"])]],
        resize_keyboard=True,
    )


def inline(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=d) for t, d in r] for r in rows])


# ---------- menu ----------
@router.message(CommandStart())
async def start(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer(T["welcome"].format(name=CFG["name"]), reply_markup=main_kb())


@router.message(Command("id"))
async def chat_id(msg: Message):
    await msg.answer(f"chat_id: {msg.chat.id}")


@router.message(Command("cancel"))
async def cancel(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer(T["cancelled"], reply_markup=main_kb())


def items_kb() -> InlineKeyboardMarkup | None:
    if CFG["mode"] != "education":
        return None
    return inline([[(f"📘 {it['name']}", f"ci:{i}")] for i, it in enumerate(CFG["items"])])


def item_index(data: str, prefix: str) -> int | None:
    raw = data[len(prefix):]
    return int(raw) if raw.isdigit() and int(raw) < len(CFG["items"]) else None


@router.message(F.text == T["btn_items"])
async def items(msg: Message):
    text = logic.format_items(CFG)
    if CFG["mode"] == "education":
        text += "\n\n" + T.get("items_hint", "Batafsil ko'rish uchun kursni tanlang 👇")
    await msg.answer(text, reply_markup=items_kb())


@router.callback_query(F.data.startswith("ci:"))
async def item_card(cb: CallbackQuery):
    i = item_index(cb.data, "ci:")
    if i is None:
        return await cb.answer()
    kb = inline([[(T["btn_book"], f"cb:{i}")], [(T.get("btn_all_items", "⬅️ Barcha kurslar"), "cl")]])
    await cb.message.edit_text(logic.format_item_card(CFG, i), reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data == "cl")
async def item_list(cb: CallbackQuery):
    await cb.message.edit_text(logic.format_items(CFG) + "\n\n" + T.get("items_hint", ""), reply_markup=items_kb())
    await cb.answer()


@router.callback_query(F.data.startswith("cb:"))
async def book_item(cb: CallbackQuery, state: FSMContext):
    """Sign up straight from a course card: the course is already chosen."""
    i = item_index(cb.data, "cb:")
    if i is None:
        return await cb.answer()
    await start_booking(cb.message, state, choice=CFG["items"][i]["name"])
    await cb.answer()


@router.message(F.text == T["btn_address"])
async def address(msg: Message):
    if CFG.get("location"):
        lat, lon = CFG["location"]
        await msg.answer_venue(latitude=lat, longitude=lon, title=CFG["name"], address=CFG["address"])
    await msg.answer(logic.format_address(CFG), reply_markup=main_kb())


# ---------- booking flow ----------
@router.message(F.text == T["btn_book"])
async def book(msg: Message, state: FSMContext):
    await start_booking(msg, state)


async def start_booking(msg: Message, state: FSMContext, choice: str | None = None):
    await state.clear()
    if choice:
        await state.update_data(choice=choice)
    await state.set_state(Book.name)
    intro = T.get("book_intro", "")
    if choice and T.get("book_intro_choice"):
        intro = T["book_intro_choice"].format(choice=html.escape(choice))
    await msg.answer(f"{intro}\n\n{T['ask_name']}".strip(), reply_markup=ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="/cancel")]], resize_keyboard=True))


@router.message(Book.name)
async def got_name(msg: Message, state: FSMContext):
    name = logic.clean_text(msg.text)
    if len(name) < 2:
        return await msg.answer(T["bad_name"])
    await state.update_data(name=name)
    if T.get("ask_extra"):  # e.g. learning centre: age or grade
        await state.set_state(Book.extra)
        opts = CFG.get("extra_options", [])
        kb = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=o) for o in opts[i:i + 2]] for i in range(0, len(opts), 2)], resize_keyboard=True, one_time_keyboard=True) if opts else None
        return await msg.answer(T["ask_extra"], reply_markup=kb)
    await ask_phone(msg, state)


@router.message(Book.extra)
async def got_extra(msg: Message, state: FSMContext):
    extra = logic.clean_text(msg.text, 40)
    if len(extra) < 1:
        return await msg.answer(T["ask_extra"])
    await state.update_data(extra=extra)
    await ask_phone(msg, state)


async def ask_phone(msg: Message, state: FSMContext):
    await state.set_state(Book.phone)
    kb = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=T["btn_share_phone"], request_contact=True)]], resize_keyboard=True, one_time_keyboard=True)
    await msg.answer(T["ask_phone"], reply_markup=kb)


@router.message(Book.phone)
async def got_phone(msg: Message, state: FSMContext):
    phone = logic.normalize_phone(msg.contact.phone_number if msg.contact else msg.text)
    if not phone:
        return await msg.answer(T["bad_phone"])
    await state.update_data(phone=phone)
    if CFG["mode"] == "education" and (await state.get_data()).get("choice"):  # chosen on a course card
        await state.set_state(Book.when)
        await msg.answer(T.get("phone_ok", "✅"), reply_markup=ReplyKeyboardRemove())
        return await msg.answer(T["ask_when"], reply_markup=days_kb())
    await state.set_state(Book.choice)
    if CFG["mode"] == "education":
        rows = [[(it["name"], f"c:{i}")] for i, it in enumerate(CFG["items"])]
        await msg.answer(T["ask_choice"], reply_markup=inline(rows))
    else:
        await msg.answer(T["ask_choice"], reply_markup=ReplyKeyboardRemove())


@router.message(Book.choice)
async def got_people(msg: Message, state: FSMContext):
    people = logic.parse_people(msg.text) if CFG["mode"] == "restaurant" else None
    if people is None:
        return await msg.answer(T["bad_choice"])
    await state.update_data(choice=f"{people} {T.get('people_suffix', 'kishi')}")
    await state.set_state(Book.when)
    await msg.answer(T["ask_when"], reply_markup=days_kb())


@router.callback_query(Book.choice, F.data.startswith("c:"))
async def got_course(cb: CallbackQuery, state: FSMContext):
    i = int(cb.data[2:]) if cb.data[2:].isdigit() else -1
    if not 0 <= i < len(CFG["items"]):
        return await cb.answer()
    await state.update_data(choice=CFG["items"][i]["name"])
    await state.set_state(Book.when)
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.message.answer(T["ask_when"], reply_markup=days_kb())
    await cb.answer()


def days_kb() -> InlineKeyboardMarkup:
    days = logic.day_options(datetime.now(logic.TZ), SLOTS)
    return inline([[(label, f"d:{iso}") for label, iso in days[i:i + 2]] for i in range(0, len(days), 2)])


@router.callback_query(Book.when, F.data == "d:back")
async def back_to_days(cb: CallbackQuery):
    await cb.message.edit_text(T["ask_when"], reply_markup=days_kb())
    await cb.answer()


@router.callback_query(Book.when, F.data.startswith("d:"))
async def got_day(cb: CallbackQuery, state: FSMContext):
    day_iso = cb.data[2:]
    now = datetime.now(logic.TZ)
    if day_iso not in {d for _, d in logic.day_options(now, SLOTS)}:
        await cb.message.edit_text(T["ask_when"], reply_markup=days_kb())
        return await cb.answer()
    await state.update_data(day=day_iso)
    slots = logic.time_slots(datetime.fromisoformat(day_iso).date(), now, SLOTS)
    rows = [[(t, f"t:{t}") for t in slots[i:i + 4]] for i in range(0, len(slots), 4)]
    rows.append([(T.get("btn_back", "⬅️ Boshqa kun"), "d:back")])
    label = logic.human_when(datetime.fromisoformat(day_iso).replace(tzinfo=logic.TZ), now).rsplit(", " + logic.L["time"].split("{")[0], 1)[0]
    await cb.message.edit_text(f"{label}\n{T.get('ask_time', 'Soatni tanlang:')}", reply_markup=inline(rows))
    await cb.answer()


@router.callback_query(Book.when, F.data.startswith("t:"))
async def got_time(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    when = logic.slot_datetime(data.get("day", ""), cb.data[2:], datetime.now(logic.TZ), SLOTS)
    if not when:  # slot expired while the user was choosing
        await cb.message.edit_text(T["ask_when"], reply_markup=days_kb())
        return await cb.answer(T.get("slot_gone", "Bu vaqt endi mavjud emas, boshqasini tanlang"), show_alert=True)
    await cb.message.edit_reply_markup(reply_markup=None)
    await ask_confirm(cb.message, state, when)
    await cb.answer()


@router.message(Book.when)
async def got_when(msg: Message, state: FSMContext):
    """Typed date still works: '12.12 19:00'."""
    now = datetime.now(logic.TZ)
    when = logic.parse_when(msg.text, now)
    if not when or not logic.is_open(when, now, SLOTS):
        return await msg.answer(T["bad_when"], reply_markup=days_kb())
    await ask_confirm(msg, state, when)


async def ask_confirm(msg: Message, state: FSMContext, when: datetime):
    await state.update_data(when=when.isoformat())
    await state.set_state(Book.confirm)
    b = await state.get_data()
    b["when"] = when
    await msg.answer(logic.format_booking(T["confirm"], b, datetime.now(logic.TZ)), reply_markup=inline([[(T["btn_yes"], "yes"), (T["btn_no"], "no")]]))


@router.callback_query(Book.confirm, F.data.in_({"yes", "no"}))
async def confirm(cb: CallbackQuery, state: FSMContext, bot: Bot):
    b = await state.get_data()
    await state.clear()
    await cb.message.edit_reply_markup(reply_markup=None)
    if cb.data == "no":
        await cb.message.answer(T["cancelled"], reply_markup=main_kb())
        return await cb.answer()
    pending = db.execute("SELECT COUNT(*) FROM bookings WHERE user_id=? AND status='new'", (cb.from_user.id,)).fetchone()[0]
    if pending >= MAX_PENDING:  # spam guard: admin chat must not be flooded by one user
        await cb.message.answer(T.get("too_many", "Sizda hali ko'rib chiqilmagan arizalar bor. Administrator javobini kuting."), reply_markup=main_kb())
        return await cb.answer()
    cur = db.execute(
        "INSERT INTO bookings (user_id, name, phone, choice, when_iso, extra) VALUES (?,?,?,?,?,?)",
        (cb.from_user.id, b["name"], b["phone"], b["choice"], b["when"], b.get("extra", "")),
    )
    db.commit()
    bid = cur.lastrowid
    b["when"] = datetime.fromisoformat(b["when"])
    text = f"#{bid}\n" + logic.format_booking(T["admin_new"], b, datetime.now(logic.TZ))
    try:
        await bot.send_message(ADMIN, text, reply_markup=inline([[(T.get("btn_admin_ok", "✅ Tasdiqlash"), f"a:{bid}:accepted"), (T.get("btn_admin_other", "🔁 Boshqa vaqt"), f"a:{bid}:rejected")]]))
    except TelegramAPIError:
        # never tell the guest "sent" when the admin did not get it
        logging.exception("admin_chat_id=%s ga yuborib bo'lmadi: config'ni tekshiring", ADMIN)
        db.execute("UPDATE bookings SET status='failed' WHERE id=?", (bid,))
        db.commit()
        await cb.message.answer(T.get("send_failed", "Kechirasiz, texnik xatolik. Iltimos, qo'ng'iroq qiling:") + f"\n{CFG.get('phone', '')}", reply_markup=main_kb())
        return await cb.answer()
    await cb.message.answer(T["sent"], reply_markup=main_kb())
    await cb.answer()


# ---------- admin ----------
@router.callback_query(F.data.startswith("a:"))
async def admin_decision(cb: CallbackQuery, bot: Bot):
    if cb.message.chat.id != ADMIN:  # only the admin chat may accept/reject
        return await cb.answer()
    _, bid, status = cb.data.split(":")
    if status not in ("accepted", "rejected"):
        return await cb.answer()
    row = db.execute("SELECT user_id, choice, when_iso FROM bookings WHERE id=? AND status='new'", (int(bid),)).fetchone()
    if not row:
        return await cb.answer(T.get("admin_already", "Allaqachon ko'rib chiqilgan"))
    when_dt = datetime.fromisoformat(row[2])
    # booking already inside the reminder window: the acceptance message is the reminder
    reminded = int(logic.reminder_due(when_dt, datetime.now(logic.TZ), CFG.get("reminder_hours", 2)))
    db.execute("UPDATE bookings SET status=?, reminded=? WHERE id=?", (status, reminded, int(bid)))
    db.commit()
    user_id, choice, when_iso = row
    when = logic.human_when(datetime.fromisoformat(when_iso), datetime.now(logic.TZ))
    # the guest answers inside the bot: cancel an accepted booking, or pick a new time after a refusal
    kb = (inline([[(T.get("btn_user_cancel", "❌ Bekor qilish"), f"uc:{bid}")]]) if status == "accepted"
          else inline([[(T.get("btn_rebook", "📅 Boshqa vaqt tanlash"), f"rb:{bid}")]]))
    try:
        await bot.send_message(user_id, T[status].format(when=when, choice=html.escape(choice), name=CFG["name"]), reply_markup=kb)
    except TelegramAPIError:
        logging.warning("mijoz %s ga xabar yetmadi (botni bloklagan bo'lishi mumkin)", user_id)
    mark = T.get("admin_mark_accepted", "✅ Tasdiqlandi") if status == "accepted" else T.get("admin_mark_rejected", "🔁 Mijozdan boshqa vaqt so'raldi")
    await cb.message.edit_text(f"{cb.message.html_text}\n\n{mark}")
    await cb.answer()


def own_booking(cb: CallbackQuery, prefix: str, statuses: tuple[str, ...]):
    """Booking row for a guest button, only if it belongs to the person who pressed it."""
    raw = cb.data[len(prefix):]
    if not raw.isdigit():
        return None
    row = db.execute("SELECT id, user_id, name, phone, choice, extra, when_iso, status FROM bookings WHERE id=?", (int(raw),)).fetchone()
    if not row or row[1] != cb.from_user.id or row[7] not in statuses:
        return None
    return row


@router.callback_query(F.data.startswith("rb:"))
async def rebook(cb: CallbackQuery, state: FSMContext):
    row = own_booking(cb, "rb:", ("rejected",))
    if not row:
        return await cb.answer(T.get("btn_expired", "Bu tugma endi amal qilmaydi"))
    bid, _, name, phone, choice, extra, _, _ = row
    db.execute("UPDATE bookings SET status='rebooked' WHERE id=?", (bid,))  # one new request per refusal
    db.commit()
    await state.clear()
    await state.update_data(name=name, phone=phone, choice=choice, extra=extra or "")
    await state.set_state(Book.when)
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.message.answer(T["ask_when"], reply_markup=days_kb())
    await cb.answer()


@router.callback_query(F.data.startswith("uc:"))
async def user_cancel(cb: CallbackQuery, bot: Bot):
    row = own_booking(cb, "uc:", ("new", "accepted"))
    if not row:
        return await cb.answer(T.get("btn_expired", "Bu tugma endi amal qilmaydi"))
    bid, _, name, phone, choice, _, when_iso, _ = row
    db.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (bid,))
    db.commit()
    when = logic.human_when(datetime.fromisoformat(when_iso), datetime.now(logic.TZ))
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.message.answer(T.get("user_cancelled", "Bekor qilindi. Boshqa vaqtga yozilish uchun pastdagi tugmani bosing."), reply_markup=main_kb())
    try:
        await bot.send_message(ADMIN, f"🚫 <b>#{bid}</b> " + T.get("admin_guest_cancelled", "<b>bekor qilindi</b> (mijoz o'zi)") + "\n"
                               f"👤 {html.escape(name)}\n📱 {html.escape(phone)}\n📚 {html.escape(choice)}\n🕒 {when}")
    except TelegramAPIError:
        logging.warning("bekor qilish haqida adminga xabar yetmadi")
    await cb.answer()


# ---------- reminders ----------
async def reminders(bot: Bot):
    while True:
        now = datetime.now(logic.TZ)
        rows = db.execute("SELECT id, user_id, choice, when_iso FROM bookings WHERE status='accepted' AND reminded=0").fetchall()
        for bid, user_id, choice, when_iso in rows:
            when = datetime.fromisoformat(when_iso)
            if not logic.reminder_due(when, now, CFG.get("reminder_hours", 2)):
                continue
            try:
                await bot.send_message(user_id, T["reminder"].format(when=logic.human_when(when, now), choice=html.escape(choice), name=CFG["name"]),
                                       reply_markup=inline([[(T.get("btn_user_cancel", "❌ Bekor qilish"), f"uc:{bid}")]]))
            except TelegramAPIError:
                logging.warning("eslatma %s ga yetmadi", user_id)
            db.execute("UPDATE bookings SET reminded=1 WHERE id=?", (bid,))
            db.commit()
        await asyncio.sleep(60)


_background: set[asyncio.Task] = set()  # keeps the reminder task referenced


async def start_reminders(bot: Bot):
    task = asyncio.create_task(reminders(bot))
    _background.add(task)
    task.add_done_callback(_background.discard)


def create_app(dp: Dispatcher, bot: Bot, site_url: str) -> web.Application:
    """Webhook for Render. Path and secret come from the token, so there is nothing extra to configure."""
    secret = hashlib.sha256(f"webhook:{bot.token}".encode()).hexdigest()
    path = f"/tg/{secret[:32]}"

    async def healthz(_: web.Request) -> web.Response:
        return web.Response(text="ok")

    async def set_webhook(bot: Bot):
        await bot.set_webhook(site_url + path, secret_token=secret, allowed_updates=dp.resolve_used_update_types())

    dp.startup.register(set_webhook)
    app = web.Application()
    app.router.add_get("/healthz", healthz)
    SimpleRequestHandler(dp, bot, secret_token=secret).register(app, path=path)
    setup_application(app, dp, bot=bot)
    return app


async def poll(dp: Dispatcher, bot: Bot):
    await bot.delete_webhook()  # Telegram refuses polling while a webhook is set
    await dp.start_polling(bot)


def main():
    logging.basicConfig(level=logging.INFO)
    token_env = CFG.get("token_env", "BOT_TOKEN")
    token = os.environ.get(token_env)
    if not token:
        raise SystemExit(f"{token_env} topilmadi: bot-core/.env fayliga {token_env}=... deb yozing")
    if ADMIN == 0:
        logging.warning("admin_chat_id hali 0: botga /id yozing va chiqqan raqamni config'ga yoki ADMIN_CHAT_ID ga qo'ying")
    bot = Bot(token, parse_mode="HTML")
    dp = Dispatcher()
    dp.include_router(router)
    dp.startup.register(start_reminders)
    site_url = os.environ.get("RENDER_EXTERNAL_URL")  # set by Render itself
    if site_url:
        web.run_app(create_app(dp, bot, site_url), port=int(os.environ.get("PORT", "10000")))
    else:
        asyncio.run(poll(dp, bot))


if __name__ == "__main__":
    main()
