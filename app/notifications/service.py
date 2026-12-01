"""Обробники подій соцмережі: створюють внутрішні сповіщення та надсилають листи."""
from flask import url_for

from app import db
from app.email import send_email
from .models import Notification, KIND_FOLLOW, KIND_LIKE, KIND_COMMENT, KIND_REPLY


def _wants_email(user) -> bool:
    return user.profile is None or user.profile.email_notifications


def _notify(recipient, actor, kind, post=None, comment=None) -> Notification | None:
    if recipient is None or recipient == actor:
        return None  # не сповіщаємо користувача про його власні дії
    notification = Notification(user=recipient, actor=actor, kind=kind, post=post, comment=comment)
    db.session.add(notification)
    db.session.commit()
    return notification


def notify_like(post, actor):
    # Не дублюємо: одне непрочитане сповіщення про лайк від тієї ж людини
    exists = db.session.scalar(db.select(Notification.id).where(
        Notification.kind == KIND_LIKE, Notification.post_id == post.id,
        Notification.actor_id == actor.id, Notification.is_read.is_(False)))
    if not exists:
        _notify(post.user, actor, KIND_LIKE, post=post)


def notify_follow(user, actor):
    if _notify(user, actor, KIND_FOLLOW) and _wants_email(user):
        send_email(user.email, f"{actor.username} підписався(-лась) на вас", "new_follower",
                   user=user, actor=actor,
                   profile_url=url_for("social.profile", username=actor.username, _external=True))


def notify_comment(comment):
    post_url = url_for("posts.detail_post", id=comment.post_id, _external=True, _anchor=f"comment-{comment.id}")
    recipients = []
    if comment.parent and comment.parent.user != comment.user:
        recipients.append((comment.parent.user, KIND_REPLY))
    if comment.post.user and comment.post.user not in [user for user, _ in recipients]:
        recipients.append((comment.post.user, KIND_COMMENT))

    for recipient, kind in recipients:
        if _notify(recipient, comment.user, kind, post=comment.post, comment=comment) and _wants_email(recipient):
            subject = ("Нова відповідь на ваш коментар" if kind == KIND_REPLY
                       else f"Новий коментар до «{comment.post.title}»")
            send_email(recipient.email, subject, "new_comment", user=recipient, comment=comment,
                       is_reply=kind == KIND_REPLY, post_url=post_url)
