"""Store shipment routes, report fingerprints and telemetry time scales."""

from alembic import op

revision = "0003_revision"
down_revision = "0002_product_backlog"
branch_labels = None
depends_on = None

ROUTE_COLUMNS = (
    ("origin_lat", "double precision", -90, 90),
    ("origin_lon", "double precision", -180, 180),
    ("destination_lat", "double precision", -90, 90),
    ("destination_lon", "double precision", -180, 180),
    ("route_distance_km", "real", 0, 20000),
)


def upgrade() -> None:
    # A constant default is metadata-only for existing partitions in PostgreSQL.
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("ALTER TABLE readings ADD COLUMN time_scale real NOT NULL DEFAULT 1")
    op.execute("ALTER TABLE reports ADD COLUMN fingerprint text")
    columns = ", ".join(f"ADD COLUMN {name} {kind}" for name, kind, _, _ in ROUTE_COLUMNS)
    checks = ", ".join(
        f"ADD CONSTRAINT shipments_{name}_chk CHECK ({name} BETWEEN {lower} AND {upper})"
        for name, _, lower, upper in ROUTE_COLUMNS
    )
    op.execute(f"ALTER TABLE shipments {columns}, {checks}")


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    columns = ", ".join(f"DROP COLUMN {name}" for name, *_ in ROUTE_COLUMNS)
    op.execute(f"ALTER TABLE shipments {columns}")
    op.execute("ALTER TABLE reports DROP COLUMN fingerprint")
    op.execute("ALTER TABLE readings DROP COLUMN time_scale")
