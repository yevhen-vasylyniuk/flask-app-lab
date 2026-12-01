import logging
import os

from flask import Flask, render_template, send_from_directory
from flask_babel import Babel
from flask_bcrypt import Bcrypt
from flask_ckeditor import CKEditor
from flask_login import LoginManager
from flask_mail import Mail
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import MetaData, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase

from .config import config_map


class Base(DeclarativeBase):
    # Єдиний стиль іменування обмежень, щоб Alembic генерував міграції з іменами
    metadata = MetaData(naming_convention={
        "ix": "ix_%(column_0_label)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    })


db = SQLAlchemy(model_class=Base)


@event.listens_for(Engine, "connect")
def sqlite_unicode_lower(dbapi_connection, connection_record):
    """Вбудована lower() у SQLite змінює регістр лише латиниці.

    ilike() компілюється в lower(x) LIKE lower(y), тож підміняємо lower() на Python-версію,
    щоб пошук «коваль» знаходив «Коваль». Інші СКБД (PostgreSQL) не зачіпаємо.
    """
    if type(dbapi_connection).__module__.startswith("sqlite3"):
        dbapi_connection.create_function("lower", 1, lambda value: value.lower() if isinstance(value, str) else value,
                                         deterministic=True)
migrate = Migrate()
bcrypt = Bcrypt()
login_manager = LoginManager()
mail = Mail()
csrf = CSRFProtect()
ckeditor = CKEditor()
babel = Babel()  # локалізація інтерфейсу Flask-Admin українською
# Куди перенаправляти неавторизованих користувачів і з яким повідомленням
login_manager.login_view = "users.login"
login_manager.login_message = "Увійдіть, щоб переглянути цю сторінку."
login_manager.login_message_category = "warning"


def configure_contact_logger(app):
    """Логер, який дописує повідомлення з контактної форми у файл."""
    logger = logging.getLogger("contact_form")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        os.makedirs(os.path.dirname(app.config["CONTACT_LOG"]), exist_ok=True)
        handler = logging.FileHandler(app.config["CONTACT_LOG"], encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(message)s"))
        logger.addHandler(handler)


def create_app(config_name=None):
    """Application factory: створює застосунок для вказаного середовища."""
    config_name = config_name or os.environ.get("FLASK_CONFIG", "development")

    app = Flask(__name__)
    app.config.from_object(config_map[config_name])
    app.json.ensure_ascii = False  # кирилиця в JSON-відповідях API без \u-екранування

    db.init_app(app)
    migrate.init_app(app, db)
    bcrypt.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)
    csrf.init_app(app)  # CSRF-захист для всіх POST-запитів, зокрема з fetch()
    ckeditor.init_app(app)
    babel.init_app(app, default_locale="uk")
    configure_contact_logger(app)
    os.makedirs(app.config["MEDIA_FOLDER"], exist_ok=True)

    from .views import main_bp
    app.register_blueprint(main_bp)

    from .users import user_bp
    app.register_blueprint(user_bp)

    from .products import products_bp
    app.register_blueprint(products_bp)

    from .posts import post_bp
    app.register_blueprint(post_bp)

    from .social import social_bp
    app.register_blueprint(social_bp)

    from .api import api_bp
    app.register_blueprint(api_bp)

    from .notifications import notifications_bp
    app.register_blueprint(notifications_bp)

    from .admin import init_admin
    init_admin(app)

    from .commands import register_commands
    register_commands(app)

    @app.route("/media/<path:filename>")
    def media(filename):
        """Віддає завантажені користувачами файли (аватари, зображення постів)."""
        return send_from_directory(app.config["MEDIA_FOLDER"], filename)

    @app.errorhandler(404)
    def page_not_found(error):
        return render_template("404.html", title="Сторінку не знайдено"), 404

    @app.errorhandler(403)
    def forbidden(error):
        return render_template("error.html", title="Доступ заборонено", code=403,
                               message="У вас немає прав на цю дію."), 403

    @app.errorhandler(413)
    def too_large(error):
        return render_template("error.html", title="Завеликий файл", code=413,
                               message="Файл перевищує допустимий розмір."), 413

    return app
