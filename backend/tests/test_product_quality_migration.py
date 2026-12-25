import importlib.util
from pathlib import Path
from unittest.mock import patch

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine

MIGRATION_FILE = (
    Path(__file__).parents[1]
    / "alembic"
    / "versions"
    / "0015_product_quality_and_packaging.py"
)


def load_migration():
    spec = importlib.util.spec_from_file_location("product_quality_migration", MIGRATION_FILE)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def run_migration(connection, migration, direction: str) -> None:
    operations = Operations(MigrationContext.configure(connection))
    with patch.object(migration, "op", operations):
        getattr(migration, direction)()


def test_quality_migration_preserves_existing_data_and_guards_downgrade() -> None:
    engine = create_engine("sqlite+pysqlite://")
    migration = load_migration()
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE products (id INTEGER PRIMARY KEY, quality_information TEXT)"
        )
        connection.exec_driver_sql(
            "INSERT INTO products (id, quality_information) VALUES (1, 'legacy quality note')"
        )

        run_migration(connection, migration, "upgrade")

        row = connection.execute(
            sa.text(
                "SELECT quality_information, product_quality, net_weight, "
                "packaging_information FROM products WHERE id=1"
            )
        ).one()
        assert row == ("legacy quality note", None, None, None)
        for quality in ("premium", "high", "standard", "low", "poor"):
            connection.execute(
                sa.text("UPDATE products SET product_quality=:quality WHERE id=1"),
                {"quality": quality},
            )
        with connection.begin_nested(), pytest.raises(sa.exc.IntegrityError):
            connection.execute(
                sa.text("UPDATE products SET product_quality='unlisted' WHERE id=1")
            )

    with engine.begin() as connection:
        connection.execute(
            sa.text(
                "UPDATE products SET product_quality='premium', net_weight='250 g', "
                "packaging_information='sealed' WHERE id=1"
            )
        )
        with pytest.raises(RuntimeError, match="Refusing to discard populated"):
            run_migration(connection, migration, "downgrade")
        connection.execute(
            sa.text(
                "UPDATE products SET product_quality=NULL, net_weight=NULL, "
                "packaging_information=NULL WHERE id=1"
            )
        )
        run_migration(connection, migration, "downgrade")
        assert connection.execute(
            sa.text("SELECT quality_information FROM products WHERE id=1")
        ).scalar_one() == "legacy quality note"
    engine.dispose()
