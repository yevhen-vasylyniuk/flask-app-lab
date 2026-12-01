"""Допоміжні функції, спільні для кількох блюпринтів."""
from urllib.parse import urlsplit

from flask import request, redirect


def is_safe_url(target: str | None) -> bool:
    """Дозволяємо перенаправлення лише в межах цього сайту (захист від open redirect)."""
    if not target:
        return False
    parts = urlsplit(target)
    return not parts.scheme and not parts.netloc or parts.netloc == request.host


def redirect_back(default: str):
    """Повертає користувача на сторінку, з якої він натиснув кнопку."""
    target = request.form.get("next") or request.referrer
    return redirect(target if is_safe_url(target) else default)
