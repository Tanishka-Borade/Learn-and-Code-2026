"""Notification channels. EmailNotifier sends through SMTP."""

import logging
import os
import smtplib
from abc import ABC, abstractmethod
from email.message import EmailMessage

from saferestore.console_notices import ConsoleNoticeBoard
from saferestore.exceptions import NotificationError

LOGGER_NAME = "saferestore"
SMTP_PASSWORD_ENV = "SAFERESTORE_SMTP_PASSWORD"
SMTP_TIMEOUT_SECONDS = 20


class Notifier(ABC):
    """Sends one notification message."""

    @abstractmethod
    def send(self, subject: str, body: str) -> None:
        """Deliver the subject and body."""


class ConsoleNotifier(Notifier):
    """Places a notification on the console notice board."""

    def __init__(self, notice_board: ConsoleNoticeBoard) -> None:
        self._notice_board = notice_board

    def send(self, subject: str, body: str) -> None:
        self._notice_board.add(f"{subject}: {body}")


class LogNotifier(Notifier):
    """Writes a notification to the application log."""

    def send(self, subject: str, body: str) -> None:
        logging.getLogger(LOGGER_NAME).info("%s | %s", subject, body)


class EmailNotifier(Notifier):
    """Sends a notification email through SMTP."""

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        sender: str,
        recipient: str,
    ) -> None:
        self._host = host
        self._port = port
        self._username = username
        self._sender = sender
        self._recipient = recipient

    def send(self, subject: str, body: str) -> None:
        """Send one email, or raise if SMTP is not configured or fails."""
        password = os.environ.get(SMTP_PASSWORD_ENV, "")
        if not self._host or not self._sender or not self._recipient or not password:
            raise NotificationError(
                f"Email is not configured. Set SMTP settings and {SMTP_PASSWORD_ENV}."
            )
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self._sender
        message["To"] = self._recipient
        message.set_content(body)
        try:
            self._deliver(message, password)
        except (OSError, smtplib.SMTPException) as error:
            raise NotificationError(f"Could not send email: {error}") from error

    def _deliver(self, message: EmailMessage, password: str) -> None:
        with smtplib.SMTP(self._host, self._port, timeout=SMTP_TIMEOUT_SECONDS) as smtp:
            smtp.starttls()
            if self._username:
                smtp.login(self._username, password)
            smtp.send_message(message)
