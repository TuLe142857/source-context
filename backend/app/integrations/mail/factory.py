from app.core.config import Settings

from .base import BaseMailClient
from .smtp_mail import SmtpMailClient


def get_mail_client(config: Settings) -> BaseMailClient:
    return SmtpMailClient(
        host=config.smtp.server,
        port=config.smtp.port,
        send_mail_from=config.smtp.send_mail_from,
        user=config.smtp.user,
        password=config.smtp.password.get_secret_value(),
        use_tls=config.smtp.use_tls,
    )
