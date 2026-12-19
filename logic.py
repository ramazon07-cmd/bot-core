"""Pure logic (config, validation, formatting). No Telegram imports, so it is testable offline."""
import html
import json
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Tashkent")  # replaced by setup_locale() from config "timezone"
MODES = ("restaurant", "education")
REQUIRED = ("name", "mode", "admin_chat_id", "texts", "items", "address", "hours")
REQUIRED_TEXTS = (
    "welcome", "btn_book", "btn_items", "btn_address", "items_title",
    "ask_name", "bad_name", "ask_phone", "btn_share_phone", "bad_phone",
    "ask_choice", "bad_choice", "ask_when", "bad_when",
    "confirm", "btn_yes", "btn_no", "sent", "cancelled",
    "admin_new", "accepted", "rejected", "reminder",
)
MAX_DAYS_AHEAD = 60


def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    missing = [k for k in REQUIRED if k not in cfg]
    missing += [f"texts.{k}" for k in REQUIRED_TEXTS if k not in cfg.get("texts", {})]
    if missing:
        raise ValueError(f"{path}: yo'q maydonlar: {missing}")
    if cfg.get("lang", "uz") not in LOCALES:
        raise ValueError(f"{path}: lang {tuple(LOCALES)} dan biri bo'lishi kerak")
    ZoneInfo(cfg.get("timezone", "Asia/Tashkent"))  # fails fast on a typo
    if cfg["mode"] not in MODES:
        raise ValueError(f"{path}: mode {MODES} dan biri bo'lishi kerak")
    if not cfg["items"]:
        raise ValueError(f"{path}: items bo'sh")
    cfg["admin_chat_id"] = int(cfg["admin_chat_id"])
    return cfg


def clean_text(text: str | None, limit: int = 60) -> str:
    return " ".join((text or "").split())[:limit]


def normalize_phone(text: str) -> str | None:
    digits = re.sub(r"\D", "", text or "")
    if PHONE_INTL:
        # shortcut: length check only (E.164: 8-15 digits); add per-country rules if a client needs them
        return "+" + digits if 8 <= len(digits) <= 15 else None
    if len(digits) == 9:
        digits = "998" + digits
    if len(digits) != 12 or not digits.startswith("998"):
        return None
    return "+" + digits


def parse_people(text: str) -> int | None:
    t = (text or "").strip()
    return int(t) if t.isdigit() and 1 <= int(t) <= 50 else None


def parse_when(text: str, now: datetime) -> datetime | None:
    """'12.12 19:00' -> nearest future datetime in Tashkent time, max 60 days ahead."""
    m = re.fullmatch(r"\s*(\d{1,2})\.(\d{1,2})\s+(\d{1,2}):(\d{2})\s*", text or "")
    if not m:
        return None
    day, month, hour, minute = map(int, m.groups())
    try:
        when = datetime(now.year, month, day, hour, minute, tzinfo=TZ)
        if when < now:
            when = when.replace(year=now.year + 1)
    except ValueError:
        return None
    if when - now > timedelta(days=MAX_DAYS_AHEAD):
        return None  # past date typed by mistake, or too far ahead
    return when


def format_items(cfg: dict) -> str:
    """HTML list: one line per item, name in bold."""
    lines = [f"<b>{cfg['texts']['items_title']}</b>", ""]
    for it in cfg["items"]:
        price = f" · {it['price']}" if it.get("price") else ""
        lines.append(f"• <b>{html.escape(it['name'])}</b>{price}")
    return "\n".join(lines)


def format_item_card(cfg: dict, i: int) -> str:
    it = cfg["items"][i]
    lines = [f"<b>{html.escape(it['name'])}</b>", ""]
    if it.get("price"):
        lines.append(f"💰 {it['price']}")
    for part in it.get("desc", "").split(" · "):
        if part:
            lines.append(f"▫️ {part}")
    if cfg["texts"].get("card_footer"):
        lines += ["", cfg["texts"]["card_footer"]]
    return "\n".join(lines)


def format_address(cfg: dict) -> str:
    lines = [f"<b>{html.escape(cfg['name'])}</b>", f"📍 {cfg['address']}"]
    if cfg.get("landmark"):
        lines.append(f"🧭 {cfg['landmark']}")
    lines.append(f"🕒 {cfg['hours']}")
    if cfg.get("phone"):
        lines.append(f"📞 {cfg['phone']}")
    return "\n".join(lines)


LOCALES = {
    "uz": {
        "months": ("yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"),
        "weekdays": ("dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba", "yakshanba"),
        "weekdays_short": ("du", "se", "chor", "pay", "ju", "sha", "yak"),
        "date": "{day}-{month} ({weekday})", "time": "soat {hm}",
        "today": "Bugun", "tomorrow": "Ertaga", "in_days": "{n} kundan keyin",
    },
    "en": {
        "months": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
        "weekdays": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
        "weekdays_short": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
        "date": "{weekday}, {month} {day}", "time": "at {hm}",
        "today": "Today", "tomorrow": "Tomorrow", "in_days": "in {n} days",
    },
}
L = LOCALES["uz"]
PHONE_INTL = False


def setup_locale(cfg: dict) -> None:
    """One config per process, so module-level locale/timezone is enough."""
    global TZ, L, PHONE_INTL
    PHONE_INTL = cfg.get("phone_format", "uz") == "intl"
    TZ = ZoneInfo(cfg.get("timezone", "Asia/Tashkent"))
    L = LOCALES[cfg.get("lang", "uz")]


def _date(d, short: bool = False) -> str:
    month = L["months"][d.month - 1]
    wd = L["weekdays_short" if short else "weekdays"][d.weekday()]
    return L["date"].format(day=d.day, month=month[:3] if short else month, weekday=wd)


def human_when(when: datetime, now: datetime) -> str:
    """'Bugun, soat 15:00' / 'Ertaga, 8-dekabr (seshanba), soat 15:00' / '12-dekabr (shanba), soat 15:00, 5 kundan keyin'."""
    date = _date(when)
    time = L["time"].format(hm=f"{when:%H:%M}")
    days = (when.date() - now.date()).days
    if days == 0:
        return f"{L['today']}, {time}"
    if days == 1:
        return f"{L['tomorrow']}, {date}, {time}"
    if days > 1:
        return f"{date}, {time}, " + L["in_days"].format(n=days)
    return f"{date}, {time}"


def format_booking(template: str, b: dict, now: datetime) -> str:
    e = html.escape  # user input goes into HTML messages
    return template.format(name=e(b["name"]), phone=e(b["phone"]), choice=e(b["choice"]), extra=e(b.get("extra", "")), when=human_when(b["when"], now))


def booking_settings(cfg: dict) -> dict:
    b = {"open": "10:00", "close": "22:00", "step_minutes": 60, "days_ahead": 7, "min_lead_minutes": 30}
    b.update(cfg.get("booking", {}))
    return b


def time_slots(day: date, now: datetime, settings: dict) -> list[str]:
    """Slots from open (inclusive) to close (exclusive). shortcut: no past-midnight closing; add when a client needs it."""
    oh, om = map(int, settings["open"].split(":"))
    ch, cm = map(int, settings["close"].split(":"))
    t = datetime(day.year, day.month, day.day, oh, om, tzinfo=TZ)
    end = datetime(day.year, day.month, day.day, ch, cm, tzinfo=TZ)
    earliest = now + timedelta(minutes=settings["min_lead_minutes"])
    slots = []
    while t < end:
        if t >= earliest:
            slots.append(f"{t:%H:%M}")
        t += timedelta(minutes=settings["step_minutes"])
    return slots


def day_options(now: datetime, settings: dict) -> list[tuple[str, str]]:
    """[(button label, 'YYYY-MM-DD')], skipping days with no free slot left (e.g. today after closing)."""
    out = []
    for i in range(settings["days_ahead"]):
        d = (now + timedelta(days=i)).date()
        if d.weekday() in settings.get("closed_weekdays", []) or not time_slots(d, now, settings):
            continue
        label = _date(d, short=True)
        if i == 0:
            label = f"{L['today']}, {label}"
        elif i == 1:
            label = f"{L['tomorrow']}, {label}"
        out.append((label, d.isoformat()))
    return out


def slot_datetime(day_iso: str, hhmm: str, now: datetime, settings: dict) -> datetime | None:
    """Validate a (day, time) pair coming from a button: only offered values are accepted."""
    if day_iso not in {d for _, d in day_options(now, settings)}:
        return None
    day = date.fromisoformat(day_iso)
    if hhmm not in time_slots(day, now, settings):
        return None
    h, m = map(int, hhmm.split(":"))
    return datetime(day.year, day.month, day.day, h, m, tzinfo=TZ)


def is_open(when: datetime, now: datetime, settings: dict) -> bool:
    """Typed dates must respect the same rules as buttons: open day, opening hours, lead time, days_ahead."""
    if when.date().isoformat() not in {d for _, d in day_options(now, settings)}:
        return False
    return settings["open"] <= f"{when:%H:%M}" < settings["close"] and when >= now + timedelta(minutes=settings["min_lead_minutes"])


def reminder_due(when: datetime, now: datetime, hours: float) -> bool:
    return when - timedelta(hours=hours) <= now < when
