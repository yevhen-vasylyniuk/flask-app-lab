from datetime import datetime
from typing import TYPE_CHECKING

from flask import url_for
from flask_login import UserMixin
from sqlalchemy import String, Text, Boolean, DateTime, ForeignKey, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import db, bcrypt, login_manager

if TYPE_CHECKING:
    from app.posts.models import Post, Comment
    from app.notifications.models import Notification

ROLE_USER = "user"
ROLE_ADMIN = "admin"

# Самопосилальний зв'язок «багато до багатьох»: хто на кого підписаний
follows = db.Table(
    "follows",
    db.Column("follower_id", db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    db.Column("followed_id", db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    db.Column("created_at", db.DateTime, server_default=func.now()),
)


class User(db.Model, UserMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default=ROLE_USER, server_default=ROLE_USER)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    posts: Mapped[list["Post"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    comments: Mapped[list["Comment"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    liked_posts: Mapped[list["Post"]] = relationship(secondary="post_likes", back_populates="liked_by")
    bookmarked_posts: Mapped[list["Post"]] = relationship(secondary="bookmarks", back_populates="bookmarked_by")
    notifications: Mapped[list["Notification"]] = relationship(
        foreign_keys="Notification.user_id", back_populates="user", cascade="all, delete-orphan")
    # Один до одного: розширений профіль користувача
    profile: Mapped["Profile"] = relationship(back_populates="user", uselist=False,
                                              cascade="all, delete-orphan")
    # На кого підписаний цей користувач
    following: Mapped[list["User"]] = relationship(
        secondary=follows,
        primaryjoin=lambda: follows.c.follower_id == User.id,
        secondaryjoin=lambda: follows.c.followed_id == User.id,
        back_populates="followers",
    )
    # Хто підписаний на цього користувача
    followers: Mapped[list["User"]] = relationship(
        secondary=follows,
        primaryjoin=lambda: follows.c.followed_id == User.id,
        secondaryjoin=lambda: follows.c.follower_id == User.id,
        back_populates="following",
    )

    @staticmethod
    def hash_password(password: str) -> str:
        return bcrypt.generate_password_hash(password).decode("utf-8")

    def check_password(self, password: str) -> bool:
        return bcrypt.check_password_hash(self.password, password)

    # --- Ролі ---
    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN

    # --- Профіль ---
    def get_profile(self) -> "Profile":
        """Профіль створюється автоматично, якщо його ще немає."""
        if self.profile is None:
            self.profile = Profile()
        return self.profile

    @property
    def display_name(self) -> str:
        return (self.profile and self.profile.full_name) or self.username

    @property
    def avatar_url(self) -> str | None:
        if self.profile and self.profile.avatar:
            return url_for("media", filename=self.profile.avatar)
        return None

    # --- Підписки ---
    def is_following(self, user: "User") -> bool:
        return user in self.following

    def follow(self, user: "User") -> bool:
        if user is self or self.is_following(user):
            return False
        self.following.append(user)
        return True

    def unfollow(self, user: "User") -> bool:
        if not self.is_following(user):
            return False
        self.following.remove(user)
        return True

    def to_dict(self) -> dict:
        """Публічні дані користувача для REST API (без email і пароля)."""
        return {
            "username": self.username,
            "name": self.display_name,
            "bio": self.profile.bio if self.profile else None,
            "avatar": self.avatar_url,
            "posts": len(self.posts),
            "followers": len(self.followers),
            "following": len(self.following),
            "url": url_for("social.profile", username=self.username),
        }

    def __str__(self) -> str:
        return self.username  # так користувач показується у списках адмінки

    def __repr__(self) -> str:
        return f"User({self.username!r})"


class Profile(db.Model):
    __tablename__ = "profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    full_name: Mapped[str | None] = mapped_column(String(80))
    bio: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(80))
    website: Mapped[str | None] = mapped_column(String(200))
    avatar: Mapped[str | None] = mapped_column(String(200))
    email_notifications: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())

    user: Mapped["User"] = relationship(back_populates="profile")

    def __repr__(self) -> str:
        return f"Profile(user_id={self.user_id})"


@login_manager.user_loader
def load_user(user_id):
    # Flask-Login зберігає id у сесії як рядок
    return db.session.get(User, int(user_id))
