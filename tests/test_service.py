import os
from datetime import date

os.environ["CASHBACK_DB"] = ":memory:"

from fastapi.testclient import TestClient  # noqa: E402

from app.api import app  # noqa: E402

c = TestClient(app)
D = "2026-12-01"


def test_flow():
    mono = c.post("/cards", json={"bank": "monobank", "name": "Black", "base_percent": 0}).json()["id"]
    privat = c.post("/cards", json={"bank": "ПриватБанк", "name": "Універсальна", "base_percent": 0.5}).json()["id"]

    c.post("/cashbacks", json={"card_id": mono, "category": "supermarkets", "percent": 5,
                               "monthly_cap": 100, "valid_from": D, "valid_to": "2026-12-31"})
    c.post("/cashbacks", json={"card_id": privat, "category": "fuel", "percent": 3, "valid_from": D})

    # супермаркет: mono 5% (ліміт 100) > privat 0.5%
    r = c.get("/recommend/card", params={"category": "supermarkets", "amount": 1000, "on": D}).json()
    assert r[0]["card_id"] == mono and r[0]["cashback"] == 50

    # вичерпуємо ліміт -> залишок 50 -> після ще 1000 грн кешбек 50, потім 0
    assert c.post("/purchases", json={"card_id": mono, "category": "supermarkets",
                                      "amount": 1000, "date": D}).json()["cashback"] == 50
    c.post("/purchases", json={"card_id": mono, "category": "supermarkets", "amount": 1000, "date": D})
    r = c.get("/recommend/card", params={"category": "supermarkets", "amount": 1000, "on": D}).json()
    assert r[0]["card_id"] == privat  # ліміт mono вичерпано

    # пальне: OKKO -3 грн/л лише з карткою mono vs WOG -2% будь-якою
    c.post("/fuel-discounts", json={"network": "OKKO", "uah_per_liter": 3, "card_id": mono, "valid_from": D})
    c.post("/fuel-discounts", json={"network": "WOG", "percent": 2, "fuel_type": "A95", "valid_from": D})
    r = c.get("/recommend/fuel", params={"liters": 40, "price": 60, "fuel_type": "A95", "on": D}).json()
    best = r[0]
    # OKKO: 120 знижки + 0 кешбеку = 120; WOG + privat: 48 + 3% від 2352 = 118.56
    assert best["network"] == "OKKO" and best["total_saving"] == 120
    assert r[1]["network"] == "WOG" and r[1]["card_id"] == privat and r[1]["total_saving"] == 118.56


def test_validation():
    assert c.post("/fuel-discounts", json={"network": "X", "valid_from": D}).status_code == 422
    assert c.post("/cashbacks", json={"card_id": 999, "category": "fuel", "percent": 1,
                                      "valid_from": D}).status_code == 404
