import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv
from numpy.random import Generator, SeedSequence, default_rng

PACKAGE_ROOT = Path(__file__).resolve().parent.parent

@dataclass(frozen=True)
class SimulationSettings:
    seed: int
    target_receipts: int
    online_receipt_share: float
    customer_pool_size: int
    year: int = 2025

@dataclass(frozen=True)
class DatabaseSettings:
    host: str
    port: int
    name: str
    user: str
    password: str

    def connection_parameters(self) -> dict[str, str | int]:
        return {"host": self.host, "port": self.port, "dbname": self.name, "user": self.user, "password": self.password}

    def libpq_environment(self) -> dict[str, str]:
        return {"PGHOST": self.host, "PGPORT": str(self.port), "PGDATABASE": self.name, "PGUSER": self.user, "PGPASSWORD": self.password}

@dataclass(frozen=True)
class Settings:
    simulation: SimulationSettings
    database: DatabaseSettings
    seed_path: Path
    er_directory: Path
    sql_directory: Path
    checks_directory: Path

    @classmethod
    def from_environment(cls) -> Settings:
        load_dotenv()
        simulation = SimulationSettings(
            seed=int(required("SIM_SEED")),
            target_receipts=int(required("SIM_TARGET_RECEIPTS")),
            online_receipt_share=float(required("SIM_ONLINE_RECEIPT_SHARE")),
            customer_pool_size=int(required("SIM_CUSTOMER_POOL_SIZE"))
        )
        database = DatabaseSettings(
            host=required("BUILD_DB_HOST"),
            port=int(required("BUILD_DB_PORT")),
            name=required("BUILD_DB_NAME"),
            user=required("BUILD_DB_USER"),
            password=required("BUILD_DB_PASSWORD")
        )
        return cls(
            simulation=simulation,
            database=database,
            seed_path=Path(required("SEED_PATH")),
            er_directory=Path(required("ER_DIRECTORY")),
            sql_directory=PACKAGE_ROOT / "sql",
            checks_directory=PACKAGE_ROOT / "checks"
        )

def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"environment variable {name} is required")
    return value

@dataclass(frozen=True)
class RandomStreams:
    catalog: Generator
    customers: Generator
    traffic: Generator
    baskets: Generator
    payments: Generator
    returns: Generator
    anomalies: Generator
    faker_seed: int

    @classmethod
    def from_seed(cls, seed: int) -> RandomStreams:
        sequence = SeedSequence(seed)
        generators = [default_rng(child) for child in sequence.spawn(7)]
        return cls(*generators, faker_seed=int(sequence.generate_state(1)[0]))