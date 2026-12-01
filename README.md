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

## Telegram-бот

1. Створіть бота в [@BotFather](https://t.me/BotFather) → отримаєте токен.
2. Запустіть:
   ```bash
   export TELEGRAM_BOT_TOKEN=123:ABC...
   export ALLOWED_USER_IDS=111111111   # ваш Telegram id; якщо не знаєте — напишіть боту, він підкаже
   python -m app.bot
   ```
3. Щодня о 09:00 (Київ) бот нагадує про кешбеки/знижки, що закінчуються за 3 дні.

Бот і API працюють з однією базою, тож їх можна запускати одночасно.

| Команда | Приклад |
|---|---|
| `/addcard <банк> <назва> [база %]` | `/addcard monobank Black` |
| `/addcb <№картки> <категорія> <%> [ліміт] [до ДД.ММ]` | `/addcb 1 супермаркети 5 100 до 31.12` |
| `/addfuel <мережа> <3грн\|2%> [пальне] [№картки] [до ДД.ММ]` | `/addfuel OKKO 3грн 95 1` |
| `/pay <категорія> <сума>` | `/pay продукти 1200` |
| `/fuel <літри> <ціна> [пальне] [мережа]` | `/fuel 40 58.9 95` |
| `/buy <№картки> <категорія> <сума>` | `/buy 1 аптеки 350` |
| `/cards`, `/cbs`, `/fuels`, `/expiring [днів]` | перегляд |
| `/del <card\|cb\|fuel> <id>` | `/del cb 3` |

Категорії приймаються українською (продукти, кафе, пальне, аптеки, таксі…). Пальне: 92, 95, 95+, ДП, газ.

## Приклад (REST API)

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
- Ціни на пальне з відкритих джерел.
