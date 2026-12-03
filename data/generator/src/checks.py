from dataclasses import dataclass
from pathlib import Path
from .database import Database
from .model import RetailDataset, column_names, row_values

RECONCILIATION_SCHEMA = "reconciliation"

@dataclass(frozen=True)
class CheckResult:
    name: str
    detail: str
    passed: bool

class ReconciliationCheck:
    def __init__(self, database: Database, dataset: RetailDataset, query_path: Path) -> None:
        self._database = database
        self._dataset = dataset
        self._query_path = query_path

    def run(self) -> list[CheckResult]:
        self._database.execute(f"CREATE SCHEMA {RECONCILIATION_SCHEMA}")
        try:
            self._load_ground_truth()
            rows = self._database.fetch_all(self._query_path.read_text(encoding="utf-8"))
        finally:
            self._database.execute(f"DROP SCHEMA {RECONCILIATION_SCHEMA} CASCADE")
        return [self._result(row) for row in rows]

    def _load_ground_truth(self) -> None:
        for table, (row_type, rows) in self._dataset.tables().items():
            columns = column_names(row_type)
            self._database.execute(f"CREATE TABLE {RECONCILIATION_SCHEMA}.{table} (LIKE retail.{table})")
            self._database.copy_rows(RECONCILIATION_SCHEMA, table, columns, (row_values(row, columns) for row in rows))

    def _result(self, row: dict[str, object]) -> CheckResult:
        detail = f"truth={row['truth_rows']} retail={row['retail_rows']} missing={row['missing_rows']} extra={row['extra_rows']}"
        return CheckResult(f"reconciliation.{row['table_name']}", detail, row["missing_rows"] == 0 and row["extra_rows"] == 0)

class RealismCheck:
    def __init__(self, database: Database, query_path: Path) -> None:
        self._database = database
        self._query_path = query_path

    def run(self) -> list[CheckResult]:
        rows = self._database.fetch_all(self._query_path.read_text(encoding="utf-8"))
        return [self._result(row) for row in rows]

    def _result(self, row: dict[str, object]) -> CheckResult:
        detail = f"{row['actual_value']} within [{row['minimum_value']}, {row['maximum_value']}]"
        return CheckResult(f"realism.{row['check_name']}", detail, bool(row["passed"]))