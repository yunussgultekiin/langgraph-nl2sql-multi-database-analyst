import logging
from .checks import CheckResult, RealismCheck, ReconciliationCheck
from .database import Database, RawExporter, RawTable, SeedDumper
from .er_diagram import ErDiagramRenderer, SchemaIntrospector
from .model import RetailDataset
from .settings import RandomStreams, Settings
from .simulation import RetailSimulator

RAW_SCHEMA_STEP = "01_raw.sql"
NORMALIZATION_STEPS = ("02_first_normal_form.sql", "03_second_normal_form.sql", "04_third_normal_form.sql", "05_constraints_and_indexes.sql", "06_roles_and_grants.sql")
RECONCILIATION_CHECK = "01_reconciliation.sql"
REALISM_CHECK = "02_realism.sql"
ER_DIAGRAMS = (("raw", "1_raw"), ("nf1", "2_first_normal_form"), ("nf2", "3_second_normal_form"), ("retail", "4_retail"))
logger = logging.getLogger(__name__)

class SeedBuildPipeline:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def run(self) -> None:
        streams = RandomStreams.from_seed(self._settings.simulation.seed)
        dataset = RetailSimulator(self._settings.simulation, streams).simulate()
        logger.info("simulated %s", ", ".join(f"{table}={len(rows)}" for table, (_, rows) in dataset.tables().items()))
        raw_tables = RawExporter(dataset, streams.anomalies).export()
        with Database(self._settings.database) as database:
            self._build_schemas(database, raw_tables)
            self._verify(database, dataset)
            seed_size = SeedDumper(self._settings.database, self._settings.seed_path).dump()
            logger.info("wrote %s (%.1f MiB)", self._settings.seed_path, seed_size / 1024 / 1024)
            self._render_diagrams(database)

    def _build_schemas(self, database: Database, raw_tables: list[RawTable]) -> None:
        database.execute_file(self._settings.sql_directory / RAW_SCHEMA_STEP)
        for table in raw_tables:
            database.copy_rows("raw", table.name, table.columns, table.rows)
            logger.info("loaded raw.%s (%d rows)", table.name, len(table.rows))
        for step in NORMALIZATION_STEPS:
            database.execute_file(self._settings.sql_directory / step)
            logger.info("ran sql/%s", step)

    def _verify(self, database: Database, dataset: RetailDataset) -> None:
        results = ReconciliationCheck(database, dataset, self._settings.checks_directory / RECONCILIATION_CHECK).run()
        results += RealismCheck(database, self._settings.checks_directory / REALISM_CHECK).run()
        for result in results:
            logger.info("%s %s: %s", "PASS" if result.passed else "FAIL", result.name, result.detail)
        failed = [result for result in results if not result.passed]
        if failed:
            raise SystemExit(f"{len(failed)} check(s) failed: {', '.join(self._names(failed))}; the seed was not written")
        logger.info("all %d checks passed", len(results))

    def _render_diagrams(self, database: Database) -> None:
        renderer = ErDiagramRenderer(SchemaIntrospector(database), self._settings.er_directory)
        for schema, file_stem in ER_DIAGRAMS:
            renderer.render(schema, file_stem)
            logger.info("rendered er/%s.svg and er/%s.png", file_stem, file_stem)

    def _names(self, results: list[CheckResult]) -> list[str]:
        return [result.name for result in results]

def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    SeedBuildPipeline(Settings.from_environment()).run()

if __name__ == "__main__":
    main()