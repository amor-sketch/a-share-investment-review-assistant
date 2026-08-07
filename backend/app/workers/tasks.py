import smtplib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from uuid import UUID

from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import EmailDeliveryStatus, EmailOutbox, User
from app.db.session import SessionLocal
from app.modules.identity.dependencies import set_user_context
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
                (
                    EmailOutbox.next_attempt_at.is_(None)
                    | (EmailOutbox.next_attempt_at <= now)
                ),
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
                delay = min(2 ** item.attempt_count, 60)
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
