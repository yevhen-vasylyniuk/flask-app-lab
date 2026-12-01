"""Адміністративна панель (Flask-Admin): користувачі, пости, коментарі, теги та статистика."""
from datetime import date, timedelta

from flask import redirect, url_for, request, abort
from flask_admin import Admin, AdminIndexView, expose
from flask_admin.contrib.sqla import ModelView
from flask_admin.menu import MenuLink
from flask_admin.theme import Bootstrap4Theme
from flask_login import current_user
from flask_wtf import FlaskForm
from sqlalchemy import func
from wtforms import SelectField, SelectChoice

from app import db
from app.notifications.models import Notification
from app.posts.forms import CATEGORY_CHOICES
from app.posts.models import Post, Comment, Tag, post_likes
from app.sanitize import clean_html
from app.users.models import User, ROLE_USER, ROLE_ADMIN


class AdminAccessMixin:
    """Доступ до адмінки лише для користувачів з роллю admin."""

    def is_accessible(self):
        return current_user.is_authenticated and current_user.is_admin

    def inaccessible_callback(self, name, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("users.login", next=request.full_path.rstrip("?")))
        abort(403)


class AdminForm(FlaskForm):
    """Форма адмінки з CSRF-токеном Flask-WTF.

    Валідатор унікальності Flask-Admin порівнює запис із form._obj, тому зберігаємо його.
    """

    def __init__(self, *args, **kwargs):
        self._obj = kwargs.get("obj")
        super().__init__(*args, **kwargs)


class SecureModelView(AdminAccessMixin, ModelView):
    form_base_class = AdminForm
    page_size = 20
    can_view_details = True


class UserAdmin(SecureModelView):
    can_create = False  # акаунти створюються через реєстрацію (з хешуванням пароля)
    column_list = ("id", "username", "email", "role", "created_at", "posts")
    column_searchable_list = ("username", "email")
    column_filters = ("role", "created_at")
    column_sortable_list = ("id", "username", "email", "role", "created_at")
    column_labels = {"username": "Ім'я", "role": "Роль", "created_at": "Зареєстрований", "posts": "Постів"}
    column_formatters = {"posts": lambda view, context, model, name: len(model.posts)}
    column_details_exclude_list = ("password",)
    form_columns = ("username", "email", "role")
    form_overrides = {"role": SelectField}
    form_args = {"role": {"choices": [SelectChoice(ROLE_USER, "Користувач"), SelectChoice(ROLE_ADMIN, "Адміністратор")],
                          "label": "Роль"}}

    def on_model_delete(self, model):
        if model == current_user:
            raise ValueError("Не можна видалити власний акаунт адміністратора.")


class PostAdmin(SecureModelView):
    column_list = ("id", "title", "user", "category", "is_active", "posted", "likes", "comments")
    column_searchable_list = ("title", "content")
    column_filters = ("category", "is_active", "posted", "user.username")
    column_sortable_list = ("id", "title", "category", "is_active", "posted")
    column_default_sort = ("posted", True)
    column_editable_list = ("is_active",)
    column_labels = {"title": "Заголовок", "user": "Автор", "category": "Категорія", "is_active": "Показується",
                     "posted": "Опубліковано", "likes": "Лайків", "comments": "Коментарів", "content": "Текст",
                     "tags": "Теги", "user.username": "Автор"}
    column_formatters = {
        "user": lambda view, context, model, name: model.user.username if model.user else "—",
        "likes": lambda view, context, model, name: model.likes_count,
        "comments": lambda view, context, model, name: len(model.comments),
    }
    form_columns = ("title", "content", "category", "is_active", "posted", "user", "tags")
    form_overrides = {"category": SelectField}
    form_args = {"category": {"choices": [SelectChoice(value, label) for value, label in CATEGORY_CHOICES]}}
    form_widget_args = {"content": {"rows": 10}}
    column_choices = {"category": CATEGORY_CHOICES}

    def on_model_change(self, form, model, is_created):
        model.content = clean_html(model.content)  # ті самі правила захисту від XSS, що й на сайті


class CommentAdmin(SecureModelView):
    can_create = False
    column_list = ("id", "body", "user", "post", "created_at")
    column_searchable_list = ("body",)
    column_filters = ("created_at", "user.username")
    column_default_sort = ("created_at", True)
    column_labels = {"body": "Коментар", "user": "Автор", "post": "Пост", "created_at": "Створено",
                     "user.username": "Автор"}
    column_formatters = {
        "user": lambda view, context, model, name: model.user.username,
        "post": lambda view, context, model, name: model.post.title,
        "body": lambda view, context, model, name: model.body[:80],
    }
    form_columns = ("body",)


class TagAdmin(SecureModelView):
    column_list = ("id", "name", "posts")
    column_searchable_list = ("name",)
    column_labels = {"name": "Назва", "posts": "Постів"}
    column_formatters = {"posts": lambda view, context, model, name: len(model.posts)}
    form_columns = ("name",)


def daily_counts(column, days=14):
    """Кількість записів по днях за останні N днів (для графіків)."""
    start = date.today() - timedelta(days=days - 1)
    rows = db.session.execute(
        db.select(func.date(column), func.count()).where(func.date(column) >= start.isoformat())
        .group_by(func.date(column))).all()
    counts = {str(day): total for day, total in rows}
    labels = [(start + timedelta(days=offset)) for offset in range(days)]
    return [d.strftime("%d.%m") for d in labels], [counts.get(d.isoformat(), 0) for d in labels]


class DashboardView(AdminAccessMixin, AdminIndexView):
    @expose("/")
    def index(self):
        totals = {
            "Користувачів": db.session.scalar(db.select(func.count(User.id))),
            "Постів": db.session.scalar(db.select(func.count(Post.id))),
            "Коментарів": db.session.scalar(db.select(func.count(Comment.id))),
            "Лайків": db.session.scalar(db.select(func.count()).select_from(post_likes)),
            "Сповіщень": db.session.scalar(db.select(func.count(Notification.id))),
        }
        labels, posts = daily_counts(Post.posted)
        _, comments = daily_counts(Comment.created_at)
        _, likes = daily_counts(post_likes.c.created_at)

        # Найактивніші користувачі: пости + коментарі + отримані лайки
        posts_count = db.select(func.count(Post.id)).where(Post.user_id == User.id).scalar_subquery()
        comments_count = db.select(func.count(Comment.id)).where(Comment.user_id == User.id).scalar_subquery()
        likes_count = (db.select(func.count()).select_from(post_likes).join(Post, Post.id == post_likes.c.post_id)
                       .where(Post.user_id == User.id).scalar_subquery())
        top_users = db.session.execute(
            db.select(User.username, posts_count, comments_count, likes_count)
            .order_by((posts_count + comments_count + likes_count).desc()).limit(5)).all()

        categories = db.session.execute(
            db.select(Post.category, func.count()).group_by(Post.category)).all()
        category_names = dict(CATEGORY_CHOICES)

        return self.render("admin/dashboard.html", totals=totals, labels=labels, posts=posts,
                           comments=comments, likes=likes, top_users=top_users,
                           category_labels=[category_names.get(c, c) for c, _ in categories],
                           category_values=[n for _, n in categories])


def init_admin(app):
    admin = Admin(app, name="FlaskSocial Admin", index_view=DashboardView(name="Статистика"),
                  theme=Bootstrap4Theme(swatch=app.config.get("FLASK_ADMIN_SWATCH", "default"), fluid=True))
    admin.add_view(UserAdmin(User, db, name="Користувачі"))
    admin.add_view(PostAdmin(Post, db, name="Пости"))
    admin.add_view(CommentAdmin(Comment, db, name="Коментарі"))
    admin.add_view(TagAdmin(Tag, db, name="Теги"))
    admin.add_link(MenuLink(name="← На сайт", url="/post"))
    return admin
