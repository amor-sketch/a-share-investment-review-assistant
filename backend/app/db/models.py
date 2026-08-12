import enum
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


class UserStatus(enum.StrEnum):
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    DELETED = "DELETED"


class Exchange(enum.StrEnum):
    SSE = "SSE"
    SZSE = "SZSE"


class SecurityType(enum.StrEnum):
    STOCK = "STOCK"
    ETF = "ETF"


class Board(enum.StrEnum):
    MAIN = "MAIN"
    CHINEXT = "CHINEXT"
    STAR = "STAR"


class InstrumentStatus(enum.StrEnum):
    LISTED = "LISTED"
    SUSPENDED = "SUSPENDED"
    DELISTED = "DELISTED"


class WatchStatus(enum.StrEnum):
    WATCHING = "WATCHING"
    RESEARCHING = "RESEARCHING"
    READY = "READY"
    PAUSED = "PAUSED"


class ReviewTaskStatus(enum.StrEnum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class PlanStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    TRIGGERED = "TRIGGERED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class PlanVersionStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"
    TRIGGERED = "TRIGGERED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class PlanAction(enum.StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class TriggerKind(enum.StrEnum):
    MANUAL = "MANUAL"
    PRICE_AT_OR_BELOW = "PRICE_AT_OR_BELOW"
    PRICE_AT_OR_ABOVE = "PRICE_AT_OR_ABOVE"


class TriggerSource(enum.StrEnum):
    MANUAL = "MANUAL"
    SYSTEM = "SYSTEM"


class TriggerStatus(enum.StrEnum):
    OPEN = "OPEN"
    CONFIRMED = "CONFIRMED"
    DISMISSED = "DISMISSED"


class ConfirmationDecision(enum.StrEnum):
    PROCEED = "PROCEED"
    SKIP = "SKIP"


class AccountStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class TradeSide(enum.StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class TradeSource(enum.StrEnum):
    MANUAL = "MANUAL"
    CSV = "CSV"
    BROKER = "BROKER"


class CashEntryType(enum.StrEnum):
    DEPOSIT = "DEPOSIT"
    WITHDRAWAL = "WITHDRAWAL"
    TRADE_GROSS = "TRADE_GROSS"
    COMMISSION = "COMMISSION"
    TRANSFER_FEE = "TRANSFER_FEE"
    STAMP_DUTY = "STAMP_DUTY"
    OTHER_FEE = "OTHER_FEE"
    DIVIDEND = "DIVIDEND"
    REVERSAL = "REVERSAL"


class FeeKind(enum.StrEnum):
    STAMP_DUTY = "STAMP_DUTY"
    TRANSFER_FEE = "TRANSFER_FEE"


class CompanyActionType(enum.StrEnum):
    CASH_DIVIDEND = "CASH_DIVIDEND"
    STOCK_DIVIDEND = "STOCK_DIVIDEND"
    SPLIT = "SPLIT"


class InvestmentCycleStatus(enum.StrEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    VOID = "VOID"


class ImportStatus(enum.StrEnum):
    UPLOADED = "UPLOADED"
    PREVIEWED = "PREVIEWED"
    CONFIRMED = "CONFIRMED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ImportRowStatus(enum.StrEnum):
    VALID = "VALID"
    DUPLICATE = "DUPLICATE"
    ERROR = "ERROR"
    IMPORTED = "IMPORTED"


class NotificationStatus(enum.StrEnum):
    UNREAD = "UNREAD"
    READ = "READ"


class EmailDeliveryStatus(enum.StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"


class DataSourceCategory(enum.StrEnum):
    MARKET = "MARKET"
    AI = "AI"


class DataSourceHealth(enum.StrEnum):
    DISABLED = "DISABLED"
    READY = "READY"
    ERROR = "ERROR"


class MarketSyncKind(enum.StrEnum):
    INSTRUMENTS = "INSTRUMENTS"
    CALENDAR = "CALENDAR"
    DAILY_BARS = "DAILY_BARS"


class MarketSyncStatus(enum.StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class ListingStage(enum.StrEnum):
    INITIAL = "INITIAL"
    NORMAL = "NORMAL"


class AiGenerationStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"


class BrokerConnectionStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    DISCONNECTED = "DISCONNECTED"
    ERROR = "ERROR"


class BrokerSyncStatus(enum.StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class OpportunityStatus(enum.StrEnum):
    INBOX = "INBOX"
    RESEARCHING = "RESEARCHING"
    WAITING = "WAITING"
    READY = "READY"
    PAUSED = "PAUSED"
    REJECTED = "REJECTED"


class OpportunityTrack(enum.StrEnum):
    WAITING_PRICE = "WAITING_PRICE"
    LONG_TERM = "LONG_TERM"


class DailyTaskStatus(enum.StrEnum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    SKIPPED = "SKIPPED"


class ExecutionReviewStatus(enum.StrEnum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"


class OperatingReviewPeriod(enum.StrEnum):
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"


class InvestmentMemoryNoteKind(enum.StrEnum):
    IDEA = "IDEA"
    QUESTION = "QUESTION"
    OBSERVATION = "OBSERVATION"
    TO_VERIFY = "TO_VERIFY"


class InvestmentMemoryNoteStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class ReconciliationStatus(enum.StrEnum):
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"


class PortfolioRole(enum.StrEnum):
    FORWARD = "FORWARD"
    MIDFIELD = "MIDFIELD"
    DEFENSE = "DEFENSE"


class PositionPlanLevelStatus(enum.StrEnum):
    UNTRIGGERED = "UNTRIGGERED"
    TRIGGERED = "TRIGGERED"
    EXECUTED = "EXECUTED"
    IGNORED = "IGNORED"


class RealtimeQuoteStatus(enum.StrEnum):
    LIVE = "LIVE"
    CLOSED = "CLOSED"
    STALE = "STALE"
    MISSING = "MISSING"


class AccountVerificationStatus(enum.StrEnum):
    VERIFIED = "VERIFIED"
    MISMATCH = "MISMATCH"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(512))
    status: Mapped[UserStatus] = mapped_column(
        Enum(UserStatus, name="user_status"), default=UserStatus.PENDING_VERIFICATION
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    sessions: Mapped[list["UserSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserSession(Base):
    __tablename__ = "user_sessions"
    __table_args__ = (Index("ix_user_sessions_user_active", "user_id", "revoked_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    refresh_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_agent: Mapped[str | None] = mapped_column(String(512))
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="sessions")


class EmailVerificationToken(Base):
    __tablename__ = "email_verification_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_actor_created", "actor_user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    action: Mapped[str] = mapped_column(String(120))
    object_type: Mapped[str] = mapped_column(String(120))
    object_id: Mapped[str | None] = mapped_column(String(120))
    request_id: Mapped[str | None] = mapped_column(String(120))
    result: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Instrument(Base):
    __tablename__ = "instruments"
    __table_args__ = (
        UniqueConstraint("exchange", "symbol", name="uq_instruments_exchange_symbol"),
        Index("ix_instruments_name", "name"),
        Index("ix_instruments_search", "symbol", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    exchange: Mapped[Exchange] = mapped_column(Enum(Exchange, name="exchange"))
    symbol: Mapped[str] = mapped_column(String(12))
    canonical_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    pinyin: Mapped[str] = mapped_column(String(240), default="")
    security_type: Mapped[SecurityType] = mapped_column(Enum(SecurityType, name="security_type"))
    board: Mapped[Board] = mapped_column(Enum(Board, name="instrument_board"))
    status: Mapped[InstrumentStatus] = mapped_column(
        Enum(InstrumentStatus, name="instrument_status"),
        default=InstrumentStatus.LISTED,
    )
    currency: Mapped[str] = mapped_column(String(3), default="CNY")
    lot_size: Mapped[int] = mapped_column(Integer, default=100)
    price_tick: Mapped[str] = mapped_column(String(24), default="0.01")
    settlement_cycle: Mapped[int] = mapped_column(Integer, default=1)
    is_st: Mapped[bool] = mapped_column(Boolean, default=False)
    listed_on: Mapped[date | None] = mapped_column(Date)
    delisted_on: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(40), default="SYSTEM")
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    __table_args__ = (
        UniqueConstraint("user_id", "instrument_id", name="uq_watchlist_user_instrument"),
        Index("ix_watchlist_user_status_order", "user_id", "status", "sort_order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[WatchStatus] = mapped_column(
        Enum(WatchStatus, name="watch_status"), default=WatchStatus.WATCHING
    )
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list)
    note: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    instrument: Mapped[Instrument] = relationship()


class Judgment(Base):
    __tablename__ = "judgments"
    __table_args__ = (
        UniqueConstraint("user_id", "instrument_id", name="uq_judgments_user_instrument"),
        Index("ix_judgments_user_updated", "user_id", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    thesis: Mapped[str] = mapped_column(Text, default="")
    evidence_for: Mapped[str] = mapped_column(Text, default="")
    evidence_against: Mapped[str] = mapped_column(Text, default="")
    invalidation_conditions: Mapped[str] = mapped_column(Text, default="")
    confidence: Mapped[int | None] = mapped_column(Integer)
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    draft_version: Mapped[int] = mapped_column(Integer, default=1)
    published_version_count: Mapped[int] = mapped_column(Integer, default=0)
    last_published_draft_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    instrument: Mapped[Instrument] = relationship()
    versions: Mapped[list["JudgmentVersion"]] = relationship(
        back_populates="judgment", order_by="JudgmentVersion.version_no"
    )


class JudgmentVersion(Base):
    __tablename__ = "judgment_versions"
    __table_args__ = (
        UniqueConstraint("judgment_id", "version_no", name="uq_judgment_versions_number"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_judgment_version_idempotency"),
        Index("ix_judgment_versions_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    judgment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("judgments.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    version_no: Mapped[int] = mapped_column(Integer)
    thesis: Mapped[str] = mapped_column(Text)
    evidence_for: Mapped[str] = mapped_column(Text)
    evidence_against: Mapped[str] = mapped_column(Text)
    invalidation_conditions: Mapped[str] = mapped_column(Text)
    confidence: Mapped[int] = mapped_column(Integer)
    next_review_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    change_reason: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    judgment: Mapped[Judgment] = relationship(back_populates="versions")


class ReviewTask(Base):
    __tablename__ = "review_tasks"
    __table_args__ = (
        UniqueConstraint("judgment_version_id", name="uq_review_task_judgment_version"),
        Index("ix_review_tasks_user_status_due", "user_id", "status", "due_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    judgment_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("judgment_versions.id", ondelete="CASCADE"),
        unique=True,
    )
    status: Mapped[ReviewTaskStatus] = mapped_column(
        Enum(ReviewTaskStatus, name="review_task_status"),
        default=ReviewTaskStatus.PENDING,
    )
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    instrument: Mapped[Instrument] = relationship()


class ActionPlan(Base):
    __tablename__ = "action_plans"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "creation_idempotency_key",
            name="uq_plan_creation_idempotency",
        ),
        Index("ix_action_plans_user_instrument_status", "user_id", "instrument_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[PlanStatus] = mapped_column(
        Enum(PlanStatus, name="plan_status"), default=PlanStatus.ACTIVE
    )
    creation_idempotency_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    instrument: Mapped[Instrument] = relationship()
    versions: Mapped[list["ActionPlanVersion"]] = relationship(
        back_populates="plan", order_by="ActionPlanVersion.version_no"
    )


class ActionPlanVersion(Base):
    __tablename__ = "action_plan_versions"
    __table_args__ = (
        UniqueConstraint("plan_id", "version_no", name="uq_action_plan_versions_number"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_plan_version_idempotency"),
        Index("ix_action_plan_versions_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("action_plans.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    version_no: Mapped[int] = mapped_column(Integer)
    status: Mapped[PlanVersionStatus] = mapped_column(
        Enum(PlanVersionStatus, name="plan_version_status")
    )
    action: Mapped[PlanAction] = mapped_column(Enum(PlanAction, name="plan_action"))
    trigger_kind: Mapped[TriggerKind] = mapped_column(Enum(TriggerKind, name="trigger_kind"))
    trigger_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    planned_quantity: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    rationale: Mapped[str] = mapped_column(Text)
    preconditions: Mapped[str] = mapped_column(Text)
    risk_controls: Mapped[str] = mapped_column(Text)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    change_reason: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    plan: Mapped[ActionPlan] = relationship(back_populates="versions")


class PlanTrigger(Base):
    __tablename__ = "plan_triggers"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_plan_trigger_idempotency"),
        Index("ix_plan_triggers_user_status_created", "user_id", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("action_plans.id", ondelete="CASCADE"), index=True
    )
    plan_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("action_plan_versions.id", ondelete="RESTRICT"), index=True
    )
    position_plan_level_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stock_position_plan_level_versions.id", ondelete="SET NULL"),
        index=True,
    )
    source: Mapped[TriggerSource] = mapped_column(Enum(TriggerSource, name="trigger_source"))
    status: Mapped[TriggerStatus] = mapped_column(
        Enum(TriggerStatus, name="trigger_status"), default=TriggerStatus.OPEN
    )
    observed_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    idempotency_key: Mapped[str] = mapped_column(String(120))
    triggered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    instrument: Mapped[Instrument] = relationship()
    plan_version: Mapped[ActionPlanVersion] = relationship()


class PreActionConfirmation(Base):
    __tablename__ = "pre_action_confirmations"
    __table_args__ = (
        UniqueConstraint("trigger_id", name="uq_pre_action_confirmation_trigger"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_confirmation_idempotency"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    trigger_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("plan_triggers.id", ondelete="CASCADE"), unique=True
    )
    decision: Mapped[ConfirmationDecision] = mapped_column(
        Enum(ConfirmationDecision, name="confirmation_decision")
    )
    checklist: Mapped[dict[str, bool]] = mapped_column(JSONB)
    note: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_accounts_user_name"),
        Index("ix_accounts_user_status", "user_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3), default="CNY")
    status: Mapped[AccountStatus] = mapped_column(
        Enum(AccountStatus, name="account_status"), default=AccountStatus.ACTIVE
    )
    commission_rate: Mapped[Decimal] = mapped_column(Numeric(12, 8))
    minimum_commission: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class AccountOpeningSnapshot(Base):
    __tablename__ = "account_opening_snapshots"
    __table_args__ = (
        UniqueConstraint("account_id", name="uq_account_opening_snapshot_account"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_account_opening_snapshot_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), unique=True
    )
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cash_balance: Mapped[Decimal] = mapped_column(Numeric(24, 6))
    idempotency_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    positions: Mapped[list["AccountOpeningPosition"]] = relationship(
        back_populates="snapshot", order_by="AccountOpeningPosition.instrument_id"
    )


class AccountOpeningPosition(Base):
    __tablename__ = "account_opening_positions"
    __table_args__ = (
        UniqueConstraint(
            "snapshot_id", "instrument_id", name="uq_account_opening_position_instrument"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("account_opening_snapshots.id", ondelete="CASCADE"),
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    sellable_quantity: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    average_cost: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    snapshot: Mapped[AccountOpeningSnapshot] = relationship(back_populates="positions")
    instrument: Mapped["Instrument"] = relationship()


class AccountVerification(Base):
    __tablename__ = "account_verifications"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_account_verification_key"),
        Index("ix_account_verifications_account_time", "account_id", "as_of"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reported_cash: Mapped[Decimal] = mapped_column(Numeric(24, 6))
    status: Mapped[AccountVerificationStatus] = mapped_column(
        Enum(AccountVerificationStatus, name="account_verification_status")
    )
    difference_count: Mapped[int] = mapped_column(Integer, default=0)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    positions: Mapped[list["AccountVerificationPosition"]] = relationship(
        back_populates="verification", order_by="AccountVerificationPosition.instrument_id"
    )


class AccountVerificationPosition(Base):
    __tablename__ = "account_verification_positions"
    __table_args__ = (
        UniqueConstraint(
            "verification_id", "instrument_id", name="uq_account_verification_position"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    verification_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("account_verifications.id", ondelete="CASCADE"),
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    reported_quantity: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    reported_sellable_quantity: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    reported_average_cost: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    verification: Mapped[AccountVerification] = relationship(back_populates="positions")
    instrument: Mapped["Instrument"] = relationship()


class StatutoryFeeRule(Base):
    __tablename__ = "statutory_fee_rules"
    __table_args__ = (
        UniqueConstraint(
            "fee_kind",
            "security_type",
            "side",
            "effective_from",
            name="uq_fee_rule_effective",
        ),
        Index("ix_fee_rules_lookup", "fee_kind", "security_type", "side", "effective_from"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fee_kind: Mapped[FeeKind] = mapped_column(Enum(FeeKind, name="fee_kind"))
    security_type: Mapped[SecurityType] = mapped_column(Enum(SecurityType, name="security_type"))
    side: Mapped[TradeSide] = mapped_column(Enum(TradeSide, name="trade_side"))
    rate: Mapped[Decimal] = mapped_column(Numeric(16, 10))
    effective_from: Mapped[date] = mapped_column(Date)
    effective_until: Mapped[date | None] = mapped_column(Date)
    source_name: Mapped[str] = mapped_column(String(240))
    source_url: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Trade(Base):
    __tablename__ = "trades"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_trade_idempotency"),
        Index("ix_trades_account_time", "account_id", "executed_at", "id"),
        Index("ix_trades_user_instrument_time", "user_id", "instrument_id", "executed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    confirmation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pre_action_confirmations.id", ondelete="SET NULL"),
        index=True,
    )
    side: Mapped[TradeSide] = mapped_column(Enum(TradeSide, name="trade_side"))
    source: Mapped[TradeSource] = mapped_column(Enum(TradeSource, name="trade_source"))
    trade_date: Mapped[date] = mapped_column(Date)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    price: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    quantity: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(24, 6))
    commission: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    transfer_fee: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    stamp_duty: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    other_fee: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    total_fees: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    net_cash_amount: Mapped[Decimal] = mapped_column(Numeric(24, 6))
    fees_estimated: Mapped[bool] = mapped_column(Boolean)
    fee_rule_snapshot: Mapped[dict[str, str]] = mapped_column(JSONB)
    external_ref: Mapped[str | None] = mapped_column(String(240))
    idempotency_key: Mapped[str] = mapped_column(String(120))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    instrument: Mapped[Instrument] = relationship()


class TradeReversal(Base):
    __tablename__ = "trade_reversals"
    __table_args__ = (
        UniqueConstraint("trade_id", name="uq_trade_reversal_trade"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_trade_reversal_idempotency"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    trade_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE"), unique=True
    )
    reason: Mapped[str] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    reversed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CashLedgerEntry(Base):
    __tablename__ = "cash_ledger_entries"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_cash_entry_idempotency"),
        Index("ix_cash_entries_account_time", "account_id", "occurred_at", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    trade_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE"), index=True
    )
    reversal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trade_reversals.id", ondelete="CASCADE"), index=True
    )
    company_action_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("account_company_actions.id", ondelete="CASCADE"),
        index=True,
    )
    entry_type: Mapped[CashEntryType] = mapped_column(Enum(CashEntryType, name="cash_entry_type"))
    amount: Mapped[Decimal] = mapped_column(Numeric(24, 6))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    description: Mapped[str] = mapped_column(String(500))
    idempotency_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AccountCompanyAction(Base):
    __tablename__ = "account_company_actions"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_company_action_idempotency"),
        Index("ix_company_actions_account_time", "account_id", "effective_at", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    action_type: Mapped[CompanyActionType] = mapped_column(
        Enum(CompanyActionType, name="company_action_type")
    )
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cash_amount: Mapped[Decimal] = mapped_column(Numeric(24, 6), default=Decimal("0"))
    share_quantity: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=Decimal("0"))
    source_ref: Mapped[str | None] = mapped_column(String(500))
    note: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    instrument: Mapped[Instrument] = relationship()


class PositionProjection(Base):
    __tablename__ = "position_projections"
    __table_args__ = (
        UniqueConstraint("account_id", "instrument_id", name="uq_position_account_instrument"),
        Index("ix_positions_user_account", "user_id", "account_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=Decimal("0"))
    total_cost: Mapped[Decimal] = mapped_column(Numeric(24, 6), default=Decimal("0"))
    average_cost: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=Decimal("0"))
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(24, 6), default=Decimal("0"))
    dividend_income: Mapped[Decimal] = mapped_column(Numeric(24, 6), default=Decimal("0"))
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    instrument: Mapped[Instrument] = relationship()


class PositionLot(Base):
    __tablename__ = "position_lots"
    __table_args__ = (
        UniqueConstraint("source_type", "source_id", name="uq_position_lot_source"),
        Index(
            "ix_position_lots_account_instrument_sellable",
            "account_id",
            "instrument_id",
            "sellable_on",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    source_type: Mapped[str] = mapped_column(String(40))
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    acquired_on: Mapped[date] = mapped_column(Date)
    sellable_on: Mapped[date] = mapped_column(Date)
    original_quantity: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    remaining_quantity: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class InvestmentCycle(Base):
    __tablename__ = "investment_cycles"
    __table_args__ = (
        UniqueConstraint(
            "account_id", "instrument_id", "cycle_no", name="uq_investment_cycle_number"
        ),
        Index(
            "ix_investment_cycles_user_status",
            "user_id",
            "status",
            "closed_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    cycle_no: Mapped[int] = mapped_column(Integer)
    status: Mapped[InvestmentCycleStatus] = mapped_column(
        Enum(InvestmentCycleStatus, name="investment_cycle_status")
    )
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    opening_trade_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE")
    )
    opening_position_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("account_opening_positions.id", ondelete="RESTRICT"),
        index=True,
    )
    closing_trade_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE")
    )
    invested_cost: Mapped[Decimal] = mapped_column(Numeric(24, 6), default=Decimal("0"))
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(24, 6), default=Decimal("0"))
    dividend_income: Mapped[Decimal] = mapped_column(Numeric(24, 6), default=Decimal("0"))
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    instrument: Mapped[Instrument] = relationship()


class CycleTradeLink(Base):
    __tablename__ = "cycle_trade_links"
    __table_args__ = (
        UniqueConstraint("trade_id", name="uq_cycle_trade_link_trade"),
        Index("ix_cycle_trade_links_cycle_time", "cycle_id", "executed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    cycle_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investment_cycles.id", ondelete="CASCADE"), index=True
    )
    trade_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE"), unique=True
    )
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class TimelineEntry(Base):
    __tablename__ = "timeline_entries"
    __table_args__ = (
        UniqueConstraint("user_id", "source_type", "source_id", name="uq_timeline_source"),
        Index(
            "ix_timeline_user_instrument_time",
            "user_id",
            "instrument_id",
            "occurred_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    cycle_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investment_cycles.id", ondelete="CASCADE"), index=True
    )
    source_type: Mapped[str] = mapped_column(String(60))
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    title: Mapped[str] = mapped_column(String(240))
    summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ImportJob(Base):
    __tablename__ = "import_jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_import_job_idempotency"),
        Index("ix_import_jobs_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    filename: Mapped[str] = mapped_column(String(500))
    content_sha256: Mapped[str] = mapped_column(String(64), index=True)
    storage_key: Mapped[str] = mapped_column(String(1000))
    status: Mapped[ImportStatus] = mapped_column(
        Enum(ImportStatus, name="import_status"), default=ImportStatus.UPLOADED
    )
    source_headers: Mapped[list[str]] = mapped_column(JSONB, default=list)
    column_mapping: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, default=0)
    imported_rows: Mapped[int] = mapped_column(Integer, default=0)
    error_summary: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class ImportRow(Base):
    __tablename__ = "import_rows"
    __table_args__ = (
        UniqueConstraint("job_id", "row_no", name="uq_import_row_number"),
        Index("ix_import_rows_job_status", "job_id", "status", "row_no"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("import_jobs.id", ondelete="CASCADE"), index=True
    )
    row_no: Mapped[int] = mapped_column(Integer)
    raw_data: Mapped[dict[str, str]] = mapped_column(JSONB)
    normalized_data: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    fingerprint: Mapped[str | None] = mapped_column(String(64), index=True)
    status: Mapped[ImportRowStatus] = mapped_column(Enum(ImportRowStatus, name="import_row_status"))
    error_message: Mapped[str | None] = mapped_column(Text)
    trade_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trades.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ImportedTradeFingerprint(Base):
    __tablename__ = "imported_trade_fingerprints"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "account_id",
            "fingerprint",
            name="uq_imported_trade_fingerprint",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("import_jobs.id", ondelete="CASCADE")
    )
    row_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("import_rows.id", ondelete="CASCADE")
    )
    trade_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key", name="uq_notification_dedupe"),
        Index("ix_notifications_user_status_created", "user_id", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(240))
    body: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[NotificationStatus] = mapped_column(
        Enum(NotificationStatus, name="notification_status"),
        default=NotificationStatus.UNREAD,
    )
    dedupe_key: Mapped[str] = mapped_column(String(240))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class EmailOutbox(Base):
    __tablename__ = "email_outbox"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key", name="uq_email_outbox_dedupe"),
        Index("ix_email_outbox_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    recipient: Mapped[str] = mapped_column(String(320))
    subject: Mapped[str] = mapped_column(String(500))
    text_body: Mapped[str] = mapped_column(Text)
    status: Mapped[EmailDeliveryStatus] = mapped_column(
        Enum(EmailDeliveryStatus, name="email_delivery_status"),
        default=EmailDeliveryStatus.PENDING,
    )
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    dedupe_key: Mapped[str] = mapped_column(String(240))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class DataSourceConfig(Base):
    __tablename__ = "data_source_configs"
    __table_args__ = (
        UniqueConstraint("provider", name="uq_data_source_provider"),
        Index("ix_data_source_category_enabled", "category", "enabled"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(80))
    category: Mapped[DataSourceCategory] = mapped_column(
        Enum(DataSourceCategory, name="data_source_category")
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    base_url: Mapped[str | None] = mapped_column(String(1000))
    model: Mapped[str | None] = mapped_column(String(240))
    encrypted_secret: Mapped[str | None] = mapped_column(Text)
    secret_hint: Mapped[str | None] = mapped_column(String(32))
    config: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)
    health: Mapped[DataSourceHealth] = mapped_column(
        Enum(DataSourceHealth, name="data_source_health"),
        default=DataSourceHealth.DISABLED,
    )
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class MarketDataUsageMonthly(Base):
    __tablename__ = "market_data_usage_monthly"
    __table_args__ = (
        UniqueConstraint("provider", "month", name="uq_market_data_usage_provider_month"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(80), index=True)
    month: Mapped[date] = mapped_column(Date)
    data_cells: Mapped[int] = mapped_column(Integer, default=0)
    request_count: Mapped[int] = mapped_column(Integer, default=0)
    last_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class MarketSyncJob(Base):
    __tablename__ = "market_sync_jobs"
    __table_args__ = (Index("ix_market_sync_jobs_created", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    provider: Mapped[str] = mapped_column(String(80))
    kind: Mapped[MarketSyncKind] = mapped_column(Enum(MarketSyncKind, name="market_sync_kind"))
    status: Mapped[MarketSyncStatus] = mapped_column(
        Enum(MarketSyncStatus, name="market_sync_status"),
        default=MarketSyncStatus.PENDING,
    )
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    requested_params: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)
    result_counts: Mapped[dict[str, int]] = mapped_column(JSONB, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class TradingCalendarDay(Base):
    __tablename__ = "trading_calendar_days"
    __table_args__ = (
        UniqueConstraint("exchange", "calendar_date", name="uq_trading_calendar_day"),
        Index("ix_trading_calendar_open", "exchange", "is_open", "calendar_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    exchange: Mapped[Exchange] = mapped_column(Enum(Exchange, name="exchange"))
    calendar_date: Mapped[date] = mapped_column(Date)
    is_open: Mapped[bool] = mapped_column(Boolean)
    previous_open_date: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(80))
    source_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DailyBar(Base):
    __tablename__ = "daily_bars"
    __table_args__ = (
        UniqueConstraint("instrument_id", "trade_date", name="uq_daily_bar"),
        Index("ix_daily_bars_trade_date", "trade_date", "instrument_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="CASCADE"), index=True
    )
    trade_date: Mapped[date] = mapped_column(Date)
    open_price: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    high_price: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    low_price: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    close_price: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    previous_close: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    volume_lots: Mapped[Decimal] = mapped_column(Numeric(24, 4))
    amount_thousand_cny: Mapped[Decimal] = mapped_column(Numeric(24, 4))
    source: Mapped[str] = mapped_column(String(80))
    source_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LatestQuote(Base):
    __tablename__ = "latest_quotes"
    __table_args__ = (
        UniqueConstraint("instrument_id", name="uq_latest_quote_instrument"),
        Index("ix_latest_quotes_status_time", "status", "quote_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="CASCADE"), index=True
    )
    latest_price: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    open_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    high_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    low_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    quote_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    source: Mapped[str] = mapped_column(String(80))
    status: Mapped[RealtimeQuoteStatus] = mapped_column(
        Enum(RealtimeQuoteStatus, name="realtime_quote_status")
    )

    instrument: Mapped["Instrument"] = relationship()


class BenchmarkDailyBar(Base):
    __tablename__ = "benchmark_daily_bars"
    __table_args__ = (
        UniqueConstraint("benchmark_code", "trade_date", name="uq_benchmark_daily_bar"),
        Index("ix_benchmark_bars_code_date", "benchmark_code", "trade_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    benchmark_code: Mapped[str] = mapped_column(String(20))
    trade_date: Mapped[date] = mapped_column(Date)
    open_price: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    high_price: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    low_price: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    close_price: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    previous_close: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    source: Mapped[str] = mapped_column(String(80))
    source_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TradeResultAnnotation(Base):
    __tablename__ = "trade_result_annotations"
    __table_args__ = (
        UniqueConstraint("user_id", "trade_id", name="uq_trade_result_annotation_trade"),
        UniqueConstraint(
            "user_id", "last_idempotency_key", name="uq_trade_result_annotation_idempotency"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    trade_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE"), index=True
    )
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list)
    version: Mapped[int] = mapped_column(Integer, default=1)
    last_idempotency_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class MarketRuleVersion(Base):
    __tablename__ = "market_rule_versions"
    __table_args__ = (
        UniqueConstraint(
            "exchange",
            "board",
            "security_type",
            "risk_warning",
            "listing_stage",
            "effective_from",
            name="uq_market_rule_version",
        ),
        Index(
            "ix_market_rule_lookup",
            "exchange",
            "board",
            "security_type",
            "effective_from",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    exchange: Mapped[Exchange] = mapped_column(Enum(Exchange, name="exchange"))
    board: Mapped[Board] = mapped_column(Enum(Board, name="instrument_board"))
    security_type: Mapped[SecurityType] = mapped_column(Enum(SecurityType, name="security_type"))
    risk_warning: Mapped[bool] = mapped_column(Boolean, default=False)
    listing_stage: Mapped[ListingStage] = mapped_column(Enum(ListingStage, name="listing_stage"))
    effective_from: Mapped[date] = mapped_column(Date)
    effective_until: Mapped[date | None] = mapped_column(Date)
    settlement_cycle: Mapped[int] = mapped_column(Integer)
    lot_size: Mapped[int] = mapped_column(Integer)
    price_tick: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    price_limit_ratio: Mapped[Decimal | None] = mapped_column(Numeric(12, 8))
    initial_stage_open_days: Mapped[int] = mapped_column(Integer, default=0)
    sessions: Mapped[list[dict[str, str]]] = mapped_column(JSONB)
    source_name: Mapped[str] = mapped_column(String(240))
    source_url: Mapped[str] = mapped_column(String(1000))
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AiGeneration(Base):
    __tablename__ = "ai_generations"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_ai_generation_idempotency"),
        Index("ix_ai_generations_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="SET NULL"), index=True
    )
    purpose: Mapped[str] = mapped_column(String(120))
    provider: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(240))
    model_version: Mapped[str | None] = mapped_column(String(240))
    knowledge_cutoff: Mapped[date | None] = mapped_column(Date)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    input_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB)
    output: Mapped[dict[str, object]] = mapped_column(JSONB)
    sources: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list)
    citations: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list)
    status: Mapped[AiGenerationStatus] = mapped_column(
        Enum(AiGenerationStatus, name="ai_generation_status"),
        default=AiGenerationStatus.DRAFT,
    )
    idempotency_key: Mapped[str] = mapped_column(String(120))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class BrokerConnection(Base):
    __tablename__ = "broker_connections"
    __table_args__ = (
        UniqueConstraint("user_id", "display_name", name="uq_broker_connection_user_name"),
        Index("ix_broker_connections_user_status", "user_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(80))
    display_name: Mapped[str] = mapped_column(String(120))
    base_url: Mapped[str] = mapped_column(String(1000))
    encrypted_credentials: Mapped[str] = mapped_column(Text)
    credential_hint: Mapped[str] = mapped_column(String(32))
    idempotency_key: Mapped[str] = mapped_column(String(120))
    status: Mapped[BrokerConnectionStatus] = mapped_column(
        Enum(BrokerConnectionStatus, name="broker_connection_status"),
        default=BrokerConnectionStatus.DISCONNECTED,
    )
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class BrokerSyncJob(Base):
    __tablename__ = "broker_sync_jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_broker_sync_idempotency"),
        Index("ix_broker_sync_jobs_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    connection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("broker_connections.id", ondelete="CASCADE"), index=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(120))
    status: Mapped[BrokerSyncStatus] = mapped_column(
        Enum(BrokerSyncStatus, name="broker_sync_status"),
        default=BrokerSyncStatus.PENDING,
    )
    imported_count: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class BrokerTradeFingerprint(Base):
    __tablename__ = "broker_trade_fingerprints"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "connection_id",
            "external_ref",
            name="uq_broker_trade_external_ref",
        ),
        Index("ix_broker_trade_fingerprints_account", "user_id", "account_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    connection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("broker_connections.id", ondelete="CASCADE"), index=True
    )
    sync_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("broker_sync_jobs.id", ondelete="CASCADE"), index=True
    )
    trade_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE"), unique=True
    )
    external_ref: Mapped[str] = mapped_column(String(240))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class RiskSetting(Base):
    __tablename__ = "risk_settings"
    __table_args__ = (UniqueConstraint("user_id", name="uq_risk_settings_user"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    single_position_limit: Mapped[Decimal | None] = mapped_column(Numeric(12, 8))
    top_five_limit: Mapped[Decimal | None] = mapped_column(Numeric(12, 8))
    minimum_cash_ratio: Mapped[Decimal | None] = mapped_column(Numeric(12, 8))
    benchmark_code: Mapped[str] = mapped_column(String(20), default="000300.SH")
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class Opportunity(Base):
    __tablename__ = "opportunities"
    __table_args__ = (
        UniqueConstraint("user_id", "instrument_id", name="uq_opportunity_user_instrument"),
        Index("ix_opportunities_user_status_priority", "user_id", "status", "priority"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[OpportunityStatus] = mapped_column(
        Enum(OpportunityStatus, name="opportunity_status"), default=OpportunityStatus.INBOX
    )
    track_type: Mapped[OpportunityTrack] = mapped_column(
        Enum(OpportunityTrack, name="opportunity_track"), default=OpportunityTrack.LONG_TERM
    )
    target_buy_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    priority: Mapped[int] = mapped_column(Integer, default=3)
    research_reason: Mapped[str] = mapped_column(Text, default="")
    next_action: Mapped[str] = mapped_column(Text, default="")
    review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    instrument: Mapped[Instrument] = relationship()


class OpportunityStatusEvent(Base):
    __tablename__ = "opportunity_status_events"
    __table_args__ = (
        Index("ix_opportunity_events_opportunity_time", "opportunity_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("opportunities.id", ondelete="CASCADE"), index=True
    )
    from_status: Mapped[OpportunityStatus | None] = mapped_column(
        Enum(OpportunityStatus, name="opportunity_status")
    )
    to_status: Mapped[OpportunityStatus] = mapped_column(
        Enum(OpportunityStatus, name="opportunity_status")
    )
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Valuation(Base):
    __tablename__ = "valuations"
    __table_args__ = (
        UniqueConstraint("user_id", "instrument_id", name="uq_valuation_user_instrument"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    bear_price: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=Decimal("0"))
    base_price: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=Decimal("0"))
    bull_price: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=Decimal("0"))
    rationale: Mapped[str] = mapped_column(Text, default="")
    source_note: Mapped[str] = mapped_column(Text, default="")
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    draft_version: Mapped[int] = mapped_column(Integer, default=1)
    published_version_count: Mapped[int] = mapped_column(Integer, default=0)
    last_published_draft_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class ValuationVersion(Base):
    __tablename__ = "valuation_versions"
    __table_args__ = (
        UniqueConstraint("valuation_id", "version_no", name="uq_valuation_version_number"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_valuation_version_idempotency"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    valuation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("valuations.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    version_no: Mapped[int] = mapped_column(Integer)
    bear_price: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    base_price: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    bull_price: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    rationale: Mapped[str] = mapped_column(Text)
    source_note: Mapped[str] = mapped_column(Text)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    change_reason: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class StockPositionPlan(Base):
    __tablename__ = "stock_position_plans"
    __table_args__ = (
        UniqueConstraint("user_id", "instrument_id", name="uq_stock_position_plan_owner_stock"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    current_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    versions: Mapped[list["StockPositionPlanVersion"]] = relationship(
        back_populates="plan", order_by="StockPositionPlanVersion.version_no"
    )


class StockPositionPlanVersion(Base):
    __tablename__ = "stock_position_plan_versions"
    __table_args__ = (
        UniqueConstraint("plan_id", "version_no", name="uq_stock_position_plan_version"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_stock_position_plan_idempotency"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stock_position_plans.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    version_no: Mapped[int] = mapped_column(Integer)
    portfolio_role: Mapped[PortfolioRole] = mapped_column(
        Enum(PortfolioRole, name="portfolio_role")
    )
    target_quantity: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    target_weight: Mapped[Decimal] = mapped_column(Numeric(12, 8))
    idempotency_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    plan: Mapped[StockPositionPlan] = relationship(back_populates="versions")
    levels: Mapped[list["StockPositionPlanLevelVersion"]] = relationship(
        back_populates="plan_version", order_by="StockPositionPlanLevelVersion.level_no"
    )


class StockPositionPlanLevelVersion(Base):
    __tablename__ = "stock_position_plan_level_versions"
    __table_args__ = (
        UniqueConstraint(
            "plan_version_id", "side", "level_no", name="uq_stock_position_plan_level"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    plan_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stock_position_plan_versions.id", ondelete="CASCADE"),
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    side: Mapped[PlanAction] = mapped_column(Enum(PlanAction, name="plan_action"))
    level_no: Mapped[int] = mapped_column(Integer)
    price: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    status: Mapped[PositionPlanLevelStatus] = mapped_column(
        Enum(PositionPlanLevelStatus, name="position_plan_level_status")
    )
    legacy_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("action_plans.id", ondelete="SET NULL"), index=True
    )
    trigger_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("plan_triggers.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    plan_version: Mapped[StockPositionPlanVersion] = relationship(back_populates="levels")


class DailyTask(Base):
    __tablename__ = "daily_tasks"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_daily_task_idempotency"),
        Index("ix_daily_tasks_user_due_status", "user_id", "due_at", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(240))
    detail: Mapped[str] = mapped_column(Text, default="")
    task_type: Mapped[str] = mapped_column(String(60), default="MANUAL")
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[DailyTaskStatus] = mapped_column(
        Enum(DailyTaskStatus, name="daily_task_status"), default=DailyTaskStatus.PENDING
    )
    completion_note: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    version: Mapped[int] = mapped_column(Integer, default=1)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    instrument: Mapped[Instrument | None] = relationship()


class PlanExecutionReview(Base):
    __tablename__ = "plan_execution_reviews"
    __table_args__ = (
        UniqueConstraint("user_id", "trade_id", "horizon", name="uq_plan_execution_review"),
        UniqueConstraint(
            "user_id", "last_idempotency_key", name="uq_plan_execution_review_idempotency"
        ),
        Index("ix_plan_execution_reviews_user_status", "user_id", "status", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    trade_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE"), index=True
    )
    horizon: Mapped[int] = mapped_column(Integer)
    status: Mapped[ExecutionReviewStatus] = mapped_column(
        Enum(ExecutionReviewStatus, name="execution_review_status"),
        default=ExecutionReviewStatus.PENDING,
    )
    conclusion: Mapped[str] = mapped_column(Text, default="")
    discipline_note: Mapped[str] = mapped_column(Text, default="")
    next_improvement: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    last_idempotency_key: Mapped[str] = mapped_column(String(120))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class OperatingReview(Base):
    __tablename__ = "operating_reviews"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "period_type", "period_start", name="uq_operating_review_period"
        ),
        Index("ix_operating_reviews_user_period", "user_id", "period_start"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    period_type: Mapped[OperatingReviewPeriod] = mapped_column(
        Enum(OperatingReviewPeriod, name="operating_review_period")
    )
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    conclusions: Mapped[str] = mapped_column(Text, default="")
    priorities: Mapped[list[str]] = mapped_column(JSONB, default=list)
    metrics_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)
    draft_version: Mapped[int] = mapped_column(Integer, default=1)
    published_version_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class OperatingReviewVersion(Base):
    __tablename__ = "operating_review_versions"
    __table_args__ = (
        UniqueConstraint("review_id", "version_no", name="uq_operating_review_version"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_operating_review_idempotency"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    review_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("operating_reviews.id", ondelete="CASCADE"), index=True
    )
    version_no: Mapped[int] = mapped_column(Integer)
    conclusions: Mapped[str] = mapped_column(Text)
    priorities: Mapped[list[str]] = mapped_column(JSONB)
    metrics_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB)
    change_reason: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class InvestmentMemoryNote(Base):
    __tablename__ = "investment_memory_notes"
    __table_args__ = (
        UniqueConstraint("user_id", "creation_idempotency_key", name="uq_memory_note_create_key"),
        Index("ix_memory_notes_user_instrument_updated", "user_id", "instrument_id", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[InvestmentMemoryNoteStatus] = mapped_column(
        Enum(InvestmentMemoryNoteStatus, name="investment_memory_note_status"),
        default=InvestmentMemoryNoteStatus.ACTIVE,
    )
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    creation_idempotency_key: Mapped[str] = mapped_column(String(120))
    last_idempotency_key: Mapped[str] = mapped_column(String(120))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    instrument: Mapped[Instrument] = relationship()
    versions: Mapped[list["InvestmentMemoryNoteVersion"]] = relationship(
        back_populates="note", cascade="all, delete-orphan"
    )


class InvestmentMemoryNoteVersion(Base):
    __tablename__ = "investment_memory_note_versions"
    __table_args__ = (
        UniqueConstraint("note_id", "version_no", name="uq_memory_note_version"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_memory_note_version_key"),
        Index("ix_memory_note_versions_user_note", "user_id", "note_id", "version_no"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    note_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investment_memory_notes.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    version_no: Mapped[int] = mapped_column(Integer)
    kind: Mapped[InvestmentMemoryNoteKind] = mapped_column(
        Enum(InvestmentMemoryNoteKind, name="investment_memory_note_kind")
    )
    title: Mapped[str] = mapped_column(String(80))
    body: Mapped[str] = mapped_column(Text)
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    note: Mapped[InvestmentMemoryNote] = relationship(back_populates="versions")


class BrokerBalanceSnapshot(Base):
    __tablename__ = "broker_balance_snapshots"
    __table_args__ = (
        UniqueConstraint("connection_id", "external_ref", name="uq_broker_balance_external"),
        Index("ix_broker_balances_user_time", "user_id", "as_of"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    connection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("broker_connections.id", ondelete="CASCADE"), index=True
    )
    external_ref: Mapped[str] = mapped_column(String(240))
    cash_balance: Mapped[Decimal] = mapped_column(Numeric(24, 6))
    total_assets: Mapped[Decimal] = mapped_column(Numeric(24, 6))
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class BrokerPositionSnapshot(Base):
    __tablename__ = "broker_position_snapshots"
    __table_args__ = (
        UniqueConstraint("connection_id", "external_ref", name="uq_broker_position_external"),
        Index("ix_broker_positions_user_time", "user_id", "as_of"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    connection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("broker_connections.id", ondelete="CASCADE"), index=True
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instruments.id", ondelete="RESTRICT"), index=True
    )
    external_ref: Mapped[str] = mapped_column(String(240))
    quantity: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    market_value: Mapped[Decimal | None] = mapped_column(Numeric(24, 6))
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class BrokerRawRecord(Base):
    __tablename__ = "broker_raw_records"
    __table_args__ = (
        UniqueConstraint(
            "connection_id", "record_type", "external_ref", name="uq_broker_raw_record"
        ),
        Index("ix_broker_raw_user_received", "user_id", "received_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    connection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("broker_connections.id", ondelete="CASCADE"), index=True
    )
    record_type: Mapped[str] = mapped_column(String(40))
    external_ref: Mapped[str] = mapped_column(String(240))
    encrypted_payload: Mapped[str] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ReconciliationIssue(Base):
    __tablename__ = "reconciliation_issues"
    __table_args__ = (Index("ix_reconciliation_user_status", "user_id", "status", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    connection_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("broker_connections.id", ondelete="SET NULL"), index=True
    )
    issue_type: Mapped[str] = mapped_column(String(80))
    detail: Mapped[dict[str, object]] = mapped_column(JSONB)
    status: Mapped[ReconciliationStatus] = mapped_column(
        Enum(ReconciliationStatus, name="reconciliation_status"), default=ReconciliationStatus.OPEN
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
