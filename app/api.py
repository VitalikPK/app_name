"""REST API. Запуск: uvicorn app.api:app --reload  (документація: /docs)"""
from datetime import date

from fastapi import FastAPI, HTTPException, Query

from . import db, service
from .models import (Card, CardIn, CardOption, Cashback, CashbackIn, Category,
                     FuelDiscount, FuelDiscountIn, FuelOption, FuelType, PurchaseIn)

app = FastAPI(title="Кешбеки та знижки на пальне")
conn = db.connect()


def _insert(table: str, data: dict) -> int:
    data = {k: (v.value if hasattr(v, "value") else v.isoformat() if isinstance(v, date) else v)
            for k, v in data.items()}
    cols = ", ".join(data)
    marks = ", ".join(f":{k}" for k in data)
    with db.tx(conn):
        return conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", data).lastrowid


def _card_exists(card_id: int | None):
    if card_id is not None and not conn.execute("SELECT 1 FROM cards WHERE id=?", (card_id,)).fetchone():
        raise HTTPException(404, f"картку {card_id} не знайдено")


def _delete(table: str, item_id: int):
    with db.tx(conn):
        if conn.execute(f"DELETE FROM {table} WHERE id=?", (item_id,)).rowcount == 0:
            raise HTTPException(404, "не знайдено")


# --- картки ---
@app.post("/cards", response_model=Card)
def add_card(c: CardIn):
    return Card(id=_insert("cards", c.model_dump()), **c.model_dump())


@app.get("/cards", response_model=list[Card])
def list_cards():
    return [dict(r) for r in conn.execute("SELECT * FROM cards")]


@app.delete("/cards/{card_id}")
def delete_card(card_id: int):
    _delete("cards", card_id)
    return {"ok": True}


# --- кешбек ---
@app.post("/cashbacks", response_model=Cashback)
def add_cashback(c: CashbackIn):
    _card_exists(c.card_id)
    return Cashback(id=_insert("cashbacks", c.model_dump()), **c.model_dump())


@app.get("/cashbacks", response_model=list[Cashback])
def list_cashbacks(active_on: date | None = None):
    if active_on:
        rows = conn.execute(f"SELECT * FROM cashbacks WHERE {service.ACTIVE}", {"d": active_on.isoformat()})
    else:
        rows = conn.execute("SELECT * FROM cashbacks")
    return [dict(r) for r in rows]


@app.delete("/cashbacks/{item_id}")
def delete_cashback(item_id: int):
    _delete("cashbacks", item_id)
    return {"ok": True}


# --- знижки на пальне ---
@app.post("/fuel-discounts", response_model=FuelDiscount)
def add_fuel_discount(f: FuelDiscountIn):
    _card_exists(f.card_id)
    return FuelDiscount(id=_insert("fuel_discounts", f.model_dump()), **f.model_dump())


@app.get("/fuel-discounts", response_model=list[FuelDiscount])
def list_fuel_discounts():
    return [dict(r) for r in conn.execute("SELECT * FROM fuel_discounts")]


@app.delete("/fuel-discounts/{item_id}")
def delete_fuel_discount(item_id: int):
    _delete("fuel_discounts", item_id)
    return {"ok": True}


# --- покупки (для врахування місячних лімітів) ---
@app.post("/purchases")
def add_purchase(p: PurchaseIn):
    _card_exists(p.card_id)
    opt = next(o for o in service.card_options(conn, p.category, p.amount, p.date) if o.card_id == p.card_id)
    pid = _insert("purchases", {**p.model_dump(), "cashback": opt.cashback})
    return {"id": pid, "cashback": opt.cashback}


# --- рекомендації ---
@app.get("/recommend/card", response_model=list[CardOption])
def recommend_card(category: Category, amount: float = Query(gt=0), on: date | None = None):
    return service.card_options(conn, category, amount, on or date.today())


@app.get("/recommend/fuel", response_model=list[FuelOption])
def recommend_fuel(
    liters: float = Query(gt=0), price: float = Query(gt=0, description="Ціна за літр, грн"),
    fuel_type: FuelType = FuelType.a95, network: str | None = None, on: date | None = None,
):
    return service.fuel_options(conn, liters, price, fuel_type, on or date.today(), network)


@app.get("/expiring")
def expiring(days: int = 7):
    return service.expiring(conn, date.today(), days)
