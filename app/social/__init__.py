from flask import Blueprint

social_bp = Blueprint(
    "social",
    __name__,
    # Шаблони викликаються як "social/…", щоб не конфліктувати з однойменними шаблонами інших блюпринтів
    template_folder="templates",
    static_folder="static",
    static_url_path="/social/static",
)

from . import views  # noqa: E402,F401  маршрути профілів, підписок, стрічки, пошуку
