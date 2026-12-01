"""Сповіщення про події соцмережі: внутрішні (дзвіночок) та електронною поштою."""
from flask import Blueprint

notifications_bp = Blueprint("notifications", __name__, url_prefix="/notifications",
                             template_folder="templates")

from . import views, models  # noqa: E402,F401
