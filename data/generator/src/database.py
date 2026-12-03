import gzip
import os
import shutil
import subprocess
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self
import psycopg
from numpy.random import Generator
from psycopg import sql
from psycopg.rows import dict_row
from .catalog import PHONE_FORMATS, ascii_fold, phone_number
from .model import Customer, Payment, Receipt, ReceiptLine, RetailDataset
from .settings import DatabaseSettings

VARIED_PRODUCT_COUNT = 8
PRODUCT_NAME_VARIANT_WEIGHTS = (0.55, 0.15, 0.15, 0.15)
PHONE_FORMAT_WEIGHTS = (0.55, 0.15, 0.15, 0.15)
DUPLICATE_ROW_RATE = 0.008

@dataclass(frozen=True)
class RawTable:
    name: str
    columns: tuple[str, ...]
    rows: list[tuple[Any, ...]]

def product_name_variants(name: str) -> tuple[str, str, str, str]:
    model_name, _, model_code = name.rpartition(" ")
    return name, name.upper(), ascii_fold(name), f"{model_name} ({model_code})"

def payment_token(code: str, payment: Payment) -> str:
    contactless_marker = "+T" if payment.is_contactless else ""
    installment_suffix = f"x{payment.installment_count}" if payment.installment_count > 1 else ""
    return f"{code}{contactless_marker}:{payment.amount}{installment_suffix}"

class RawExporter:
    def __init__(self, dataset: RetailDataset, rng: Generator) -> None:
        self._dataset = dataset
        self._rng = rng
        self._regions = {region.region_id: region for region in dataset.regions}
        self._cities = {city.city_id: city for city in dataset.cities}
        self._stores = {store.store_id: store for store in dataset.stores}
        self._categories = {category.category_id: category for category in dataset.categories}
        self._brands = {brand.brand_id: brand for brand in dataset.brands}
        self._products = {product.product_id: product for product in dataset.products}
        self._customers = {customer.customer_id: customer for customer in dataset.customers}
        self._campaigns = {campaign.campaign_id: campaign for campaign in dataset.campaigns}
        self._payment_codes = {method.payment_method_id: method.code for method in dataset.payment_methods}
        self._lines_by_receipt = self._group_by_receipt(dataset.receipt_lines)
        self._payments_by_receipt = self._group_by_receipt(dataset.payments)

    def export(self) -> list[RawTable]:
        return [
            self._store_registry(),
            self._product_catalog(),
            self._customer_registry(),
            self._campaign_calendar(),
            self._payment_method_list(),
            self._sales_line(),
            self._product_return_log()
        ]

    def _store_registry(self) -> RawTable:
        columns = ("store_no", "store_name", "store_type", "city_name", "region_name", "opened_on", "floor_area_m2")
        rows = [(store.store_id, store.name, store.store_type, *self._location(store.city_id), store.opened_on, store.floor_area_m2) for store in self._dataset.stores]
        return RawTable("store_registry", columns, rows)

    def _product_catalog(self) -> RawTable:
        columns = ("product_no", "product_name", "category_name", "brand_name", "brand_origin_country", "list_price", "launched_on")
        rows = [(*self._product_columns(product.product_id, product.name)[:5], product.list_price, product.launched_on) for product in self._dataset.products]
        return RawTable("product_catalog", columns, rows)

    def _customer_registry(self) -> RawTable:
        columns = ("customer_no", "full_name", "email", "phone", "segment", "city_name", "region_name", "registered_on")
        return RawTable("customer_registry", columns, [self._customer_row(customer) for customer in self._dataset.customers])

    def _customer_row(self, customer: Customer) -> tuple[Any, ...]:
        return customer.customer_id, customer.full_name, customer.email, customer.phone, customer.segment, *self._location(customer.city_id), customer.registered_on

    def _campaign_calendar(self) -> RawTable:
        columns = ("campaign_name", "discount_rate", "starts_on", "ends_on", "category_name")
        rows = [(item.name, item.discount_rate, item.starts_on, item.ends_on, self._category_name(item.category_id)) for item in self._dataset.campaigns]
        return RawTable("campaign_calendar", columns, rows)

    def _payment_method_list(self) -> RawTable:
        rows = [(method.code, method.name) for method in self._dataset.payment_methods]
        return RawTable("payment_method_list", ("payment_code", "payment_name"), rows)

    def _sales_line(self) -> RawTable:
        columns = (
            "receipt_no", "issued_at", "store_no", "store_name", "store_type", "city_name", "region_name", "customer_no", "customer_name", "customer_phone",
            "campaign_name", "campaign_discount_rate", "line_number", "product_no", "product_name", "category_name", "brand_name", "brand_origin_country",
            "list_price", "quantity", "unit_price", "discount_amount", "payments"
        )
        varied_products = {product_id for product_id, _ in Counter(line.product_id for line in self._dataset.receipt_lines).most_common(VARIED_PRODUCT_COUNT)}
        rows: list[tuple[Any, ...]] = []
        for receipt in self._dataset.receipts:
            header = self._receipt_header(receipt)
            payments = ";".join(payment_token(self._payment_codes[payment.payment_method_id], payment) for payment in self._payments_by_receipt[receipt.receipt_id])
            for line in self._lines_by_receipt[receipt.receipt_id]:
                row = (*header, *self._line_columns(line, line.product_id in varied_products), payments)
                rows.extend([row, row] if self._rng.random() < DUPLICATE_ROW_RATE else [row])
        return RawTable("sales_line", columns, rows)

    def _product_return_log(self) -> RawTable:
        columns = ("receipt_no", "line_number", "product_no", "product_name", "returned_at", "quantity", "reason")
        product_by_line = {(line.receipt_id, line.line_number): self._products[line.product_id] for line in self._dataset.receipt_lines}
        rows = []
        for item in self._dataset.product_returns:
            product = product_by_line[(item.receipt_id, item.line_number)]
            rows.append((item.receipt_id, item.line_number, product.product_id, product.name, item.returned_at, item.quantity, item.reason))
        return RawTable("product_return_log", columns, rows)

    def _receipt_header(self, receipt: Receipt) -> tuple[Any, ...]:
        store = self._stores[receipt.store_id]
        campaign = self._campaigns.get(receipt.campaign_id)
        campaign_columns = (campaign.name, campaign.discount_rate) if campaign else (None, None)
        store_columns = (store.store_id, store.name, store.store_type, *self._location(store.city_id))
        return receipt.receipt_id, receipt.issued_at, *store_columns, *self._customer_columns(receipt.customer_id), *campaign_columns

    def _customer_columns(self, customer_id: int | None) -> tuple[int | None, str | None, str | None]:
        if customer_id is None:
            return None, None, None
        format_index = int(self._rng.choice(len(PHONE_FORMATS), p=PHONE_FORMAT_WEIGHTS))
        return customer_id, self._customers[customer_id].full_name, phone_number(customer_id, format_index)

    def _line_columns(self, line: ReceiptLine, has_varied_name: bool) -> tuple[Any, ...]:
        product = self._products[line.product_id]
        name = product_name_variants(product.name)[int(self._rng.choice(4, p=PRODUCT_NAME_VARIANT_WEIGHTS))] if has_varied_name else product.name
        return line.line_number, *self._product_columns(product.product_id, name), product.list_price, line.quantity, line.unit_price, line.discount_amount

    def _product_columns(self, product_id: int, name: str) -> tuple[int, str, str, str, str]:
        product = self._products[product_id]
        brand = self._brands[product.brand_id]
        return product.product_id, name, self._categories[product.category_id].name, brand.name, brand.origin_country

    def _location(self, city_id: int) -> tuple[str, str]:
        city = self._cities[city_id]
        return city.name, self._regions[city.region_id].name

    def _category_name(self, category_id: int | None) -> str | None:
        return self._categories[category_id].name if category_id is not None else None

    def _group_by_receipt[RowT: (ReceiptLine, Payment)](self, rows: list[RowT]) -> defaultdict[int, list[RowT]]:
        grouped: defaultdict[int, list[RowT]] = defaultdict(list)
        for row in rows:
            grouped[row.receipt_id].append(row)
        return grouped

class Database:
    def __init__(self, settings: DatabaseSettings) -> None:
        self._connection = psycopg.connect(**settings.connection_parameters(), autocommit=True)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exception_info: object) -> None:
        self._connection.close()

    def execute(self, statement: str) -> None:
        self._connection.execute(statement)

    def execute_file(self, path: Path) -> None:
        self.execute(path.read_text(encoding="utf-8"))

    def fetch_all(self, statement: str, parameters: tuple[Any, ...] | None = None) -> list[dict[str, Any]]:
        with self._connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(statement, parameters)
            return cursor.fetchall()

    def copy_rows(self, schema: str, table: str, columns: tuple[str, ...], rows: Iterable[tuple[Any, ...]]) -> None:
        statement = sql.SQL("COPY {} ({}) FROM STDIN").format(sql.Identifier(schema, table), sql.SQL(", ").join(map(sql.Identifier, columns)))
        with self._connection.cursor() as cursor, cursor.copy(statement) as copy:
            for row in rows:
                copy.write_row(row)

PG_DUMP_COMMAND = ("pg_dump", "--no-password", "--format=plain", "--encoding=UTF8", "--no-tablespaces", "--restrict-key=SqlAnalystRetailSeed")

class SeedDumper:
    def __init__(self, settings: DatabaseSettings, seed_path: Path) -> None:
        self._settings = settings
        self._seed_path = seed_path

    def dump(self) -> int:
        self._seed_path.parent.mkdir(parents=True, exist_ok=True)
        partial_path = self._seed_path.with_name(f".{self._seed_path.name}.partial")
        environment = os.environ | self._settings.libpq_environment()
        with subprocess.Popen(PG_DUMP_COMMAND, stdout=subprocess.PIPE, env=environment) as process, partial_path.open("wb") as target:
            with gzip.GzipFile(filename="", mode="wb", fileobj=target, compresslevel=9, mtime=0) as archive:
                shutil.copyfileobj(process.stdout, archive)
        if process.returncode != 0:
            partial_path.unlink(missing_ok=True)
            raise SystemExit(f"pg_dump failed with exit code {process.returncode}")
        partial_path.replace(self._seed_path)
        return self._seed_path.stat().st_size