"""Надсилання електронних листів (Flask-Mail) у фоновому потоці."""
import logging
import os
from threading import Thread

from flask import current_app, render_template
from flask_mail import Message

from app import mail

logger = logging.getLogger("mail")


def _configure_logger(app):
    if not logger.handlers:
        os.makedirs(os.path.dirname(app.config["MAIL_LOG"]), exist_ok=True)
        handler = logging.FileHandler(app.config["MAIL_LOG"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)


def _send(app, message):
    with app.app_context():
        try:
            mail.send(message)
            logger.info("Надіслано «%s» → %s", message.subject, ", ".join(message.recipients))
        except Exception as error:  # SMTP недоступний — сайт працює далі, а помилка в журналі
            logger.error("Не вдалося надіслати «%s» → %s: %s", message.subject,
                         ", ".join(message.recipients), error)


def send_email(to: str, subject: str, template: str, **context):
    """Формує лист із шаблонів email/<template>.txt і .html та надсилає його."""
    app = current_app._get_current_object()
    _configure_logger(app)
    message = Message(subject=f"[FlaskSocial] {subject}", recipients=[to])
    message.body = render_template(f"email/{template}.txt", **context)
    message.html = render_template(f"email/{template}.html", **context)

    if app.testing:
        _send(app, message)  # у тестах синхронно, щоб перевірити лист
    else:
        Thread(target=_send, args=(app, message), daemon=True).start()
