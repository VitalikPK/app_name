"""Бізнес-логіка: який картою платити і де заправлятись."""
import sqlite3
from datetime import date, timedelta

from .models import CardOption, Category, FuelOption, FuelType

ACTIVE = "valid_from <= :d AND (valid_to IS NULL OR valid_to >= :d)"


def _month_bounds(d: date) -> tuple[str, str]:
    start = d.replace(day=1)
    nxt = (start + timedelta(days=32)).replace(day=1)
    return start.isoformat(), (nxt - timedelta(days=1)).isoformat()


def earned_this_month(conn: sqlite3.Connection, card_id: int, category: str, d: date) -> float:
    start, end = _month_bounds(d)
    row = conn.execute(
        "SELECT COALESCE(SUM(cashback), 0) FROM purchases "
        "WHERE card_id=? AND category=? AND date BETWEEN ? AND ?",
        (card_id, category, start, end),
    ).fetchone()
    return row[0]


def card_options(conn: sqlite3.Connection, category: Category, amount: float, d: date) -> list[CardOption]:
    """Для кожної картки — скільки кешбеку дасть покупка (з урахуванням лімітів)."""
    result = []
    for card in conn.execute("SELECT * FROM cards"):
        offers = conn.execute(
            f"SELECT * FROM cashbacks WHERE card_id=:c AND category=:cat AND {ACTIVE}",
            {"c": card["id"], "cat": category.value, "d": d.isoformat()},
        ).fetchall()
        best = CardOption(
            card_id=card["id"], card=f'{card["bank"]} {card["name"]}',
            percent=card["base_percent"],
            cashback=round(amount * card["base_percent"] / 100, 2),
        )
        for o in offers:
            raw = amount * o["percent"] / 100
            cap_left = None
            if o["monthly_cap"] is not None:
                cap_left = max(0.0, o["monthly_cap"] - earned_this_month(conn, card["id"], category.value, d))
                raw = min(raw, cap_left)
            if raw > best.cashback:
                best = CardOption(
                    card_id=card["id"], card=best.card, percent=o["percent"],
                    cashback=round(raw, 2),
                    cap_left=None if cap_left is None else round(cap_left, 2),
                )
        result.append(best)
    return sorted(result, key=lambda o: o.cashback, reverse=True)


def fuel_options(
    conn: sqlite3.Connection, liters: float, price: float, fuel_type: FuelType,
    d: date, network: str | None = None,
) -> list[FuelOption]:
    """Комбінації «знижка АЗС × картка для оплати», відсортовані за економією."""
    discounts = conn.execute(
        f"SELECT * FROM fuel_discounts WHERE {ACTIVE} AND (fuel_type IS NULL OR fuel_type=:ft)",
        {"d": d.isoformat(), "ft": fuel_type.value},
    ).fetchall()
    if network:
        discounts = [x for x in discounts if x["network"].lower() == network.lower()]

    gross = liters * price
    options: list[FuelOption] = []

    def add(net: str, discount: float, allowed_card: int | None, notes: list[str]):
        to_pay = gross - discount
        cards = card_options(conn, Category.fuel, to_pay, d)
        if allowed_card is not None:
            cards = [c for c in cards if c.card_id == allowed_card]
        for c in cards or [None]:
            cb = c.cashback if c else 0.0
            options.append(FuelOption(
                network=net, card_id=c.card_id if c else None, card=c.card if c else None,
                discount=round(discount, 2), cashback=cb,
                total_saving=round(discount + cb, 2), final_price=round(to_pay - cb, 2),
                notes=notes,
            ))

    for x in discounts:
        disc = x["uah_per_liter"] * liters if x["uah_per_liter"] else gross * x["percent"] / 100
        add(x["network"], disc, x["card_id"], [x["note"]] if x["note"] else [])
    # базовий варіант: будь-яка АЗС без знижки, лише кешбек картки
    add(network or "будь-яка АЗС", 0.0, None, ["без знижки мережі"])

    best: dict[tuple, FuelOption] = {}
    for o in options:
        key = (o.network, o.card_id)
        if key not in best or o.total_saving > best[key].total_saving:
            best[key] = o
    return sorted(best.values(), key=lambda o: o.total_saving, reverse=True)


def expiring(conn: sqlite3.Connection, d: date, days: int = 7) -> dict[str, list[dict]]:
    """Пропозиції, що закінчуються протягом `days` днів (нагадування обрати нові категорії)."""
    until = (d + timedelta(days=days)).isoformat()
    q = "SELECT * FROM {t} WHERE valid_to IS NOT NULL AND valid_to BETWEEN :d AND :u"
    p = {"d": d.isoformat(), "u": until}
    return {
        "cashbacks": [dict(r) for r in conn.execute(q.format(t="cashbacks"), p)],
        "fuel_discounts": [dict(r) for r in conn.execute(q.format(t="fuel_discounts"), p)],
    }
