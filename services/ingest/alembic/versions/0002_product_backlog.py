"""Support telemetry summaries, alert email and optional photo inference."""

from alembic import op

revision = "0002_product_backlog"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE readings ADD COLUMN sample_count integer NOT NULL DEFAULT 1 CHECK (sample_count BETWEEN 1 AND 65536)")
    op.execute("ALTER TABLE readings ADD COLUMN simulated boolean NOT NULL DEFAULT false")
    op.execute("ALTER TABLE alerts ADD COLUMN email_pending_at timestamptz")
    op.execute("ALTER TABLE alerts ALTER COLUMN email_pending_at SET DEFAULT now()")
    op.execute("CREATE INDEX alerts_email_pending_idx ON alerts (email_pending_at) WHERE email_pending_at IS NOT NULL AND severity IN ('warning', 'critical')")
    op.execute("ALTER TABLE devices ADD COLUMN last_alert_email_at timestamptz")
    op.execute("""
        ALTER TABLE fish_quality_checks
            ALTER COLUMN freshness_class DROP NOT NULL,
            ALTER COLUMN confidence DROP NOT NULL,
            ALTER COLUMN model_version DROP NOT NULL,
            ADD COLUMN low_confidence boolean,
            ADD CONSTRAINT fqc_classification_complete_chk CHECK (
                (freshness_class IS NULL AND confidence IS NULL AND model_version IS NULL AND low_confidence IS NULL)
                OR (freshness_class IS NOT NULL AND confidence IS NOT NULL AND model_version IS NOT NULL)
            )
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE fish_quality_checks
            DROP CONSTRAINT fqc_classification_complete_chk,
            DROP COLUMN low_confidence
    """)
    # The earlier schema cannot represent photos awaiting a validated model.
    op.execute("""
        ALTER TABLE fish_quality_checks
            ALTER COLUMN freshness_class SET NOT NULL,
            ALTER COLUMN confidence SET NOT NULL,
            ALTER COLUMN model_version SET NOT NULL
    """)
    op.execute("ALTER TABLE devices DROP COLUMN last_alert_email_at")
    op.execute("ALTER TABLE alerts DROP COLUMN email_pending_at")
    op.execute("ALTER TABLE readings DROP COLUMN simulated, DROP COLUMN sample_count")
