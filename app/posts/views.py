from flask import render_template, redirect, url_for, flash, request, current_app, abort
from flask_login import current_user, login_required

from app import db
from app.media import save_image, delete_image, InvalidImage
from app.permissions import can_edit_post
from app.sanitize import clean_html
from . import post_bp
from .forms import PostForm, ConfirmDeleteForm, CATEGORY_CHOICES
from .models import Post, Tag


@post_bp.context_processor
def inject_helpers():
    return {"category_names": dict(CATEGORY_CHOICES), "can_edit_post": can_edit_post}


def fill_post(post, form):
    """Переносить дані з форми в модель (назви полів форми і моделі відрізняються)."""
    post.title = form.title.data
    post.content = clean_html(form.content.data)  # у БД потрапляє лише безпечний HTML
    post.posted = form.publish_date.data
    post.category = form.category.data
    post.is_active = form.enabled.data
    post.tags = list(db.session.scalars(db.select(Tag).where(Tag.id.in_(form.tags.data or []))))


def save_post_image(post, form) -> bool:
    """Зберігає нове зображення поста. Повертає False, якщо файл некоректний."""
    if form.remove_image.data and post.image:
        delete_image(post.image)
        post.image = None
    if form.image.data:
        try:
            new_image = save_image(form.image.data, "posts", (1200, 800))
        except InvalidImage as error:
            form.image.errors.append(str(error))
            return False
        delete_image(post.image)
        post.image = new_image
    return True


def get_post_for_edit(id):
    post = db.get_or_404(Post, id)
    if not can_edit_post(post):
        abort(403)
    return post


@post_bp.route("")
def get_posts():
    """Усі публікації з фільтром за тегом або категорією та пагінацією."""
    stmt = db.select(Post).where(Post.is_active)
    tag_name = request.args.get("tag")
    category = request.args.get("category")
    if tag_name:
        stmt = stmt.where(Post.tags.any(Tag.name == tag_name))
    if category:
        stmt = stmt.where(Post.category == category)

    pagination = db.paginate(stmt.order_by(Post.posted.desc()),
                             per_page=current_app.config["POSTS_PER_PAGE"])
    filters = {key: value for key, value in (("tag", tag_name), ("category", category)) if value}
    tags = db.session.scalars(db.select(Tag).order_by(Tag.name)).all()
    return render_template("posts.html", title="Пости", pagination=pagination, filters=filters, tags=tags)


@post_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_post():
    form = PostForm()

    if form.validate_on_submit():
        post = Post(user_id=current_user.id)
        fill_post(post, form)
        if save_post_image(post, form):
            db.session.add(post)
            db.session.commit()
            flash("Пост успішно додано.", "success")
            return redirect(url_for("posts.detail_post", id=post.id))

    if request.method == "POST":
        flash("Пост не додано. Виправте помилки у формі.", "danger")

    return render_template("add_post.html", title="Новий пост", form=form, heading="Новий пост")


@post_bp.route("/<int:id>")
def detail_post(id):
    post = db.get_or_404(Post, id)
    # Прихований пост бачать лише автор та адміністратор
    if not post.is_active and not can_edit_post(post):
        abort(404)
    return render_template("detail_post.html", title=post.title, post=post)


@post_bp.route("/<int:id>/update", methods=["GET", "POST"])
@login_required
def update_post(id):
    post = get_post_for_edit(id)
    form = PostForm(obj=post)

    if request.method == "GET":
        # Назви полів форми і моделі різні, тому ці поля заповнюємо вручну
        form.publish_date.data = post.posted
        form.enabled.data = post.is_active
        form.tags.data = [tag.id for tag in post.tags]

    if form.validate_on_submit():
        fill_post(post, form)
        if save_post_image(post, form):
            db.session.commit()
            flash("Пост успішно оновлено.", "success")
            return redirect(url_for("posts.detail_post", id=post.id))

    if request.method == "POST":
        flash("Зміни не збережено. Виправте помилки у формі.", "danger")

    return render_template("add_post.html", title="Редагування поста", form=form,
                           heading="Редагування поста", post=post)


@post_bp.route("/<int:id>/delete", methods=["GET", "POST"])
@login_required
def delete_post(id):
    post = get_post_for_edit(id)
    form = ConfirmDeleteForm()

    if form.validate_on_submit():
        delete_image(post.image)
        db.session.delete(post)
        db.session.commit()
        flash(f"Пост видалено: «{post.title}».", "success")
        return redirect(url_for("posts.get_posts"))

    return render_template("delete_confirm.html", title="Видалення поста", post=post, form=form)
