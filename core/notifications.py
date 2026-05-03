import logging

logger = logging.getLogger(__name__)


def send_whatsapp(group_id: str, message: str) -> bool:
    logger.info(f"[WA] → {group_id}: {message[:80]}")
    # TODO: POST to settings.WHATSAPP_API_URL with settings.WHATSAPP_TOKEN
    return True


def send_email(to: str, subject: str, body: str) -> bool:
    logger.info(f"[EMAIL] → {to} | {subject}")
    # TODO: SMTP via smtplib or SendGrid
    return True


def send_sms(phone: str, message: str) -> bool:
    logger.info(f"[SMS] → {phone}: {message[:80]}")
    # TODO: settings.SMS_API_KEY
    return True
