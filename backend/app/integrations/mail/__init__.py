from .base import BaseMailClient
from .exception import MailError
from .factory import get_mail_client
from .smtp_mail import SmtpMailClient

__all__ = [
    "BaseMailClient",
    "MailError",
    "SmtpMailClient",
    "get_mail_client",
]
