from flask import render_template, redirect, url_for, flash, request, current_app, abort
from flask_login import login_required, current_user
from sqlalchemy import or_, func
from sqlalchemy.orm import selectinload, joinedload

from app import db
from app.media import save_image, delete_image, InvalidImage
from app.notifications.service import notify_follow
from app.posts.models import Post, Tag, bookmarks
from app.users.models import User, Profile, follows
from app.utils import redirect_back
from . import social_bp
from .forms import ProfileForm, EmptyForm, SearchForm


def get_user_or_404(username: str) -> User:
    return db.first_or_404(db.select(User).where(User.username == username))


@social_bp.route("/u/<string:username>")
def profile(username):
    user = get_user_or_404(username)
    stmt = db.select(Post).where(Post.user_id == user.id)
    # Приховані пости бачить лише автор або адміністратор
    if not (current_user.is_authenticated and (current_user.id == user.id or current_user.is_admin)):
        stmt = stmt.where(Post.is_active)
    pagination = db.paginate(stmt.order_by(Post.posted.desc()),
                             per_page=current_app.config["POSTS_PER_PAGE"])
    return render_template("social/profile.html", title=user.display_name, user=user,
                           pagination=pagination, form=EmptyForm())


@social_bp.route("/u/<string:username>/followers")
def followers(username):
    user = get_user_or_404(username)
    return render_template("social/follow_list.html", title=f"Підписники {user.username}", user=user,
                           users=user.followers, heading="Підписники", form=EmptyForm())


@social_bp.route("/u/<string:username>/following")
def following(username):
    user = get_user_or_404(username)
    return render_template("social/follow_list.html", title=f"Підписки {user.username}", user=user,
                           users=user.following, heading="Підписки", form=EmptyForm())


@social_bp.route("/u/<string:username>/follow", methods=["POST"])
@login_required
def follow(username):
    user = get_user_or_404(username)
    if not EmptyForm().validate_on_submit():
        abort(400)
    if user == current_user:
        flash("Не можна підписатися на самого себе.", "warning")
    elif current_user.follow(user):
        db.session.commit()
        notify_follow(user, current_user._get_current_object())
        flash(f"Ви підписалися на {user.username}.", "success")
    return redirect_back(url_for("social.profile", username=username))


@social_bp.route("/u/<string:username>/unfollow", methods=["POST"])
@login_required
def unfollow(username):
    user = get_user_or_404(username)
    if not EmptyForm().validate_on_submit():
        abort(400)
    if current_user.unfollow(user):
        db.session.commit()
        flash(f"Ви відписалися від {user.username}.", "info")
    return redirect_back(url_for("social.profile", username=username))


@social_bp.route("/settings/profile", methods=["GET", "POST"])
@login_required
def edit_profile():
    profile = current_user.get_profile()
    form = ProfileForm(obj=profile)

    if form.validate_on_submit():
        profile.full_name = form.full_name.data or None
        profile.bio = form.bio.data or None
        profile.location = form.location.data or None
        profile.website = form.website.data or None
        profile.email_notifications = form.email_notifications.data

        if form.remove_avatar.data and profile.avatar:
            delete_image(profile.avatar)
            profile.avatar = None
        if form.avatar.data:
            try:
                new_avatar = save_image(form.avatar.data, "avatars", (256, 256), crop=True)
            except InvalidImage as error:
                form.avatar.errors.append(str(error))
                return render_template("social/edit_profile.html", title="Редагування профілю", form=form)
            delete_image(profile.avatar)
            profile.avatar = new_avatar

        db.session.commit()
        flash("Профіль оновлено.", "success")
        return redirect(url_for("social.profile", username=current_user.username))

    if request.method == "POST":
        flash("Профіль не збережено. Виправте помилки у формі.", "danger")
    return render_template("social/edit_profile.html", title="Редагування профілю", form=form)


@social_bp.route("/people")
def people():
    stmt = db.select(User).order_by(User.created_at.desc(), User.id.desc())
    pagination = db.paginate(stmt, per_page=current_app.config["USERS_PER_PAGE"])
    return render_template("social/people.html", title="Люди", pagination=pagination, form=EmptyForm())


def post_list_options(stmt):
    """Eager loading авторів, профілів і тегів — без проблеми N+1 у списках постів."""
    return stmt.options(joinedload(Post.user).joinedload(User.profile), selectinload(Post.tags),
                        selectinload(Post.comments), selectinload(Post.liked_by),
                        selectinload(Post.bookmarked_by))


def suggested_users(limit=5):
    """Рекомендації: найпопулярніші користувачі, на яких ще немає підписки."""
    followers_count = (db.select(func.count()).select_from(follows)
                       .where(follows.c.followed_id == User.id).scalar_subquery())
    stmt = db.select(User).order_by(followers_count.desc(), User.id.desc()).limit(limit)
    if current_user.is_authenticated:
        followed_ids = db.select(follows.c.followed_id).where(follows.c.follower_id == current_user.id)
        stmt = stmt.where(User.id != current_user.id, User.id.not_in(followed_ids))
    return db.session.scalars(stmt).all()


@social_bp.route("/feed")
@login_required
def feed():
    """Персональна стрічка: пости тих, на кого підписаний користувач, і його власні."""
    followed_ids = db.select(follows.c.followed_id).where(follows.c.follower_id == current_user.id)
    stmt = (db.select(Post)
            .where(Post.is_active, or_(Post.user_id.in_(followed_ids), Post.user_id == current_user.id))
            .order_by(Post.posted.desc()))
    pagination = db.paginate(post_list_options(stmt), per_page=current_app.config["POSTS_PER_PAGE"])
    return render_template("social/feed.html", title="Стрічка", pagination=pagination,
                           suggestions=suggested_users(), form=EmptyForm())


@social_bp.route("/search")
def search():
    """Пошук публікацій (заголовок, текст, теги) або користувачів (ім'я, профіль)."""
    form = SearchForm(request.args)
    query = (form.q.data or "").strip()
    kind = request.args.get("type", "posts")
    if kind not in ("posts", "users"):
        kind = "posts"

    pagination = None
    if query and form.validate():
        pattern = f"%{query}%"  # параметр передається в SQL окремо — без SQL-ін'єкцій
        if kind == "users":
            stmt = (db.select(User).outerjoin(User.profile)
                    .where(or_(User.username.ilike(pattern), Profile.full_name.ilike(pattern),
                               Profile.bio.ilike(pattern)))
                    .order_by(User.username))
            per_page = current_app.config["USERS_PER_PAGE"]
        else:
            stmt = (db.select(Post)
                    .where(Post.is_active, or_(Post.title.ilike(pattern), Post.content.ilike(pattern),
                                               Post.tags.any(Tag.name.ilike(pattern))))
                    .order_by(Post.posted.desc()))
            stmt = post_list_options(stmt)
            per_page = current_app.config["POSTS_PER_PAGE"]
        pagination = db.paginate(stmt, per_page=per_page)

    return render_template("social/search.html", title="Пошук", form=form, query=query, kind=kind,
                           pagination=pagination, follow_form=EmptyForm())


@social_bp.route("/favorites")
@login_required
def favorites():
    """Обране: пости, збережені користувачем, від нових закладок до старих."""
    stmt = (db.select(Post).join(bookmarks, bookmarks.c.post_id == Post.id)
            .where(bookmarks.c.user_id == current_user.id, Post.is_active)
            .order_by(bookmarks.c.created_at.desc()))
    pagination = db.paginate(post_list_options(stmt), per_page=current_app.config["POSTS_PER_PAGE"])
    return render_template("social/favorites.html", title="Обране", pagination=pagination)
