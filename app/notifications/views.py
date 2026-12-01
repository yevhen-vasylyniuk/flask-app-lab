from flask import render_template, redirect, url_for, current_app, abort
from flask_login import login_required, current_user
from sqlalchemy import update

from app import db
from app.social.forms import EmptyForm
from . import notifications_bp
from .models import Notification


@notifications_bp.app_context_processor
def inject_unread_count():
    """Кількість непрочитаних сповіщень для дзвіночка в меню (на кожній сторінці)."""
    if not current_user.is_authenticated:
        return {"unread_notifications": 0}
    count = db.session.scalar(db.select(db.func.count(Notification.id)).where(
        Notification.user_id == current_user.id, Notification.is_read.is_(False)))
    return {"unread_notifications": count}


@notifications_bp.route("")
@login_required
def index():
    stmt = (db.select(Notification).where(Notification.user_id == current_user.id)
            .order_by(Notification.created_at.desc(), Notification.id.desc()))
    pagination = db.paginate(stmt, per_page=current_app.config["NOTIFICATIONS_PER_PAGE"])
    # Запам'ятовуємо, які сповіщення нові (їх підсвітимо), і позначаємо переглянуті прочитаними
    unread_ids = {n.id for n in pagination.items if not n.is_read}
    if unread_ids:
        db.session.execute(update(Notification).where(Notification.id.in_(unread_ids)).values(is_read=True))
        db.session.commit()
    return render_template("notifications/index.html", title="Сповіщення", pagination=pagination,
                           unread_ids=unread_ids, form=EmptyForm())


@notifications_bp.route("/read-all", methods=["POST"])
@login_required
def read_all():
    if not EmptyForm().validate_on_submit():
        abort(400)
    db.session.execute(update(Notification).where(Notification.user_id == current_user.id,
                                                  Notification.is_read.is_(False)).values(is_read=True))
    db.session.commit()
    return redirect(url_for("notifications.index"))
