import math
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from itertools import accumulate
from operator import attrgetter
from faker import Faker
from numpy.random import Generator
from .model import Brand, Campaign, Category, City, Customer, PaymentMethod, Product, Region, Store, money
from .settings import RandomStreams, SimulationSettings

@dataclass(frozen=True)
class StoreSpec:
    name: str
    city: str
    store_type: str
    opened_on: date
    floor_area_m2: int | None
    traffic_weight: float

@dataclass(frozen=True)
class CategorySpec:
    name: str
    product_count: int
    min_price: int
    max_price: int
    demand_share: float
    model_lines: tuple[str, ...]
    seasonality: tuple[float, ...] = (1.0,) * 12

@dataclass(frozen=True)
class BrandSpec:
    name: str
    code: str
    origin_country: str
    categories: tuple[str, ...]

@dataclass(frozen=True)
class CampaignSpec:
    name: str
    discount_rate: Decimal
    starts_on: date
    ends_on: date
    category: str | None

@dataclass(frozen=True)
class PaymentMethodSpec:
    code: str
    name: str

REGION_BY_CITY: dict[str, str] = {
    "İstanbul": "Marmara",
    "Bursa": "Marmara",
    "Ankara": "İç Anadolu",
    "Konya": "İç Anadolu",
    "İzmir": "Ege",
    "Denizli": "Ege",
    "Antalya": "Akdeniz",
    "Adana": "Akdeniz"
}

CUSTOMER_CITY_WEIGHTS: dict[str, float] = {
    "İstanbul": 0.36,
    "Ankara": 0.16,
    "İzmir": 0.12,
    "Bursa": 0.08,
    "Antalya": 0.08,
    "Adana": 0.07,
    "Konya": 0.07,
    "Denizli": 0.06
}

STORES: tuple[StoreSpec, ...] = (
    StoreSpec("İstanbul Kadıköy", "İstanbul", "physical", date(2016, 4, 9), 1850, 1.35),
    StoreSpec("İstanbul Bakırköy", "İstanbul", "physical", date(2014, 10, 18), 2100, 1.40),
    StoreSpec("İstanbul Ümraniye", "İstanbul", "physical", date(2019, 3, 2), 1600, 1.20),
    StoreSpec("Ankara Çankaya", "Ankara", "physical", date(2015, 9, 12), 1900, 1.25),
    StoreSpec("Ankara Etimesgut", "Ankara", "physical", date(2021, 5, 22), 1200, 0.90),
    StoreSpec("İzmir Bornova", "İzmir", "physical", date(2017, 6, 3), 1700, 1.10),
    StoreSpec("Bursa Nilüfer", "Bursa", "physical", date(2018, 11, 10), 1400, 0.95),
    StoreSpec("Konya Selçuklu", "Konya", "physical", date(2025, 6, 14), 1100, 0.85),
    StoreSpec("Denizli Merkezefendi", "Denizli", "physical", date(2022, 2, 19), 950, 0.70),
    StoreSpec("Antalya Muratpaşa", "Antalya", "physical", date(2019, 9, 21), 1300, 0.95),
    StoreSpec("Adana Seyhan", "Adana", "physical", date(2020, 10, 3), 1250, 0.85),
    StoreSpec("Online Mağaza", "İstanbul", "online", date(2018, 1, 15), None, 1.0)
)

SUMMER_PEAK = (0.2, 0.2, 0.35, 0.6, 1.2, 2.6, 3.2, 2.4, 0.8, 0.3, 0.2, 0.2)
WINTER_PEAK = (2.8, 2.4, 1.2, 0.4, 0.15, 0.1, 0.1, 0.1, 0.4, 1.4, 2.6, 3.0)
BACK_TO_SCHOOL = (0.9, 0.9, 0.9, 0.9, 0.9, 0.9, 1.0, 1.4, 1.8, 1.0, 1.0, 1.0)
HOLIDAY_SCREENS = (0.9, 0.9, 0.9, 0.9, 0.9, 1.0, 0.9, 0.9, 1.0, 1.0, 1.4, 1.2)

CATEGORIES: tuple[CategorySpec, ...] = (
    CategorySpec("Televizyon", 28, 11_999, 94_999, 0.07, ('32" HD Smart TV', '43" Full HD Smart TV', '50" 4K UHD Smart TV', '55" 4K UHD Smart TV', '65" 4K QLED Smart TV', '75" 4K QLED Smart TV', '65" OLED Smart TV'), HOLIDAY_SCREENS),
    CategorySpec("Cep Telefonu", 30, 6_999, 84_999, 0.11, ("64 GB Akıllı Telefon", "128 GB Akıllı Telefon", "256 GB Akıllı Telefon", "256 GB Pro Akıllı Telefon", "512 GB Ultra Akıllı Telefon")),
    CategorySpec("Dizüstü Bilgisayar", 26, 15_999, 109_999, 0.06, ('14" Ofis Dizüstü', '15.6" Ofis Dizüstü', '14" Ultrabook', '15.6" Oyun Dizüstü', '16" İş İstasyonu'), BACK_TO_SCHOOL),
    CategorySpec("Tablet", 16, 4_999, 44_999, 0.05, ('8" Tablet 64 GB', '10.1" Tablet 128 GB', '11" Tablet 256 GB', '12.4" Pro Tablet 256 GB'), BACK_TO_SCHOOL),
    CategorySpec("Ses ve Kulaklık", 30, 499, 17_999, 0.12, ("Kablolu Kulaklık", "Kablosuz Kulak İçi Kulaklık", "Bluetooth Hoparlör", "Gürültü Önleyici Kulaklık", "Soundbar", "Soundbar 5.1")),
    CategorySpec("Buzdolabı", 20, 21_999, 94_999, 0.04, ("No Frost Buzdolabı 480 L", "No Frost Buzdolabı 540 L", "Gardırop Tipi Buzdolabı 600 L", "Inverter Gardırop Buzdolabı 640 L")),
    CategorySpec("Çamaşır Makinesi", 18, 16_999, 47_999, 0.04, ("8 kg Çamaşır Makinesi", "9 kg Çamaşır Makinesi", "10 kg Inverter Çamaşır Makinesi", "Kurutmalı Çamaşır Makinesi")),
    CategorySpec("Bulaşık Makinesi", 14, 14_999, 41_999, 0.03, ("4 Programlı Bulaşık Makinesi", "5 Programlı Bulaşık Makinesi", "6 Programlı Bulaşık Makinesi", "Ankastre Bulaşık Makinesi")),
    CategorySpec("Klima", 16, 18_999, 64_999, 0.03, ("9000 BTU Inverter Klima", "12000 BTU Inverter Klima", "18000 BTU Inverter Klima", "24000 BTU Inverter Klima"), SUMMER_PEAK),
    CategorySpec("Isıtıcı", 18, 999, 11_999, 0.04, ("Fanlı Isıtıcı", "Halojen Isıtıcı", "Seramik Isıtıcı", "Konvektör Isıtıcı", "Yağlı Radyatör"), WINTER_PEAK),
    CategorySpec("Küçük Ev Aletleri", 40, 599, 14_999, 0.16, ("Su Isıtıcı", "Tost Makinesi", "Ütü", "Saç Kurutma Makinesi", "Blender Seti", "Türk Kahvesi Makinesi", "Airfryer", "Espresso Makinesi")),
    CategorySpec("Elektrikli Süpürge", 16, 2_499, 34_999, 0.05, ("Torbalı Süpürge", "Torbasız Süpürge", "Dikey Şarjlı Süpürge", "Robot Süpürge")),
    CategorySpec("Aksesuar", 28, 149, 3_499, 0.20, ("USB-C Şarj Kablosu", "Telefon Kılıfı", "Ekran Koruyucu", "HDMI Kablo", "Hızlı Şarj Adaptörü", "Kablosuz Mouse", "Powerbank 10000 mAh", "Duvar TV Askı Aparatı"))
)

BRANDS: tuple[BrandSpec, ...] = (
    BrandSpec("Varnelo", "VR", "İtalya", ("Küçük Ev Aletleri", "Bulaşık Makinesi", "Çamaşır Makinesi", "Buzdolabı")),
    BrandSpec("Quintora", "QT", "Almanya", ("Buzdolabı", "Çamaşır Makinesi", "Bulaşık Makinesi", "Elektrikli Süpürge")),
    BrandSpec("Melvorin", "ML", "Türkiye", ("Buzdolabı", "Çamaşır Makinesi", "Bulaşık Makinesi", "Klima", "Isıtıcı", "Televizyon", "Küçük Ev Aletleri")),
    BrandSpec("Trelvik", "TK", "İsveç", ("Elektrikli Süpürge", "Küçük Ev Aletleri")),
    BrandSpec("Halvexa", "HX", "Güney Kore", ("Televizyon", "Cep Telefonu", "Tablet", "Ses ve Kulaklık", "Klima")),
    BrandSpec("Orbelin", "OB", "Japonya", ("Televizyon", "Ses ve Kulaklık", "Dizüstü Bilgisayar")),
    BrandSpec("Kiranta", "KR", "Türkiye", ("Isıtıcı", "Küçük Ev Aletleri", "Klima", "Aksesuar")),
    BrandSpec("Dovresta", "DV", "Çin", ("Cep Telefonu", "Tablet", "Aksesuar", "Ses ve Kulaklık", "Elektrikli Süpürge")),
    BrandSpec("Yelmora", "YL", "Türkiye", ("Televizyon", "Aksesuar", "Isıtıcı")),
    BrandSpec("Pexaron", "PX", "Tayvan", ("Dizüstü Bilgisayar", "Tablet", "Aksesuar")),
    BrandSpec("Lindqar", "LQ", "Hollanda", ("Küçük Ev Aletleri", "Ses ve Kulaklık")),
    BrandSpec("Tarvelo", "TL", "Fransa", ("Küçük Ev Aletleri", "Isıtıcı")),
    BrandSpec("Kenvaro", "KV", "Çin", ("Cep Telefonu", "Dizüstü Bilgisayar", "Klima", "Televizyon")),
    BrandSpec("Brisanta", "BS", "İspanya", ("Ses ve Kulaklık", "Aksesuar")),
    BrandSpec("Sorvanti", "SV", "ABD", ("Cep Telefonu", "Dizüstü Bilgisayar", "Tablet"))
)

CAMPAIGNS: tuple[CampaignSpec, ...] = (
    CampaignSpec("Yeni Yıl İndirimi", Decimal("0.100"), date(2025, 1, 2), date(2025, 1, 12), None),
    CampaignSpec("Kış Isıtıcı Fırsatı", Decimal("0.150"), date(2025, 1, 13), date(2025, 2, 28), "Isıtıcı"),
    CampaignSpec("Sevgililer Günü Fırsatı", Decimal("0.080"), date(2025, 2, 7), date(2025, 2, 14), "Ses ve Kulaklık"),
    CampaignSpec("Bahar Temizliği", Decimal("0.120"), date(2025, 3, 15), date(2025, 4, 15), "Elektrikli Süpürge"),
    CampaignSpec("Anneler Günü İndirimi", Decimal("0.100"), date(2025, 5, 1), date(2025, 5, 11), "Küçük Ev Aletleri"),
    CampaignSpec("Yaz Klima Kampanyası", Decimal("0.120"), date(2025, 6, 1), date(2025, 7, 31), "Klima"),
    CampaignSpec("Babalar Günü İndirimi", Decimal("0.080"), date(2025, 6, 6), date(2025, 6, 15), "Cep Telefonu"),
    CampaignSpec("Okula Dönüş", Decimal("0.100"), date(2025, 8, 20), date(2025, 9, 20), "Dizüstü Bilgisayar"),
    CampaignSpec("Beyaz Eşya Haftası", Decimal("0.120"), date(2025, 10, 6), date(2025, 10, 12), "Buzdolabı"),
    CampaignSpec("Kasım İndirimi", Decimal("0.200"), date(2025, 11, 1), date(2025, 11, 30), None),
    CampaignSpec("Yıl Sonu Fırsatları", Decimal("0.100"), date(2025, 12, 15), date(2025, 12, 31), None)
)

PAYMENT_METHODS: tuple[PaymentMethodSpec, ...] = (
    PaymentMethodSpec("KK", "Kredi Kartı"),
    PaymentMethodSpec("BK", "Banka Kartı"),
    PaymentMethodSpec("NAKIT", "Nakit"),
    PaymentMethodSpec("KREDI", "Alışveriş Kredisi"),
    PaymentMethodSpec("HAVALE", "Havale/EFT"),
    PaymentMethodSpec("CEK", "Hediye Çeki"),
    PaymentMethodSpec("KAPIDA", "Kapıda Ödeme"),
    PaymentMethodSpec("PUAN", "Sadakat Puanı")
)

IN_STORE_PRIMARY_PAYMENT_WEIGHTS: dict[str, float] = {"KK": 0.58, "BK": 0.20, "NAKIT": 0.15, "KREDI": 0.06, "HAVALE": 0.01}
ONLINE_PRIMARY_PAYMENT_WEIGHTS: dict[str, float] = {"KK": 0.66, "BK": 0.12, "HAVALE": 0.07, "KAPIDA": 0.09, "KREDI": 0.06}
CREDIT_CARD_INSTALLMENTS: tuple[tuple[int, float], ...] = ((2, 0.10), (3, 0.30), (4, 0.10), (6, 0.25), (9, 0.15), (12, 0.10))
SHOPPING_LOAN_INSTALLMENTS: tuple[tuple[int, float], ...] = ((6, 0.20), (9, 0.15), (12, 0.35), (18, 0.15), (24, 0.15))
GIFT_VOUCHER_VALUES_TRY: tuple[int, ...] = (250, 500, 1000)
IN_STORE_RETURN_REASONS: tuple[str, ...] = ("Arızalı ürün", "Fikir değişikliği", "Beklentiyi karşılamadı")
ONLINE_RETURN_REASONS: tuple[str, ...] = ("Arızalı ürün", "Fikir değişikliği", "Beklentiyi karşılamadı", "Hasarlı teslimat", "Yanlış ürün gönderimi")
SEGMENT_WEIGHTS: dict[str, float] = {"Bireysel": 0.85, "Premium": 0.10, "Kurumsal": 0.05}
SEGMENT_ACTIVITY: dict[str, float] = {"Bireysel": 1.0, "Premium": 1.8, "Kurumsal": 1.4}
MONTHLY_INFLATION: tuple[float, ...] = (0.0, 0.023, 0.025, 0.030, 0.015, 0.014, 0.021, 0.020, 0.032, 0.025, 0.009, 0.010)
PHYSICAL_MONTHLY_TRAFFIC: tuple[float, ...] = (0.80, 0.75, 0.85, 0.90, 0.95, 1.00, 1.05, 1.00, 0.95, 0.95, 1.50, 1.25)
ONLINE_MONTHLY_TRAFFIC: tuple[float, ...] = (0.80, 0.75, 0.85, 0.90, 0.95, 0.95, 1.00, 0.95, 0.95, 1.00, 1.75, 1.30)
PHYSICAL_WEEKDAY_TRAFFIC: tuple[float, ...] = (0.85, 0.85, 0.90, 0.95, 1.10, 1.35, 1.20)
ONLINE_WEEKDAY_TRAFFIC: tuple[float, ...] = (1.05, 1.00, 1.00, 1.00, 0.95, 0.95, 1.10)
PHYSICAL_HOURLY_TRAFFIC: dict[int, float] = {10: 0.04, 11: 0.06, 12: 0.07, 13: 0.08, 14: 0.08, 15: 0.08, 16: 0.09, 17: 0.10, 18: 0.11, 19: 0.11, 20: 0.10, 21: 0.08}
ONLINE_HOURLY_TRAFFIC: dict[int, float] = {
    0: 0.020, 1: 0.012, 2: 0.008, 3: 0.006, 4: 0.005, 5: 0.006,
    6: 0.012, 7: 0.022, 8: 0.035, 9: 0.045, 10: 0.052, 11: 0.055,
    12: 0.058, 13: 0.057, 14: 0.055, 15: 0.054, 16: 0.054, 17: 0.056,
    18: 0.060, 19: 0.066, 20: 0.072, 21: 0.074, 22: 0.063, 23: 0.018
}
ASCII_FOLD = str.maketrans("çğıöşüÇĞİÖŞÜâîûÂÎÛ", "cgiosuCGIOSUaiuAIU")
NON_ALPHANUMERIC = re.compile(r"[^a-z0-9]")

def ascii_fold(text: str) -> str:
    return text.translate(ASCII_FOLD)

def slug(text: str) -> str:
    return NON_ALPHANUMERIC.sub("", ascii_fold(text).lower())

def days_of_year(year: int) -> list[date]:
    first_day = date(year, 1, 1)
    return [first_day + timedelta(days=offset) for offset in range((date(year + 1, 1, 1) - first_day).days)]

def random_date(rng: Generator, start: date, end: date) -> date:
    return start + timedelta(days=int(rng.integers(0, (end - start).days + 1)))

def price_point(cents: float) -> int:
    return math.ceil(round(cents) / 1000) * 1000 - 10

class PriceIndex:
    def __init__(self, monthly_inflation: tuple[float, ...] = MONTHLY_INFLATION) -> None:
        self._levels = list(accumulate(monthly_inflation, lambda level, rate: level * (1 + rate), initial=1.0))[1:]

    def unit_price_cents(self, list_price_cents: int, launched_on: date, sold_on: date) -> int:
        base_month = launched_on.month if launched_on.year == sold_on.year else 1
        ratio = self._levels[sold_on.month - 1] / self._levels[base_month - 1]
        return price_point(list_price_cents * ratio)

PHONE_FORMATS = ("+90 {area} {block} {pair} {last}", "0 ({area}) {block} {pair} {last}", "0{area} {block} {pair}{last}", "90{area}{block}{pair}{last}")
EMAIL_DOMAINS = ("example.com", "example.org")
NEW_PRODUCT_SHARE = 0.22
NEW_CUSTOMER_SHARE = 0.12

def phone_number(customer_id: int, format_index: int = 0) -> str:
    digits = f"000{customer_id:07d}"
    return PHONE_FORMATS[format_index].format(area=digits[:3], block=digits[3:6], pair=digits[6:8], last=digits[8:])

@dataclass(frozen=True)
class MasterData:
    regions: list[Region]
    cities: list[City]
    stores: list[Store]
    categories: list[Category]
    brands: list[Brand]
    products: list[Product]
    customers: list[Customer]
    campaigns: list[Campaign]
    payment_methods: list[PaymentMethod]
    category_specs: dict[int, CategorySpec]

class CatalogBuilder:
    def __init__(self, rng: Generator, categories: list[Category], brands: list[Brand]) -> None:
        self._rng = rng
        self._category_ids = {category.name: category.category_id for category in categories}
        self._brand_ids = {brand.name: brand.brand_id for brand in brands}
        self._used_names: set[str] = set()

    def build(self) -> list[Product]:
        products: list[Product] = []
        for spec in CATEGORIES:
            products.extend(self._category_products(spec, first_id=len(products) + 1))
        return products

    def _category_products(self, spec: CategorySpec, first_id: int) -> list[Product]:
        brands = [brand for brand in BRANDS if spec.name in brand.categories]
        low, high = math.log(spec.min_price), math.log(spec.max_price)
        products = []
        for offset, log_price in enumerate(self._rng.uniform(low, high, spec.product_count)):
            brand = brands[int(self._rng.integers(len(brands)))]
            line_index = min(int((log_price - low) / (high - low) * len(spec.model_lines)), len(spec.model_lines) - 1)
            name = self._unique_name(brand, spec.model_lines[line_index], line_index)
            list_price = money(price_point(math.exp(log_price) * 100))
            products.append(Product(first_id + offset, self._category_ids[spec.name], self._brand_ids[brand.name], name, list_price, self._launch_date()))
        return products

    def _unique_name(self, brand: BrandSpec, model_line: str, line_index: int) -> str:
        while True:
            name = f"{brand.name} {model_line} {brand.code}-{line_index + 1}{int(self._rng.integers(10, 100))}"
            if name not in self._used_names:
                self._used_names.add(name)
                return name

    def _launch_date(self) -> date:
        if self._rng.random() < NEW_PRODUCT_SHARE:
            return random_date(self._rng, date(2025, 1, 1), date(2025, 10, 31))
        return random_date(self._rng, date(2021, 1, 1), date(2024, 12, 31))

class CustomerBuilder:
    def __init__(self, rng: Generator, faker_seed: int, pool_size: int, cities: list[City], year: int) -> None:
        self._rng = rng
        self._faker = Faker("tr_TR")
        self._faker.seed_instance(faker_seed)
        self._pool_size = pool_size
        self._cities = cities
        self._year = year
        self._used_emails: set[str] = set()

    def build(self) -> list[Customer]:
        city_weights = [CUSTOMER_CITY_WEIGHTS[city.name] for city in self._cities]
        city_indexes = self._rng.choice(len(self._cities), size=self._pool_size, p=city_weights)
        segments = self._rng.choice(list(SEGMENT_WEIGHTS), size=self._pool_size, p=list(SEGMENT_WEIGHTS.values()))
        return [self._customer(index + 1, self._cities[city_index].city_id, str(segment)) for index, (city_index, segment) in enumerate(zip(city_indexes, segments))]

    def _customer(self, customer_id: int, city_id: int, segment: str) -> Customer:
        first_name, last_name = self._faker.first_name(), self._faker.last_name()
        email = self._email(customer_id, first_name, last_name)
        return Customer(customer_id, city_id, f"{first_name} {last_name}", email, phone_number(customer_id), segment, self._registration_date())

    def _email(self, customer_id: int, first_name: str, last_name: str) -> str:
        domain = EMAIL_DOMAINS[int(self._rng.random() < 0.3)]
        email = f"{slug(first_name)}.{slug(last_name)}@{domain}"
        if email in self._used_emails:
            email = f"{slug(first_name)}.{slug(last_name)}{customer_id}@{domain}"
        self._used_emails.add(email)
        return email

    def _registration_date(self) -> date:
        if self._rng.random() < NEW_CUSTOMER_SHARE:
            return random_date(self._rng, date(self._year, 1, 1), date(self._year, 12, 20))
        return random_date(self._rng, date(2016, 1, 1), date(self._year - 1, 12, 31))

class MasterDataBuilder:
    def __init__(self, settings: SimulationSettings, streams: RandomStreams) -> None:
        self._settings = settings
        self._streams = streams

    def build(self) -> MasterData:
        regions = [Region(index, name) for index, name in enumerate(sorted(set(REGION_BY_CITY.values())), start=1)]
        cities = self._cities(regions)
        categories = [Category(index, spec.name) for index, spec in enumerate(sorted(CATEGORIES, key=attrgetter("name")), start=1)]
        brands = [Brand(index, spec.name, spec.origin_country) for index, spec in enumerate(sorted(BRANDS, key=attrgetter("name")), start=1)]
        category_ids = {category.name: category.category_id for category in categories}
        return MasterData(
            regions=regions,
            cities=cities,
            stores=self._stores(cities),
            categories=categories,
            brands=brands,
            products=CatalogBuilder(self._streams.catalog, categories, brands).build(),
            customers=CustomerBuilder(self._streams.customers, self._streams.faker_seed, self._settings.customer_pool_size, cities, self._settings.year).build(),
            campaigns=self._campaigns(category_ids),
            payment_methods=[PaymentMethod(index, spec.code, spec.name) for index, spec in enumerate(sorted(PAYMENT_METHODS, key=attrgetter("code")), start=1)],
            category_specs={category_ids[spec.name]: spec for spec in CATEGORIES}
        )

    def _cities(self, regions: list[Region]) -> list[City]:
        region_ids = {region.name: region.region_id for region in regions}
        return [City(index, region_ids[REGION_BY_CITY[name]], name) for index, name in enumerate(sorted(REGION_BY_CITY), start=1)]

    def _stores(self, cities: list[City]) -> list[Store]:
        city_ids = {city.name: city.city_id for city in cities}
        return [Store(index, city_ids[spec.city], spec.name, spec.store_type, spec.opened_on, spec.floor_area_m2) for index, spec in enumerate(STORES, start=1)]

    def _campaigns(self, category_ids: dict[str, int]) -> list[Campaign]:
        specs = sorted(CAMPAIGNS, key=attrgetter("starts_on", "name"))
        return [Campaign(index, category_ids.get(spec.category), spec.name, spec.discount_rate, spec.starts_on, spec.ends_on) for index, spec in enumerate(specs, start=1)]