"""Розмежування прав доступу до постів і коментарів."""
from functools import wraps

from flask import abort
from flask_login import current_user


def can_edit_post(post) -> bool:
    """Редагувати й видаляти пост може його автор або адміністратор."""
    return current_user.is_authenticated and (post.user_id == current_user.id or current_user.is_admin)


def can_edit_comment(comment) -> bool:
    """Коментар редагує лише його автор або адміністратор."""
    return current_user.is_authenticated and (comment.user_id == current_user.id or current_user.is_admin)


def can_delete_comment(comment) -> bool:
    """Видалити коментар може його автор, автор поста (модерація) або адміністратор."""
    return can_edit_comment(comment) or (
        current_user.is_authenticated and comment.post.user_id == current_user.id)


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)
    return wrapper
