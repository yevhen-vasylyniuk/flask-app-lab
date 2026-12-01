import os

from dotenv import load_dotenv

load_dotenv()  # завантажує змінні з .env

# Корінь проєкту (на рівень вище папки app)
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class Config:
    """Базова конфігурація для всіх середовищ."""
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Журнал SQL-запитів вмикається змінною середовища: SQLALCHEMY_ECHO=1 flask shell
    SQLALCHEMY_ECHO = os.environ.get("SQLALCHEMY_ECHO") == "1"

    # Лог-файл для повідомлень з контактної форми
    CONTACT_LOG = os.path.join(BASE_DIR, "logs", "contacts.log")

    # TinyDB-сховище товарів
    PRODUCTS_DB = os.path.join(BASE_DIR, "data", "products.json")

    # Зображення товарів: каталог static/uploads блюпринта products
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "app", "products", "static", "uploads")
    MAX_IMAGE_SIZE = 2 * 1024 * 1024        # 2 МБ на одне зображення
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024    # 5 МБ на весь запит

    # Медіафайли соцмережі (аватари, зображення постів) — поза кодом, у папці media/
    MEDIA_FOLDER = os.environ.get("MEDIA_FOLDER", os.path.join(BASE_DIR, "media"))
    ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "gif"}

    # Пагінація
    POSTS_PER_PAGE = 6
    USERS_PER_PAGE = 10
    NOTIFICATIONS_PER_PAGE = 15

    # Електронна пошта (Flask-Mail); параметри доступу — лише зі змінних середовища
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "localhost")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 1025))
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS") == "1"
    MAIL_USE_SSL = os.environ.get("MAIL_USE_SSL") == "1"
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", "Flask Social <noreply@flask-social.local>")
    MAIL_LOG = os.path.join(BASE_DIR, "logs", "mail.log")

    # Візуальний редактор CKEditor
    CKEDITOR_PKG_TYPE = "standard"
    CKEDITOR_LANGUAGE = "uk"
    CKEDITOR_HEIGHT = 320

    # Flask-Admin
    FLASK_ADMIN_SWATCH = "cosmo"


class DevelopmentConfig(Config):
    """Режим розробки: налагодження і локальна SQLite у папці instance."""
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///data.sqlite")


class TestingConfig(Config):
    """Тести: окрема in-memory SQLite, без CSRF."""
    TESTING = True
    WTF_CSRF_ENABLED = False
    BCRYPT_LOG_ROUNDS = 4  # швидше хешування в тестах
    MAIL_SUPPRESS_SEND = True  # листи не надсилаються, а лише записуються
    MEDIA_FOLDER = os.path.join(BASE_DIR, "instance", "test_media")
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


class ProductionConfig(Config):
    """Продакшн: без налагодження, база з DATABASE_URL."""
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///prod.sqlite")


config_map = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
