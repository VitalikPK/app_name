# Кешбеки та знижки на пальне

Сервіс зберігає ваші банківські кешбеки та знижки на АЗС і підказує:
- **якою карткою платити** за покупку в певній категорії (з урахуванням місячних лімітів);
- **де і чим заправлятись** (знижка мережі + кешбек картки);
- **що скоро закінчується** (нагадування обрати нові категорії на місяць).

## Запуск

```bash
pip install -r requirements.txt
uvicorn app.api:app --reload      # http://127.0.0.1:8000/docs
pytest -q
```

База — SQLite (`cashback.db`, шлях змінюється через `CASHBACK_DB`).

## Приклад

```bash
# картки
curl -X POST :8000/cards -H 'content-type: application/json' \
  -d '{"bank":"monobank","name":"Black","base_percent":0}'
# кешбек 5% на супермаркети, ліміт 100 грн/міс
curl -X POST :8000/cashbacks -H 'content-type: application/json' \
  -d '{"card_id":1,"category":"supermarkets","percent":5,"monthly_cap":100,"valid_from":"2026-12-01","valid_to":"2026-12-31"}'
# знижка OKKO -3 грн/л при оплаті карткою 1
curl -X POST :8000/fuel-discounts -H 'content-type: application/json' \
  -d '{"network":"OKKO","uah_per_liter":3,"card_id":1,"valid_from":"2026-12-01"}'

# рекомендації
curl ':8000/recommend/card?category=supermarkets&amount=1200'
curl ':8000/recommend/fuel?liters=40&price=60&fuel_type=A95'
curl ':8000/expiring?days=7'
```

Покупки (`POST /purchases`) враховуються для місячних лімітів кешбеку.

## Ендпоінти

| Метод | Шлях | Опис |
|---|---|---|
| POST/GET/DELETE | `/cards` | картки |
| POST/GET/DELETE | `/cashbacks` | кешбек-категорії (`?active_on=` фільтр) |
| POST/GET/DELETE | `/fuel-discounts` | знижки АЗС (грн/л або %) |
| POST | `/purchases` | облік покупок |
| GET | `/recommend/card` | найкраща картка для категорії |
| GET | `/recommend/fuel` | найкраща АЗС + картка |
| GET | `/expiring` | пропозиції, що закінчуються |

## Що далі
- Автоімпорт: виписки monobank (`api.monobank.ua`) для обліку покупок.
- Telegram-бот поверх API.
- Ціни на пальне з відкритих джерел.
