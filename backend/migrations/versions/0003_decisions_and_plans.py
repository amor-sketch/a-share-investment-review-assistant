"""create versioned judgments, review tasks, plans, triggers and confirmations

Revision ID: 0003_decisions_and_plans
Revises: 0002_instruments_watchlist
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_decisions_and_plans"
down_revision: str | None = "0002_instruments_watchlist"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

review_task_status = postgresql.ENUM(
    "PENDING", "COMPLETED", "CANCELLED", name="review_task_status", create_type=False
)
plan_status = postgresql.ENUM(
    "ACTIVE", "TRIGGERED", "EXPIRED", "CANCELLED", name="plan_status", create_type=False
)
plan_version_status = postgresql.ENUM(
    "ACTIVE",
    "SUPERSEDED",
    "TRIGGERED",
    "EXPIRED",
    "CANCELLED",
    name="plan_version_status",
    create_type=False,
)
plan_action = postgresql.ENUM("BUY", "SELL", name="plan_action", create_type=False)
trigger_kind = postgresql.ENUM(
    "MANUAL", "PRICE_AT_OR_BELOW", "PRICE_AT_OR_ABOVE", name="trigger_kind", create_type=False
)
trigger_source = postgresql.ENUM("MANUAL", "SYSTEM", name="trigger_source", create_type=False)
trigger_status = postgresql.ENUM(
    "OPEN", "CONFIRMED", "DISMISSED", name="trigger_status", create_type=False
)
confirmation_decision = postgresql.ENUM(
    "PROCEED", "SKIP", name="confirmation_decision", create_type=False
)


def _user_fk() -> sa.Column:
    return sa.Column(
        "user_id",
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )


def _instrument_fk() -> sa.Column:
    return sa.Column(
        "instrument_id",
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("instruments.id", ondelete="RESTRICT"),
        nullable=False,
    )


def _enable_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {table_name}_owner_policy ON {table_name}
        USING (user_id::text = current_setting('app.current_user_id', true))
        WITH CHECK (user_id::text = current_setting('app.current_user_id', true))
        """
    )


def upgrade() -> None:
    bind = op.get_bind()
    for item in (
        review_task_status,
        plan_status,
        plan_version_status,
        plan_action,
        trigger_kind,
        trigger_source,
        trigger_status,
        confirmation_decision,
    ):
        item.create(bind, checkfirst=True)

    op.create_table(
        "judgments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _user_fk(),
        _instrument_fk(),
        sa.Column("thesis", sa.Text(), nullable=False, server_default=""),
        sa.Column("evidence_for", sa.Text(), nullable=False, server_default=""),
        sa.Column("evidence_against", sa.Text(), nullable=False, server_default=""),
        sa.Column("invalidation_conditions", sa.Text(), nullable=False, server_default=""),
        sa.Column("confidence", sa.Integer()),
        sa.Column("next_review_at", sa.DateTime(timezone=True)),
        sa.Column("draft_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("published_version_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "last_published_draft_version", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "instrument_id", name="uq_judgments_user_instrument"),
    )
    op.create_index("ix_judgments_user_id", "judgments", ["user_id"])
    op.create_index("ix_judgments_instrument_id", "judgments", ["instrument_id"])
    op.create_index("ix_judgments_user_updated", "judgments", ["user_id", "updated_at"])

    op.create_table(
        "judgment_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "judgment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("judgments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        _user_fk(),
        _instrument_fk(),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("thesis", sa.Text(), nullable=False),
        sa.Column("evidence_for", sa.Text(), nullable=False),
        sa.Column("evidence_against", sa.Text(), nullable=False),
        sa.Column("invalidation_conditions", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Integer(), nullable=False),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("change_reason", sa.Text()),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "judgment_id", "version_no", name="uq_judgment_versions_number"
        ),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name="uq_judgment_version_idempotency"
        ),
    )
    op.create_index("ix_judgment_versions_judgment_id", "judgment_versions", ["judgment_id"])
    op.create_index("ix_judgment_versions_user_id", "judgment_versions", ["user_id"])
    op.create_index(
        "ix_judgment_versions_instrument_id", "judgment_versions", ["instrument_id"]
    )
    op.create_index(
        "ix_judgment_versions_user_created",
        "judgment_versions",
        ["user_id", "created_at"],
    )

    op.create_table(
        "review_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _user_fk(),
        _instrument_fk(),
        sa.Column(
            "judgment_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("judgment_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", review_task_status, nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "judgment_version_id", name="uq_review_task_judgment_version"
        ),
    )
    op.create_index("ix_review_tasks_user_id", "review_tasks", ["user_id"])
    op.create_index("ix_review_tasks_instrument_id", "review_tasks", ["instrument_id"])
    op.create_index(
        "ix_review_tasks_user_status_due",
        "review_tasks",
        ["user_id", "status", "due_at"],
    )

    op.create_table(
        "action_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _user_fk(),
        _instrument_fk(),
        sa.Column("current_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", plan_status, nullable=False),
        sa.Column("creation_idempotency_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id", "creation_idempotency_key", name="uq_plan_creation_idempotency"
        ),
    )
    op.create_index("ix_action_plans_user_id", "action_plans", ["user_id"])
    op.create_index("ix_action_plans_instrument_id", "action_plans", ["instrument_id"])
    op.create_index(
        "ix_action_plans_user_instrument_status",
        "action_plans",
        ["user_id", "instrument_id", "status"],
    )

    op.create_table(
        "action_plan_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("action_plans.id", ondelete="CASCADE"),
            nullable=False,
        ),
        _user_fk(),
        _instrument_fk(),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("status", plan_version_status, nullable=False),
        sa.Column("action", plan_action, nullable=False),
        sa.Column("trigger_kind", trigger_kind, nullable=False),
        sa.Column("trigger_price", sa.Numeric(20, 6)),
        sa.Column("planned_quantity", sa.Numeric(20, 6)),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("preconditions", sa.Text(), nullable=False),
        sa.Column("risk_controls", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("change_reason", sa.Text()),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("superseded_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("plan_id", "version_no", name="uq_action_plan_versions_number"),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name="uq_plan_version_idempotency"
        ),
    )
    op.create_index("ix_action_plan_versions_plan_id", "action_plan_versions", ["plan_id"])
    op.create_index("ix_action_plan_versions_user_id", "action_plan_versions", ["user_id"])
    op.create_index(
        "ix_action_plan_versions_instrument_id",
        "action_plan_versions",
        ["instrument_id"],
    )
    op.create_index(
        "ix_action_plan_versions_user_created",
        "action_plan_versions",
        ["user_id", "created_at"],
    )

    op.create_table(
        "plan_triggers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _user_fk(),
        _instrument_fk(),
        sa.Column(
            "plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("action_plans.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "plan_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("action_plan_versions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("source", trigger_source, nullable=False),
        sa.Column("status", trigger_status, nullable=False),
        sa.Column("observed_price", sa.Numeric(20, 6)),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name="uq_plan_trigger_idempotency"
        ),
    )
    op.create_index("ix_plan_triggers_user_id", "plan_triggers", ["user_id"])
    op.create_index("ix_plan_triggers_instrument_id", "plan_triggers", ["instrument_id"])
    op.create_index("ix_plan_triggers_plan_id", "plan_triggers", ["plan_id"])
    op.create_index("ix_plan_triggers_plan_version_id", "plan_triggers", ["plan_version_id"])
    op.create_index(
        "ix_plan_triggers_user_status_created",
        "plan_triggers",
        ["user_id", "status", "created_at"],
    )
    op.create_index(
        "uq_plan_triggers_open_version",
        "plan_triggers",
        ["plan_version_id"],
        unique=True,
        postgresql_where=sa.text("status = 'OPEN'"),
    )

    op.create_table(
        "pre_action_confirmations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _user_fk(),
        sa.Column(
            "trigger_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("plan_triggers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("decision", confirmation_decision, nullable=False),
        sa.Column("checklist", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("trigger_id", name="uq_pre_action_confirmation_trigger"),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name="uq_confirmation_idempotency"
        ),
    )
    op.create_index(
        "ix_pre_action_confirmations_user_id",
        "pre_action_confirmations",
        ["user_id"],
    )

    for table in (
        "judgments",
        "judgment_versions",
        "review_tasks",
        "action_plans",
        "action_plan_versions",
        "plan_triggers",
        "pre_action_confirmations",
    ):
        _enable_rls(table)

    op.execute(
        """
        CREATE FUNCTION block_judgment_version_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'judgment versions are immutable';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER judgment_versions_immutable
        BEFORE UPDATE ON judgment_versions
        FOR EACH ROW EXECUTE FUNCTION block_judgment_version_mutation()
        """
    )
    op.execute(
        """
        CREATE FUNCTION protect_plan_version_content()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.plan_id IS DISTINCT FROM OLD.plan_id
             OR NEW.user_id IS DISTINCT FROM OLD.user_id
             OR NEW.instrument_id IS DISTINCT FROM OLD.instrument_id
             OR NEW.version_no IS DISTINCT FROM OLD.version_no
             OR NEW.action IS DISTINCT FROM OLD.action
             OR NEW.trigger_kind IS DISTINCT FROM OLD.trigger_kind
             OR NEW.trigger_price IS DISTINCT FROM OLD.trigger_price
             OR NEW.planned_quantity IS DISTINCT FROM OLD.planned_quantity
             OR NEW.rationale IS DISTINCT FROM OLD.rationale
             OR NEW.preconditions IS DISTINCT FROM OLD.preconditions
             OR NEW.risk_controls IS DISTINCT FROM OLD.risk_controls
             OR NEW.valid_from IS DISTINCT FROM OLD.valid_from
             OR NEW.valid_until IS DISTINCT FROM OLD.valid_until
             OR NEW.change_reason IS DISTINCT FROM OLD.change_reason
             OR NEW.idempotency_key IS DISTINCT FROM OLD.idempotency_key
             OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
            RAISE EXCEPTION 'plan version content is immutable';
          END IF;
          RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER action_plan_versions_protect_content
        BEFORE UPDATE ON action_plan_versions
        FOR EACH ROW EXECUTE FUNCTION protect_plan_version_content()
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS action_plan_versions_protect_content ON action_plan_versions"
    )
    op.execute("DROP FUNCTION IF EXISTS protect_plan_version_content")
    op.execute("DROP TRIGGER IF EXISTS judgment_versions_immutable ON judgment_versions")
    op.execute("DROP FUNCTION IF EXISTS block_judgment_version_mutation")
    for table in (
        "pre_action_confirmations",
        "plan_triggers",
        "action_plan_versions",
        "action_plans",
        "review_tasks",
        "judgment_versions",
        "judgments",
    ):
        op.drop_table(table)
    for item in (
        confirmation_decision,
        trigger_status,
        trigger_source,
        trigger_kind,
        plan_action,
        plan_version_status,
        plan_status,
        review_task_status,
    ):
        item.drop(op.get_bind(), checkfirst=True)
