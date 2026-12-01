from datetime import date
from enum import Enum

from pydantic import BaseModel, Field, model_validator


class Category(str, Enum):
    supermarkets = "supermarkets"
    restaurants = "restaurants"
    fuel = "fuel"
    pharmacy = "pharmacy"
    taxi = "taxi"
    transport = "transport"
    clothing = "clothing"
    electronics = "electronics"
    online = "online"
    entertainment = "entertainment"
    beauty = "beauty"
    travel = "travel"
    other = "other"


class FuelType(str, Enum):
    a92 = "A92"
    a95 = "A95"
    a95_premium = "A95+"
    diesel = "DP"
    gas = "LPG"


class CardIn(BaseModel):
    bank: str
    name: str
    base_percent: float = Field(0, ge=0, le=100, description="Кешбек на все інше, %")


class Card(CardIn):
    id: int


class CashbackIn(BaseModel):
    card_id: int
    category: Category
    percent: float = Field(gt=0, le=100)
    monthly_cap: float | None = Field(None, gt=0, description="Ліміт кешбеку на місяць, грн")
    valid_from: date
    valid_to: date | None = None
    note: str | None = None


class Cashback(CashbackIn):
    id: int


class FuelDiscountIn(BaseModel):
    network: str = Field(description="Мережа АЗС, напр. OKKO, WOG, UPG, SOCAR")
    fuel_type: FuelType | None = Field(None, description="None = будь-яке пальне")
    uah_per_liter: float | None = Field(None, gt=0)
    percent: float | None = Field(None, gt=0, le=100)
    card_id: int | None = Field(None, description="Знижка діє лише при оплаті цією карткою")
    valid_from: date
    valid_to: date | None = None
    note: str | None = None

    @model_validator(mode="after")
    def one_kind(self):
        if (self.uah_per_liter is None) == (self.percent is None):
            raise ValueError("вкажіть рівно одне: uah_per_liter або percent")
        return self


class FuelDiscount(FuelDiscountIn):
    id: int


class PurchaseIn(BaseModel):
    card_id: int
    category: Category
    amount: float = Field(gt=0)
    date: date


class CardOption(BaseModel):
    card_id: int
    card: str
    percent: float
    cashback: float
    cap_left: float | None = None


class FuelOption(BaseModel):
    network: str
    card_id: int | None
    card: str | None
    discount: float
    cashback: float
    total_saving: float
    final_price: float
    notes: list[str] = []
