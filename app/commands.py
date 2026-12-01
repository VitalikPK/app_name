"""Команди бота як чисті функції: (conn, args, today) -> текст відповіді.

Не залежать від Telegram, тому легко тестуються.
"""
import sqlite3
from datetime import date, datetime

from pydantic import ValidationError

from . import db, service
from .models import CashbackIn, CardIn, Category, FuelDiscountIn, FuelType, PurchaseIn


class UsageError(Exception):
    """Помилка вводу користувача — текст іде у відповідь."""


CATEGORY_ALIASES = {
    "супермаркети": "supermarkets", "продукти": "supermarkets",
    "ресторани": "restaurants", "кафе": "restaurants",
    "пальне": "fuel", "азс": "fuel", "бензин": "fuel",
    "аптеки": "pharmacy", "аптека": "pharmacy",
    "таксі": "taxi", "транспорт": "transport",
    "одяг": "clothing", "електроніка": "electronics", "техніка": "electronics",
    "онлайн": "online", "розваги": "entertainment", "кіно": "entertainment",
    "краса": "beauty", "подорожі": "travel", "інше": "other",
}
CATEGORY_UA = {}
for _ua, _en in CATEGORY_ALIASES.items():
    CATEGORY_UA.setdefault(_en, _ua)

FUEL_ALIASES = {"a92": "A92", "а92": "A92", "92": "A92", "a95": "A95", "а95": "A95", "95": "A95",
                "a95+": "A95+", "а95+": "A95+", "95+": "A95+", "дп": "DP", "dp": "DP", "дизель": "DP",
                "газ": "LPG", "lpg": "LPG"}

HELP = """Команди:
/cards — мої картки
/addcard <банк> <назва> [базовий %]
/addcb <№картки> <категорія> <%> [ліміт грн] [до ДД.ММ]
/cbs — активні кешбеки
/addfuel <мережа> <3грн|2%> [пальне] [№картки] [до ДД.ММ]
/fuels — знижки на пальне
/pay <категорія> <сума> — якою карткою платити
/fuel <літри> <ціна/л> [пальне] [мережа] — де заправитись
/buy <№картки> <категорія> <сума> — записати покупку (для лімітів)
/expiring [днів] — що скоро закінчується
/del <card|cb|fuel> <id> — видалити

Категорії: """ + ", ".join(sorted(CATEGORY_UA.values())) + """
Пальне: 92, 95, 95+, ДП, газ"""


# ---------- парсери ----------
def _num(s: str, what: str) -> float:
    try:
        return float(s.replace(",", ".").rstrip("%").removesuffix("грн"))
    except ValueError:
        raise UsageError(f"Не схоже на число ({what}): {s}")


def _int(s: str, what: str) -> int:
    try:
        return int(s.lstrip("#"))
    except ValueError:
        raise UsageError(f"Не схоже на номер ({what}): {s}")


def _date(s: str) -> date:
    if s.count(".") == 1:  # ДД.ММ -> поточний рік
        s = f"{s}.{date.today().year}"
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise UsageError(f"Не схоже на дату: {s} (формат ДД.ММ.РРРР)")


def parse_category(s: str) -> Category:
    key = s.lower()
    try:
        return Category(CATEGORY_ALIASES.get(key, key))
    except ValueError:
        raise UsageError(f"Невідома категорія: {s}. Див. /help")


def parse_fuel(s: str) -> FuelType | None:
    v = FUEL_ALIASES.get(s.lower())
    return FuelType(v) if v else None


def _split_until(args: list[str]) -> tuple[list[str], date | None]:
    """Відокремлює «до <дата>» від решти аргументів."""
    low = [a.lower() for a in args]
    if "до" in low:
        i = low.index("до")
        if i + 1 >= len(args):
            raise UsageError("Після «до» вкажіть дату, напр. до 31.12.2026")
        return args[:i] + args[i + 2:], _date(args[i + 1])
    return args, None


def _need(args: list[str], n: int, usage: str):
    if len(args) < n:
        raise UsageError(f"Використання: {usage}")


def _card_name(conn, card_id) -> str:
    if card_id is None:
        return "будь-яка картка"
    r = conn.execute("SELECT bank, name FROM cards WHERE id=?", (card_id,)).fetchone()
    return f"{r['bank']} {r['name']}" if r else f"картка #{card_id}"


def _validate(model, **kw):
    try:
        return model(**kw)
    except ValidationError as e:
        raise UsageError("Помилка: " + "; ".join(err["msg"] for err in e.errors()))


def _check_card(conn, card_id):
    if card_id is not None and not db.card_exists(conn, card_id):
        raise UsageError(f"Картки #{card_id} немає. Див. /cards")


def _until(d) -> str:
    return f" до {date.fromisoformat(d):%d.%m}" if d else ""


def _uah(x: float) -> str:
    return f"{x:,.2f}".replace(",", " ") + " грн"


# ---------- команди ----------
def cards(conn, args, today):
    rows = conn.execute("SELECT * FROM cards ORDER BY id").fetchall()
    if not rows:
        return "Карток ще немає. Додайте: /addcard monobank Black 0"
    return "\n".join(f"#{r['id']} {r['bank']} {r['name']} (база {r['base_percent']:g}%)" for r in rows)


def addcard(conn, args, today):
    _need(args, 2, "/addcard <банк> <назва> [базовий %]")
    base = 0.0
    if len(args) >= 3:
        try:
            base = _num(args[-1], "базовий %")
            args = args[:-1]
        except UsageError:
            pass
    c = _validate(CardIn, bank=args[0], name=" ".join(args[1:]), base_percent=base)
    cid = db.insert(conn, "cards", c.model_dump())
    return f"✅ Картку #{cid} додано: {c.bank} {c.name}"


def addcb(conn, args, today):
    _need(_split_until(args)[0], 3, "/addcb <№картки> <категорія> <%> [ліміт грн] [до ДД.ММ.РРРР]")
    card_id = _int(args[0], "картка")
    _check_card(conn, card_id)
    args, valid_to = _split_until(args)
    cap = _num(args[3], "ліміт") if len(args) > 3 else None
    cb = _validate(CashbackIn, card_id=card_id, category=parse_category(args[1]),
                   percent=_num(args[2], "%"), monthly_cap=cap, valid_from=today, valid_to=valid_to)
    iid = db.insert(conn, "cashbacks", cb.model_dump())
    extra = (f", ліміт {_uah(cap)}/міс" if cap else "") + _until(valid_to and valid_to.isoformat())
    return f"✅ Кешбек #{iid}: {_card_name(conn, card_id)} — {cb.category.value} {cb.percent:g}%{extra}"


def cbs(conn, args, today):
    rows = conn.execute(
        f"SELECT * FROM cashbacks WHERE {service.ACTIVE} ORDER BY category, percent DESC",
        {"d": today.isoformat()}).fetchall()
    if not rows:
        return "Активних кешбеків немає. Додайте: /addcb 1 супермаркети 5 100"
    out = []
    for r in rows:
        cap = ""
        if r["monthly_cap"]:
            left = r["monthly_cap"] - service.earned_this_month(conn, r["card_id"], r["category"], today)
            cap = f", лишилось {_uah(max(0, left))} з {_uah(r['monthly_cap'])}"
        out.append(f"#{r['id']} {r['category']}: {r['percent']:g}% — {_card_name(conn, r['card_id'])}"
                   f"{cap}{_until(r['valid_to'])}")
    return "\n".join(out)


def addfuel(conn, args, today):
    _need(args, 2, "/addfuel <мережа> <3грн|2%> [пальне] [№картки] [до ДД.ММ.РРРР]")
    args, valid_to = _split_until(args)
    _need(args, 2, "/addfuel <мережа> <3грн|2%> [пальне] [№картки] [до ДД.ММ.РРРР]")
    network, raw = args[0], args[1].lower()
    kw = {"percent": _num(raw, "знижка")} if raw.endswith("%") else {"uah_per_liter": _num(raw, "знижка")}
    fuel = card_id = None
    for a in args[2:]:
        if (f := parse_fuel(a)):
            fuel = f
        else:
            card_id = _int(a, "картка")
    _check_card(conn, card_id)
    fd = _validate(FuelDiscountIn, network=network, fuel_type=fuel, card_id=card_id,
                   valid_from=today, valid_to=valid_to, **kw)
    iid = db.insert(conn, "fuel_discounts", fd.model_dump())
    return f"✅ Знижка #{iid}: {network} {args[1]} на {fuel.value if fuel else 'все пальне'}, {_card_name(conn, card_id)}"


def fuels(conn, args, today):
    rows = conn.execute(f"SELECT * FROM fuel_discounts WHERE {service.ACTIVE} ORDER BY network",
                        {"d": today.isoformat()}).fetchall()
    if not rows:
        return "Знижок на пальне немає. Додайте: /addfuel OKKO 3грн 95"
    return "\n".join(
        f"#{r['id']} {r['network']}: "
        + (f"-{r['uah_per_liter']:g} грн/л" if r["uah_per_liter"] else f"-{r['percent']:g}%")
        + f" ({r['fuel_type'] or 'все пальне'}), {_card_name(conn, r['card_id'])}{_until(r['valid_to'])}"
        for r in rows)


def pay(conn, args, today):
    _need(args, 2, "/pay <категорія> <сума>")
    cat, amount = parse_category(args[0]), _num(args[1], "сума")
    opts = service.card_options(conn, cat, amount, today)
    if not opts:
        return "Карток ще немає. Додайте: /addcard"
    lines = [f"💳 {cat.value}, {_uah(amount)}:"]
    for i, o in enumerate(opts[:5]):
        cap = f" (ліміт: лишилось {_uah(o.cap_left)})" if o.cap_left is not None else ""
        lines.append(f"{'🥇' if i == 0 else '•'} {o.card} — {o.percent:g}% → {_uah(o.cashback)}{cap}")
    return "\n".join(lines)


def fuel(conn, args, today):
    _need(args, 2, "/fuel <літри> <ціна/л> [пальне] [мережа]")
    liters, price = _num(args[0], "літри"), _num(args[1], "ціна")
    ft, network = FuelType.a95, None
    for a in args[2:]:
        if (f := parse_fuel(a)):
            ft = f
        else:
            network = a
    opts = service.fuel_options(conn, liters, price, ft, today, network)
    lines = [f"⛽ {liters:g} л {ft.value} по {price:g} грн = {_uah(liters * price)}"]
    for i, o in enumerate(opts[:5]):
        lines.append(f"{'🥇' if i == 0 else '•'} {o.network} + {o.card or 'будь-яка картка'}: "
                     f"економія {_uah(o.total_saving)} (знижка {_uah(o.discount)}, кешбек {_uah(o.cashback)}) "
                     f"→ {_uah(o.final_price)}")
    return "\n".join(lines)


def buy(conn, args, today):
    _need(args, 3, "/buy <№картки> <категорія> <сума>")
    card_id = _int(args[0], "картка")
    _check_card(conn, card_id)
    p = _validate(PurchaseIn, card_id=card_id, category=parse_category(args[1]),
                  amount=_num(args[2], "сума"), date=today)
    opt = next(o for o in service.card_options(conn, p.category, p.amount, today) if o.card_id == card_id)
    db.insert(conn, "purchases", {**p.model_dump(), "cashback": opt.cashback})
    return f"🧾 Записано: {_uah(p.amount)} ({p.category.value}), кешбек ≈ {_uah(opt.cashback)}"


def expiring(conn, args, today):
    days = _int(args[0], "дні") if args else 7
    exp = service.expiring(conn, today, days)
    lines = []
    for r in exp["cashbacks"]:
        lines.append(f"💳 {r['category']} {r['percent']:g}% ({_card_name(conn, r['card_id'])}){_until(r['valid_to'])}")
    for r in exp["fuel_discounts"]:
        lines.append(f"⛽ {r['network']} ({_card_name(conn, r['card_id'])}){_until(r['valid_to'])}")
    if not lines:
        return f"Нічого не закінчується найближчі {days} дн."
    return f"⏰ Закінчується протягом {days} дн.:\n" + "\n".join(lines)


_TABLES = {"card": "cards", "cb": "cashbacks", "fuel": "fuel_discounts"}


def delete(conn, args, today):
    _need(args, 2, "/del <card|cb|fuel> <id>")
    table = _TABLES.get(args[0].lower())
    if not table:
        raise UsageError("Тип: card, cb або fuel")
    if not db.delete(conn, table, _int(args[1], "id")):
        return "Не знайдено"
    return "🗑 Видалено"


COMMANDS = {
    "cards": cards, "addcard": addcard, "addcb": addcb, "cbs": cbs,
    "addfuel": addfuel, "fuels": fuels, "pay": pay, "fuel": fuel,
    "buy": buy, "expiring": expiring, "del": delete,
}


def run(conn: sqlite3.Connection, name: str, args: list[str], today: date | None = None) -> str:
    try:
        return COMMANDS[name](conn, args, today or date.today())
    except UsageError as e:
        return f"⚠️ {e}"
