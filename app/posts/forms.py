from datetime import datetime

import bleach
from flask_ckeditor import CKEditorField
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import (StringField, BooleanField, SelectField, SelectMultipleField, SelectChoice, SubmitField,
                     TextAreaField, HiddenField)
from wtforms.fields import DateTimeLocalField
from wtforms.validators import DataRequired, Length, ValidationError, Optional

from app import db
from app.sanitize import clean_html
from .models import Tag

CATEGORY_CHOICES = [
    ("news", "Новини"),
    ("publication", "Публікація"),
    ("tech", "Технології"),
    ("other", "Інше"),
]

IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp", "gif"]


class PostForm(FlaskForm):
    title = StringField(
        "Заголовок",
        validators=[
            DataRequired(message="Вкажіть заголовок."),
            Length(max=150, message="Заголовок має бути не довшим за 150 символів."),
        ],
    )
    # Візуальний редактор CKEditor: користувач форматує текст, а сервер очищує HTML
    content = CKEditorField("Текст поста", validators=[DataRequired(message="Напишіть текст поста.")])
    image = FileField("Зображення", validators=[
        FileAllowed(IMAGE_EXTENSIONS, "Дозволені лише зображення: JPG, PNG, WEBP, GIF.")])
    remove_image = BooleanField("Видалити поточне зображення")
    enabled = BooleanField("Показувати пост на сайті", default=True)
    publish_date = DateTimeLocalField(
        "Дата публікації",
        format="%Y-%m-%dT%H:%M",
        default=datetime.now,
        validators=[DataRequired(message="Вкажіть дату й час публікації.")],
    )
    category = SelectField(
        "Категорія",
        choices=[SelectChoice(value, label) for value, label in CATEGORY_CHOICES],
        validators=[DataRequired(message="Оберіть категорію.")],
    )
    tags = SelectMultipleField("Теги", coerce=int, render_kw={"size": 4})
    submit = SubmitField("Зберегти")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        tags = db.session.scalars(db.select(Tag).order_by(Tag.name))
        self.tags.choices = [SelectChoice(tag.id, tag.name) for tag in tags]

    def validate_content(self, field):
        # Після очищення від небезпечних тегів у пості має лишитися текст
        if not bleach.clean(clean_html(field.data), tags=set(), strip=True).strip():
            raise ValidationError("Напишіть текст поста.")


class ConfirmDeleteForm(FlaskForm):
    """Форма підтвердження видалення (лише CSRF-токен і кнопка)."""
    submit = SubmitField("Так, видалити")


class CommentForm(FlaskForm):
    body = TextAreaField("Коментар", render_kw={"rows": 3}, validators=[
        DataRequired(message="Коментар не може бути порожнім."),
        Length(max=1000, message="Коментар має бути не довшим за 1000 символів."),
    ])
    parent_id = HiddenField(validators=[Optional()])  # id коментаря, на який відповідаємо
    submit = SubmitField("Надіслати")
