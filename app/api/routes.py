"""REST API соцмережі: /api/v1/…

Автентифікація — сесія Flask-Login (той самий вхід, що й на сайті),
змінювальні запити (POST/DELETE) захищені CSRF-токеном у заголовку X-CSRFToken.
"""
from functools import wraps

from flask import jsonify, request, abort, current_app, render_template, url_for
from flask_login import current_user

from app import db
from app.posts.models import Post
from app.users.models import User
from . import api_bp
from .openapi import build_spec


def api_login_required(view):
    """Для API замість перенаправлення на сторінку входу повертаємо 401 Unauthorized."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            abort(401, description="Потрібна автентифікація.")
        return view(*args, **kwargs)
    return wrapper


def get_visible_post(post_id: int) -> Post:
    post = db.get_or_404(Post, post_id, description="Пост не знайдено.")
    if not post.is_active:
        abort(404, description="Пост не знайдено.")
    return post


def get_user(username: str) -> User:
    return db.first_or_404(db.select(User).where(User.username == username), description="Користувача не знайдено.")


# --- Пости ---
@api_bp.get("/posts")
def list_posts():
    per_page = min(request.args.get("per_page", current_app.config["POSTS_PER_PAGE"], type=int), 50)
    stmt = db.select(Post).where(Post.is_active).order_by(Post.posted.desc())
    author = request.args.get("author")
    if author:
        stmt = stmt.join(Post.user).where(User.username == author)
    pagination = db.paginate(stmt, per_page=per_page, error_out=False)
    return jsonify({
        "items": [post.to_dict(current_user) for post in pagination.items],
        "page": pagination.page,
        "pages": pagination.pages,
        "total": pagination.total,
    })


@api_bp.get("/posts/<int:post_id>")
def get_post(post_id):
    return jsonify(get_visible_post(post_id).to_dict(current_user))


# --- Лайки ---
@api_bp.post("/posts/<int:post_id>/like")
@api_login_required
def like_post(post_id):
    post = get_visible_post(post_id)
    created = False
    if not post.is_liked_by(current_user):
        post.liked_by.append(current_user._get_current_object())
        db.session.commit()
        created = True
        from app.notifications.service import notify_like
        notify_like(post, current_user._get_current_object())
    return jsonify({"liked": True, "likes": post.likes_count}), 201 if created else 200


@api_bp.delete("/posts/<int:post_id>/like")
@api_login_required
def unlike_post(post_id):
    post = get_visible_post(post_id)
    if post.is_liked_by(current_user):
        post.liked_by.remove(current_user._get_current_object())
        db.session.commit()
    return jsonify({"liked": False, "likes": post.likes_count})


# --- Обране ---
@api_bp.post("/posts/<int:post_id>/bookmark")
@api_login_required
def bookmark_post(post_id):
    post = get_visible_post(post_id)
    created = False
    if not post.is_bookmarked_by(current_user):
        post.bookmarked_by.append(current_user._get_current_object())
        db.session.commit()
        created = True
    return jsonify({"bookmarked": True}), 201 if created else 200


@api_bp.delete("/posts/<int:post_id>/bookmark")
@api_login_required
def unbookmark_post(post_id):
    post = get_visible_post(post_id)
    if post.is_bookmarked_by(current_user):
        post.bookmarked_by.remove(current_user._get_current_object())
        db.session.commit()
    return jsonify({"bookmarked": False})


# --- Користувачі та підписки ---
@api_bp.get("/users/<string:username>")
def get_user_info(username):
    user = get_user(username)
    data = user.to_dict()
    data["is_following"] = current_user.is_authenticated and current_user.is_following(user)
    return jsonify(data)


@api_bp.post("/users/<string:username>/follow")
@api_login_required
def follow_user(username):
    user = get_user(username)
    if user == current_user:
        abort(400, description="Не можна підписатися на самого себе.")
    created = current_user.follow(user)
    if created:
        db.session.commit()
        from app.notifications.service import notify_follow
        notify_follow(user, current_user._get_current_object())
    return jsonify({"following": True, "followers": len(user.followers)}), 201 if created else 200


@api_bp.delete("/users/<string:username>/follow")
@api_login_required
def unfollow_user(username):
    user = get_user(username)
    if current_user.unfollow(user):
        db.session.commit()
    return jsonify({"following": False, "followers": len(user.followers)})


# --- Сповіщення ---
@api_bp.get("/notifications/unread")
@api_login_required
def unread_notifications():
    """Лічильник для дзвіночка: сторінка періодично оновлює його без перезавантаження."""
    from app.notifications.models import Notification
    count = db.session.scalar(db.select(db.func.count(Notification.id)).where(
        Notification.user_id == current_user.id, Notification.is_read.is_(False)))
    return jsonify({"unread": count})


# --- Документація ---
@api_bp.get("/openapi.json")
def openapi_spec():
    return jsonify(build_spec(url_for("api.list_posts", _external=False).rsplit("/posts", 1)[0]))


@api_bp.get("/docs")
def docs():
    return render_template("api/docs.html", title="REST API")
