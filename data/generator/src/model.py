from dataclasses import dataclass, fields
from datetime import date, datetime
from decimal import Decimal
from typing import Any

@dataclass(frozen=True, slots=True)
class Region:
    region_id: int
    name: str

@dataclass(frozen=True, slots=True)
class City:
    city_id: int
    region_id: int
    name: str

@dataclass(frozen=True, slots=True)
class Store:
    store_id: int
    city_id: int
    name: str
    store_type: str
    opened_on: date
    floor_area_m2: int | None

    @property
    def is_online(self) -> bool:
        return self.store_type == "online"

@dataclass(frozen=True, slots=True)
class Category:
    category_id: int
    name: str

@dataclass(frozen=True, slots=True)
class Brand:
    brand_id: int
    name: str
    origin_country: str

@dataclass(frozen=True, slots=True)
class Product:
    product_id: int
    category_id: int
    brand_id: int
    name: str
    list_price: Decimal
    launched_on: date

@dataclass(frozen=True, slots=True)
class Customer:
    customer_id: int
    city_id: int
    full_name: str
    email: str
    phone: str
    segment: str
    registered_on: date

@dataclass(frozen=True, slots=True)
class Campaign:
    campaign_id: int
    category_id: int | None
    name: str
    discount_rate: Decimal
    starts_on: date
    ends_on: date

    def is_active_on(self, day: date) -> bool:
        return self.starts_on <= day <= self.ends_on

@dataclass(frozen=True, slots=True)
class PaymentMethod:
    payment_method_id: int
    code: str
    name: str

@dataclass(frozen=True, slots=True)
class Receipt:
    receipt_id: int
    store_id: int
    customer_id: int | None
    campaign_id: int | None
    issued_at: datetime

@dataclass(frozen=True, slots=True)
class ReceiptLine:
    receipt_id: int
    line_number: int
    product_id: int
    quantity: int
    unit_price: Decimal
    discount_amount: Decimal

@dataclass(frozen=True, slots=True)
class Payment:
    payment_id: int
    receipt_id: int
    payment_method_id: int
    amount: Decimal
    installment_count: int
    is_contactless: bool

@dataclass(frozen=True, slots=True)
class ProductReturn:
    product_return_id: int
    receipt_id: int
    line_number: int
    returned_at: datetime
    quantity: int
    reason: str

@dataclass(frozen=True)
class RetailDataset:
    regions: list[Region]
    cities: list[City]
    stores: list[Store]
    categories: list[Category]
    brands: list[Brand]
    products: list[Product]
    customers: list[Customer]
    campaigns: list[Campaign]
    payment_methods: list[PaymentMethod]
    receipts: list[Receipt]
    receipt_lines: list[ReceiptLine]
    payments: list[Payment]
    product_returns: list[ProductReturn]

    def tables(self) -> dict[str, tuple[type, list[Any]]]:
        return {
            "region": (Region, self.regions),
            "city": (City, self.cities),
            "store": (Store, self.stores),
            "category": (Category, self.categories),
            "brand": (Brand, self.brands),
            "product": (Product, self.products),
            "customer": (Customer, self.customers),
            "campaign": (Campaign, self.campaigns),
            "payment_method": (PaymentMethod, self.payment_methods),
            "receipt": (Receipt, self.receipts),
            "receipt_line": (ReceiptLine, self.receipt_lines),
            "payment": (Payment, self.payments),
            "product_return": (ProductReturn, self.product_returns)
        }

def column_names(row_type: type) -> tuple[str, ...]:
    return tuple(field.name for field in fields(row_type))

def row_values(row: Any, columns: tuple[str, ...]) -> tuple[Any, ...]:
    return tuple(getattr(row, column) for column in columns)

def money(cents: int) -> Decimal:
    return Decimal(cents).scaleb(-2)

def cents(amount: Decimal) -> int:
    return int(amount.scaleb(2))