import smtplib
from datetime import UTC, datetime, time, timedelta
from email.message import EmailMessage
from uuid import UUID

from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import (
    Account,
    AccountStatus,
    AccountVerification,
    DailyTask,
    DailyTaskStatus,
    EmailDeliveryStatus,
    EmailOutbox,
    TradingCalendarDay,
    User,
)
from app.db.session import SessionLocal
from app.domain.market_rules import SHANGHAI
from app.modules.identity.dependencies import set_user_context
from app.modules.market.realtime import refresh_realtime_quotes
from app.modules.market.sync import execute_market_sync
from app.workers.celery_app import celery_app


def _send_email(recipient: str, subject: str, text_body: str) -> None:
    settings = get_settings()
    if not settings.smtp_host:
        raise RuntimeError("SMTP尚未配置")
    message = EmailMessage()
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(text_body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password or "")
        smtp.send_message(message)


def _deliver_for_user(user_id: UUID) -> int:
    now = datetime.now(UTC)
    with SessionLocal.begin() as db:
        set_user_context(db, user_id)
        item = db.scalar(
            select(EmailOutbox)
            .where(
                EmailOutbox.user_id == user_id,
                EmailOutbox.status == EmailDeliveryStatus.PENDING,
                (EmailOutbox.next_attempt_at.is_(None) | (EmailOutbox.next_attempt_at <= now)),
            )
            .order_by(EmailOutbox.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if item is None:
            return 0
        try:
            _send_email(item.recipient, item.subject, item.text_body)
            item.status = EmailDeliveryStatus.SENT
            item.sent_at = now
            item.last_error = None
        except Exception as exc:
            item.attempt_count += 1
            item.last_error = str(exc)[:2000]
            if item.attempt_count >= 5:
                item.status = EmailDeliveryStatus.FAILED
            else:
                delay = min(2**item.attempt_count, 60)
                item.next_attempt_at = now + timedelta(minutes=delay)
        return 1


@celery_app.task(name="notifications.deliver_email_outbox")  # type: ignore[untyped-decorator]
def deliver_email_outbox() -> int:
    with SessionLocal() as db:
        user_ids = list(db.scalars(select(User.id)).all())
    delivered = 0
    for user_id in user_ids:
        delivered += _deliver_for_user(user_id)
    return delivered


@celery_app.task(name="market.run_sync_job")  # type: ignore[untyped-decorator]
def run_market_sync_job(job_id: str) -> str:
    with SessionLocal() as db:
        job = execute_market_sync(db, UUID(job_id))
        return job.status.value


@celery_app.task(name="market.refresh_realtime_quotes")  # type: ignore[untyped-decorator]
def run_realtime_quote_refresh() -> dict[str, object]:
    with SessionLocal() as db:
        return refresh_realtime_quotes(db)


@celery_app.task(name="accounts.ensure_verification_tasks")  # type: ignore[untyped-decorator]
def ensure_account_verification_tasks() -> int:
    now = datetime.now(UTC)
    local = now.astimezone(SHANGHAI)
    week_end = local.date() + timedelta(days=6 - local.weekday())
    with SessionLocal() as db:
        later_open = db.scalar(
            select(TradingCalendarDay.calendar_date).where(
                TradingCalendarDay.calendar_date > local.date(),
                TradingCalendarDay.calendar_date <= week_end,
                TradingCalendarDay.is_open.is_(True),
            ).limit(1)
        )
        calendar_today = db.scalar(
            select(TradingCalendarDay.is_open).where(
                TradingCalendarDay.calendar_date == local.date()
            ).limit(1)
        )
        open_today = bool(calendar_today) if calendar_today is not None else local.weekday() < 5
        if not open_today or later_open is not None or local.time() < time(15, 5):
            return 0
        created = 0
        week_key = f"{local.isocalendar().year}-W{local.isocalendar().week:02d}"
        for user_id in db.scalars(select(User.id)):
            set_user_context(db, user_id)
            for account in db.scalars(
                select(Account).where(
                    Account.user_id == user_id,
                    Account.status == AccountStatus.ACTIVE,
                )
            ):
                key = f"weekly-account-verification:{account.id}:{week_key}"
                if db.scalar(
                    select(DailyTask.id).where(
                        DailyTask.user_id == user_id, DailyTask.idempotency_key == key
                    )
                ):
                    continue
                latest = db.scalar(
                    select(AccountVerification.as_of)
                    .where(
                        AccountVerification.user_id == user_id,
                        AccountVerification.account_id == account.id,
                    )
                    .order_by(AccountVerification.as_of.desc())
                    .limit(1)
                )
                db.add(
                    DailyTask(
                        user_id=user_id,
                        title=f"每周核对账户：{account.name}",
                        detail=(
                            f"请对照券商核对现金、持仓和可卖数量。账户ID：{account.id}。"
                            f"上次核对：{latest.isoformat() if latest else '尚未核对'}"
                        ),
                        task_type="ACCOUNT_VERIFICATION",
                        is_mandatory=True,
                        due_at=now,
                        status=DailyTaskStatus.PENDING,
                        idempotency_key=key,
                    )
                )
                created += 1
        db.commit()
        return created
