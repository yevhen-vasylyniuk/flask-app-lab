from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import StringField, TextAreaField, BooleanField, SubmitField
from wtforms.validators import Length, Optional, URL

IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp", "gif"]


class EmptyForm(FlaskForm):
    """Форма лише з CSRF-токеном — для кнопок «Підписатися», «Видалити» тощо."""
    submit = SubmitField("OK")


class ProfileForm(FlaskForm):
    full_name = StringField("Повне ім'я", validators=[
        Optional(), Length(max=80, message="Не довше за 80 символів.")])
    bio = TextAreaField("Про себе", render_kw={"rows": 4}, validators=[
        Optional(), Length(max=500, message="Не довше за 500 символів.")])
    location = StringField("Місто", validators=[
        Optional(), Length(max=80, message="Не довше за 80 символів.")])
    website = StringField("Вебсайт", validators=[
        Optional(), URL(message="Вкажіть адресу у форматі https://…"), Length(max=200)])
    avatar = FileField("Аватар", validators=[
        FileAllowed(IMAGE_EXTENSIONS, "Дозволені лише зображення: JPG, PNG, WEBP, GIF.")])
    remove_avatar = BooleanField("Видалити поточний аватар")
    email_notifications = BooleanField("Надсилати сповіщення на email")
    submit = SubmitField("Зберегти профіль")


class SearchForm(FlaskForm):
    class Meta:
        csrf = False  # пошук — це GET-запит, токен не потрібен

    q = StringField("Пошук", validators=[Length(max=100)])
