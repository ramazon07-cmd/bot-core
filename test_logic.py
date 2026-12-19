"""Offline self-check: python3 test_logic.py"""
import glob
from datetime import datetime

import logic

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=logic.TZ)

assert logic.normalize_phone("+998 90 123 45 67") == "+998901234567"
assert logic.normalize_phone("90 123-45-67") == "+998901234567"
assert logic.normalize_phone("12345") is None
assert logic.normalize_phone("+7 900 123 45 67") is None

assert logic.parse_people("4") == 4
assert logic.parse_people("0") is None and logic.parse_people("abc") is None and logic.parse_people("51") is None

assert logic.parse_when("12.12 19:00", NOW) == datetime(2026, 12, 12, 19, 0, tzinfo=logic.TZ)
assert logic.parse_when("05.01 10:30", NOW).year == 2027          # new year rolls over
assert logic.parse_when("01.12 10:00", NOW) is None               # past date
assert logic.parse_when("31.02 10:00", NOW) is None               # impossible date
assert logic.parse_when("tomorrow", NOW) is None

when = datetime(2026, 12, 7, 15, 0, tzinfo=logic.TZ)
assert logic.reminder_due(when, NOW, 3) and not logic.reminder_due(when, NOW, 2)
assert not logic.reminder_due(when, when, 3)                       # already started

assert logic.human_when(when, NOW) == "Bugun, soat 15:00"
assert logic.human_when(datetime(2026, 12, 8, 9, 5, tzinfo=logic.TZ), NOW) == "Ertaga, 8-dekabr (seshanba), soat 09:05"
assert logic.human_when(datetime(2026, 12, 12, 15, 0, tzinfo=logic.TZ), NOW) == "12-dekabr (shanba), soat 15:00, 5 kundan keyin"
assert logic.human_when(datetime(2027, 1, 1, 10, 0, tzinfo=logic.TZ), NOW).startswith("1-yanvar (juma)")

S = {"open": "10:00", "close": "22:00", "step_minutes": 60, "days_ahead": 7, "min_lead_minutes": 30}
assert logic.time_slots(NOW.date(), NOW, S)[0] == "13:00"            # 12:00 now + 30 min lead
assert logic.time_slots(NOW.date(), NOW, S)[-1] == "21:00"
late = datetime(2026, 12, 7, 21, 45, tzinfo=logic.TZ)
days = logic.day_options(late, S)
assert days[0][0].startswith("Ertaga") and len(days) == 6             # today has no slots left
assert logic.day_options(NOW, S)[0][0] == "Bugun, 7-dek (du)"
assert logic.slot_datetime("2026-12-08", "19:00", NOW, S) == datetime(2026, 12, 8, 19, 0, tzinfo=logic.TZ)
assert logic.slot_datetime("2026-12-08", "19:30", NOW, S) is None     # not an offered slot
assert logic.slot_datetime("2026-12-20", "19:00", NOW, S) is None     # beyond days_ahead
assert logic.slot_datetime("2026-12-07", "11:00", NOW, S) is None     # already past
assert logic.slot_datetime("garbage", "19:00", NOW, S) is None

SC = dict(S, closed_weekdays=[6])
assert all(not label.endswith("(yak)") for label, _ in logic.day_options(NOW, SC))
assert logic.slot_datetime("2026-12-13", "12:00", NOW, SC) is None   # Sunday closed
assert logic.is_open(datetime(2026, 12, 8, 19, 30, tzinfo=logic.TZ), NOW, S)
assert not logic.is_open(datetime(2026, 12, 8, 23, 0, tzinfo=logic.TZ), NOW, S)   # after closing
assert not logic.is_open(datetime(2026, 12, 13, 12, 0, tzinfo=logic.TZ), NOW, SC)  # Sunday
assert "12 yosh" in logic.format_booking("{extra}", {"name": "a", "phone": "p", "choice": "c", "extra": "12 yosh", "when": NOW}, NOW)

x = logic.format_booking("{name}", {"name": "<b>Ali</b>", "phone": "p", "choice": "c", "when": NOW}, NOW)
assert x == "&lt;b&gt;Ali&lt;/b&gt;"                                  # user input escaped for HTML

assert logic.clean_text("  Ali   Valiyev \n") == "Ali Valiyev"

booking = {"name": "Ali", "phone": "+998901234567", "choice": "4 kishi", "when": when}
for path in glob.glob("configs/*.json"):
    cfg = logic.load_config(path)
    t = cfg["texts"]
    t["welcome"].format(name=cfg["name"])
    for key in ("confirm", "admin_new"):
        assert "Ali" in logic.format_booking(t[key], booking, NOW), (path, key)
    for key in ("accepted", "rejected", "reminder"):
        t[key].format(when="12.12 19:00", choice="x", name=cfg["name"])
    assert logic.format_items(cfg).count("•") == len(cfg["items"])
    assert "💰" in logic.format_item_card(cfg, 0) and "📍" in logic.format_address(cfg)
    print("ok", path)

print("all checks passed")


# English locale + international phones (demo-en.json)
en = logic.load_config("configs/demo-en.json")
logic.setup_locale(en)
NY = datetime(2026, 12, 7, 12, 0, tzinfo=logic.TZ)
assert str(logic.TZ) == "America/New_York"
assert logic.human_when(datetime(2026, 12, 8, 9, 5, tzinfo=logic.TZ), NY) == "Tomorrow, Tuesday, December 8, at 09:05"
assert logic.human_when(datetime(2026, 12, 12, 15, 0, tzinfo=logic.TZ), NY) == "Saturday, December 12, at 15:00, in 5 days"
assert logic.day_options(NY, logic.booking_settings(en))[0][0] == "Today, Mon, Dec 7"
assert logic.normalize_phone("+1 212 555 0123") == "+12125550123"
assert logic.normalize_phone("123") is None
logic.setup_locale({})  # back to uz defaults
assert logic.normalize_phone("+1 212 555 0123") is None
print("en locale ok")
