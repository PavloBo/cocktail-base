"""Письма: подтверждение email, сброс пароля, «завершите регистрацию», «вы уже зарегистрированы».

Локально — SMTP MailHog (docker-compose), в тестах — список в памяти. Отправка идёт
фоновой задачей после ответа: время ответа не зависит от того, есть ли такой email.
"""

import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Settings

logger = logging.getLogger("app.mail")


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    body: str


class Mailer(Protocol):
    def send(self, mail: Mail) -> None: ...


class SmtpMailer:
    def __init__(self, settings: Settings) -> None:
        self.host = settings.smtp_host
        self.port = settings.smtp_port
        self.sender = settings.mail_from

    def send(self, mail: Mail) -> None:
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = mail.to
        message["Subject"] = mail.subject
        message.set_content(mail.body)
        try:
            with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
                # Получатель — ровно этот адрес, а не разбор заголовка To.
                smtp.send_message(message, to_addrs=[mail.to])
        except OSError as error:
            # Без трассировки: текст ошибок SMTP содержит адрес, а это личные данные.
            logger.error("Failed to send mail %r: %s", mail.subject, type(error).__name__)


class MemoryMailer:
    """Для тестов: письма складываются в список."""

    def __init__(self) -> None:
        self.outbox: list[Mail] = []

    def send(self, mail: Mail) -> None:
        self.outbox.append(mail)


TEXTS: dict[str, dict[str, tuple[str, str]]] = {
    "verify": {
        "ru": (
            "Подтвердите email",
            "Здравствуйте!\n\nЧтобы закончить регистрацию на Drink, откройте ссылку:\n{link}\n\n"
            "Ссылка действует 24 часа. Если вы не регистрировались, просто удалите это письмо.",
        ),
        "uk": (
            "Підтвердьте email",
            "Вітаємо!\n\nЩоб завершити реєстрацію на Drink, відкрийте посилання:\n{link}\n\n"
            "Посилання діє 24 години. Якщо ви не реєструвалися, просто видаліть цей лист.",
        ),
        "en": (
            "Confirm your email",
            "Hello!\n\nTo finish signing up for Drink, open this link:\n{link}\n\n"
            "The link is valid for 24 hours. If you didn't sign up, just delete this email.",
        ),
    },
    "reset": {
        "ru": (
            "Сброс пароля",
            "Здравствуйте!\n\nЧтобы задать новый пароль на Drink, откройте ссылку:\n{link}\n\n"
            "Ссылка действует 1 час. Если вы не просили сбросить пароль, ничего не делайте.",
        ),
        "uk": (
            "Скидання пароля",
            "Вітаємо!\n\nЩоб задати новий пароль на Drink, відкрийте посилання:\n{link}\n\n"
            "Посилання діє 1 годину. Якщо ви не просили скинути пароль, нічого не робіть.",
        ),
        "en": (
            "Reset your password",
            "Hello!\n\nTo set a new password on Drink, open this link:\n{link}\n\n"
            "The link is valid for 1 hour. If you didn't ask for this, do nothing.",
        ),
    },
    "finish": {
        "ru": (
            "Завершите регистрацию",
            "Здравствуйте!\n\nС этим email уже начинали регистрацию на Drink, но не подтвердили "
            "её. Чтобы задать пароль и войти, откройте ссылку:\n{link}\n\n"
            "Ссылка действует 1 час. Если это были не вы, просто удалите письмо.",
        ),
        "uk": (
            "Завершіть реєстрацію",
            "Вітаємо!\n\nЗ цим email уже починали реєстрацію на Drink, але не підтвердили її. "
            "Щоб задати пароль і увійти, відкрийте посилання:\n{link}\n\n"
            "Посилання діє 1 годину. Якщо це були не ви, просто видаліть лист.",
        ),
        "en": (
            "Finish signing up",
            "Hello!\n\nA Drink sign-up with this email was started but never confirmed. "
            "To set a password and sign in, open this link:\n{link}\n\n"
            "The link is valid for 1 hour. If this wasn't you, just delete this email.",
        ),
    },
    "exists": {
        "ru": (
            "Вы уже зарегистрированы",
            "Здравствуйте!\n\nКто-то (возможно, вы) пытался зарегистрироваться на Drink с этим "
            "email, но аккаунт уже есть. Войти: {link}\n\n"
            "Забыли пароль? Его можно сбросить на странице входа.",
        ),
        "uk": (
            "Ви вже зареєстровані",
            "Вітаємо!\n\nХтось (можливо, ви) намагався зареєструватися на Drink з цим email, "
            "але акаунт уже є. Увійти: {link}\n\n"
            "Забули пароль? Його можна скинути на сторінці входу.",
        ),
        "en": (
            "You already have an account",
            "Hello!\n\nSomeone (maybe you) tried to sign up for Drink with this email, but an "
            "account already exists. Sign in: {link}\n\n"
            "Forgot your password? You can reset it on the sign-in page.",
        ),
    },
}


def compose(kind: str, locale: str, to: str, link: str) -> Mail:
    subject, body = TEXTS[kind].get(locale, TEXTS[kind]["en"])
    return Mail(to=to, subject=f"Drink: {subject}", body=body.format(link=link))
