from flask import render_template, redirect, url_for, flash, request, current_app, abort
from flask_login import login_required, current_user

from app import db
from app.media import save_image, delete_image, InvalidImage
from app.posts.models import Post
from app.users.models import User
from app.utils import redirect_back
from . import social_bp
from .forms import ProfileForm, EmptyForm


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
