from datetime import date

import pytest

from app import commands, db

T = date(2026, 12, 1)


@pytest.fixture
def conn():
    return db.connect(":memory:")


def run(conn, line: str, today=T) -> str:
    name, *args = line.lstrip("/").split()
    return commands.run(conn, name, args, today)


def test_full_flow(conn):
    assert "Карток ще немає" in run(conn, "/cards")
    assert "#1" in run(conn, "/addcard monobank Black")
    assert "#2" in run(conn, "/addcard ПриватБанк Універсальна Голд 0,5")
    assert "Універсальна Голд (база 0.5%)" in run(conn, "/cards")

    r = run(conn, "/addcb 1 супермаркети 5 100 до 31.12.2026")
    assert "supermarkets 5%" in r and "ліміт 100.00 грн" in r and "до 31.12" in r
    run(conn, "/addcb 2 пальне 3")

    r = run(conn, "/pay продукти 1000")
    assert r.splitlines()[1].startswith("🥇 monobank Black — 5% → 50.00 грн")

    assert "кешбек ≈ 50.00 грн" in run(conn, "/buy 1 супермаркети 1000")
    run(conn, "/buy 1 супермаркети 1000")
    assert "лишилось 0.00 грн з 100.00 грн" in run(conn, "/cbs")
    assert run(conn, "/pay продукти 1000").splitlines()[1].startswith("🥇 ПриватБанк")

    assert "OKKO 3грн на A95, monobank Black" in run(conn, "/addfuel OKKO 3грн 95 1")
    run(conn, "/addfuel WOG 2% 95")
    assert "WOG: -2%" in run(conn, "/fuels")
    r = run(conn, "/fuel 40 60 95")
    assert r.splitlines()[1].startswith("🥇 OKKO + monobank Black")

    assert "до 31.12" in run(conn, "/expiring 30")
    assert "Нічого" in run(conn, "/expiring 3")
    assert "Видалено" in run(conn, "/del cb 1")
    assert "Не знайдено" in run(conn, "/del cb 1")


def test_errors(conn):
    assert run(conn, "/pay").startswith("⚠️ Використання")
    assert "Невідома категорія" in run(conn, "/pay шаурма 100")
    assert "Картки #9 немає" in run(conn, "/addcb 9 таксі 5")
    run(conn, "/addcard mono Black")
    assert "Не схоже на дату" in run(conn, "/addcb 1 таксі 5 до завтра")
    assert run(conn, "/addcb 1 таксі 500").startswith("⚠️ Помилка")  # >100%
    assert "Не схоже на число" in run(conn, "/addfuel OKKO багато")


def test_bot_builds(monkeypatch):
    monkeypatch.setenv("ALLOWED_USER_IDS", "1, 2")
    from app import bot
    assert bot.allowed_ids() == {1, 2}
    app = bot.build("123:ABC", db.connect(":memory:"))
    names = {c for h in app.handlers[0] for c in h.commands}
    assert {"start", "pay", "fuel", "del"} <= names
