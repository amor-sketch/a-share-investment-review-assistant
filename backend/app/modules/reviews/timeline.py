from dataclasses import dataclass
from datetime import datetime
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import (
    AccountCompanyAction,
    ActionPlanVersion,
    CycleTradeLink,
    InvestmentCycle,
    InvestmentCycleStatus,
    InvestmentMemoryNote,
    InvestmentMemoryNoteVersion,
    JudgmentVersion,
    PlanTrigger,
    PreActionConfirmation,
    TimelineEntry,
    Trade,
    TradeReversal,
    ValuationVersion,
)


@dataclass(frozen=True)
class _Entry:
    instrument_id: UUID
    cycle_id: UUID | None
    source_type: str
    source_id: UUID
    occurred_at: datetime
    title: str
    summary: str | None = None


def rebuild_timeline(db: Session, user_id: UUID) -> None:
    db.execute(delete(TimelineEntry).where(TimelineEntry.user_id == user_id))
    trade_cycles: dict[UUID, UUID] = {
        trade_id: cycle_id
        for trade_id, cycle_id in db.execute(
            select(CycleTradeLink.trade_id, CycleTradeLink.cycle_id).where(
                CycleTradeLink.user_id == user_id
            )
        ).all()
    }
    entries: list[_Entry] = []
    for judgment in db.scalars(select(JudgmentVersion).where(JudgmentVersion.user_id == user_id)):
        entries.append(
            _Entry(
                judgment.instrument_id,
                None,
                "JUDGMENT_VERSION",
                judgment.id,
                judgment.created_at,
                f"发布判断 v{judgment.version_no}",
                judgment.change_reason,
            )
        )
    for plan in db.scalars(select(ActionPlanVersion).where(ActionPlanVersion.user_id == user_id)):
        entries.append(
            _Entry(
                plan.instrument_id,
                None,
                "PLAN_VERSION",
                plan.id,
                plan.created_at,
                f"形成{plan.action.value}计划 v{plan.version_no}",
                plan.change_reason or plan.rationale[:240],
            )
        )
    for valuation in db.scalars(
        select(ValuationVersion).where(ValuationVersion.user_id == user_id)
    ):
        entries.append(
            _Entry(
                valuation.instrument_id,
                None,
                "VALUATION_VERSION",
                valuation.id,
                valuation.created_at,
                f"发布三档估值 v{valuation.version_no}",
                (
                    f"Bear {valuation.bear_price}，Base {valuation.base_price}，"
                    f"Bull {valuation.bull_price}"
                ),
            )
        )
    triggers = {
        item.id: item
        for item in db.scalars(select(PlanTrigger).where(PlanTrigger.user_id == user_id))
    }
    for trigger in triggers.values():
        entries.append(
            _Entry(
                trigger.instrument_id,
                None,
                "TRIGGER",
                trigger.id,
                trigger.triggered_at,
                "行动计划触发",
                f"触发来源 {trigger.source.value}",
            )
        )
    for confirmation in db.scalars(
        select(PreActionConfirmation).where(PreActionConfirmation.user_id == user_id)
    ):
        confirmation_trigger = triggers.get(confirmation.trigger_id)
        if confirmation_trigger:
            entries.append(
                _Entry(
                    confirmation_trigger.instrument_id,
                    None,
                    "CONFIRMATION",
                    confirmation.id,
                    confirmation.created_at,
                    f"行动前确认：{confirmation.decision.value}",
                    confirmation.note,
                )
            )
    trades = list(db.scalars(select(Trade).where(Trade.user_id == user_id)))
    for trade in trades:
        entries.append(
            _Entry(
                trade.instrument_id,
                trade_cycles.get(trade.id),
                "TRADE",
                trade.id,
                trade.executed_at,
                f"{'买入' if trade.side.value == 'BUY' else '卖出'} {trade.quantity} 股/份",
                f"成交价 {trade.price} 元，费用 {trade.total_fees} 元",
            )
        )
    trade_map = {trade.id: trade for trade in trades}
    for reversal in db.scalars(select(TradeReversal).where(TradeReversal.user_id == user_id)):
        reversed_trade = trade_map.get(reversal.trade_id)
        if reversed_trade:
            entries.append(
                _Entry(
                    reversed_trade.instrument_id,
                    trade_cycles.get(reversed_trade.id),
                    "TRADE_REVERSAL",
                    reversal.id,
                    reversal.reversed_at,
                    "成交冲正",
                    reversal.reason,
                )
            )
    for action in db.scalars(
        select(AccountCompanyAction).where(AccountCompanyAction.user_id == user_id)
    ):
        entries.append(
            _Entry(
                action.instrument_id,
                None,
                "COMPANY_ACTION",
                action.id,
                action.effective_at,
                f"公司行动：{action.action_type.value}",
                action.note,
            )
        )
    cycles = {
        cycle.id: cycle
        for cycle in db.scalars(select(InvestmentCycle).where(InvestmentCycle.user_id == user_id))
    }
    for cycle in cycles.values():
        if cycle.status is InvestmentCycleStatus.VOID:
            continue
        entries.append(
            _Entry(
                cycle.instrument_id,
                cycle.id,
                "CYCLE_OPEN",
                cycle.id,
                cycle.opened_at,
                f"第 {cycle.cycle_no} 次投资开始",
            )
        )
        if cycle.closed_at:
            entries.append(
                _Entry(
                    cycle.instrument_id,
                    cycle.id,
                    "CYCLE_CLOSE",
                    cycle.id,
                    cycle.closed_at,
                    f"第 {cycle.cycle_no} 次投资清仓",
                    f"已实现盈亏 {cycle.realized_pnl} 元",
                )
            )
    notes = list(
        db.scalars(select(InvestmentMemoryNote).where(InvestmentMemoryNote.user_id == user_id))
    )
    if notes:
        latest_versions = list(
            db.scalars(
                select(InvestmentMemoryNoteVersion).where(
                    InvestmentMemoryNoteVersion.user_id == user_id,
                    InvestmentMemoryNoteVersion.note_id.in_([note.id for note in notes]),
                )
            )
        )
        version_map = {
            (version.note_id, version.version_no): version for version in latest_versions
        }
        kind_labels = {
            "IDEA": "想法",
            "QUESTION": "困惑",
            "OBSERVATION": "观察",
            "TO_VERIFY": "待验证",
        }
        for note in notes:
            version = version_map.get((note.id, note.current_version))
            if version:
                entries.append(
                    _Entry(
                        note.instrument_id,
                        None,
                        "MEMORY_NOTE",
                        note.id,
                        version.occurred_at,
                        f"{kind_labels[version.kind.value]}：{version.title}",
                        version.body,
                    )
                )
    for entry in entries:
        db.add(
            TimelineEntry(
                id=uuid5(
                    NAMESPACE_URL,
                    f"timeline:{user_id}:{entry.source_type}:{entry.source_id}",
                ),
                user_id=user_id,
                instrument_id=entry.instrument_id,
                cycle_id=entry.cycle_id,
                source_type=entry.source_type,
                source_id=entry.source_id,
                occurred_at=entry.occurred_at,
                title=entry.title,
                summary=entry.summary,
            )
        )
