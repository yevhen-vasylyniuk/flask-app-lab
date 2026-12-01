from datetime import datetime, timezone
from typing import TYPE_CHECKING

from flask import url_for
from sqlalchemy import String, Text, DateTime, Enum, Boolean, ForeignKey, true, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import db
from app.sanitize import render_content

if TYPE_CHECKING:
    from app.users.models import User

CATEGORIES = ("news", "publication", "tech", "other")


def utcnow():
    # datetime.utcnow() застарів у Python 3.12+, тому беремо UTC-час без tzinfo
    return datetime.now(timezone.utc).replace(tzinfo=None)


# Асоціативна таблиця для зв'язку "багато до багатьох" між постами і тегами
post_tags = db.Table(
    "post_tags",
    db.Column("post_id", db.Integer, db.ForeignKey("posts.id"), primary_key=True),
    db.Column("tag_id", db.Integer, db.ForeignKey("tags.id"), primary_key=True),
)


# Лайки: користувач ↔ пост («багато до багатьох»), час потрібен для статистики
post_likes = db.Table(
    "post_likes",
    db.Column("user_id", db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    db.Column("post_id", db.Integer, db.ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True),
    db.Column("created_at", db.DateTime, default=datetime.now, server_default=func.now()),
)

# Обране (закладки): користувач ↔ пост
bookmarks = db.Table(
    "bookmarks",
    db.Column("user_id", db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    db.Column("post_id", db.Integer, db.ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True),
    db.Column("created_at", db.DateTime, default=datetime.now, server_default=func.now()),
)


class Post(db.Model):
    __tablename__ = "posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    posted: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    category: Mapped[str] = mapped_column(
        Enum(*CATEGORIES, name="post_category"), default="other"
    )
    # server_default потрібен, щоб міграція заповнила значення для вже існуючих рядків
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Автор поста — користувач (nullable, бо в БД вже є пости без автора)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    user: Mapped["User"] = relationship(back_populates="posts")
    # Зв'язок "багато до багатьох" з тегами
    tags: Mapped[list["Tag"]] = relationship(secondary=post_tags, back_populates="posts")
    # Зображення поста (шлях відносно MEDIA_FOLDER)
    image: Mapped[str | None] = mapped_column(String(200))
    # Один до багатьох: коментарі видаляються разом з постом
    comments: Mapped[list["Comment"]] = relationship(
        back_populates="post", cascade="all, delete-orphan", order_by="Comment.created_at")

    # Хто вподобав пост і хто додав його в обране
    liked_by: Mapped[list["User"]] = relationship(secondary=post_likes, back_populates="liked_posts")
    bookmarked_by: Mapped[list["User"]] = relationship(secondary=bookmarks, back_populates="bookmarked_posts")

    @property
    def likes_count(self) -> int:
        return len(self.liked_by)

    def is_liked_by(self, user) -> bool:
        return getattr(user, "is_authenticated", False) and user in self.liked_by

    def is_bookmarked_by(self, user) -> bool:
        return getattr(user, "is_authenticated", False) and user in self.bookmarked_by

    def to_dict(self, viewer=None) -> dict:
        """Представлення поста для REST API (JSON)."""
        return {
            "id": self.id,
            "title": self.title,
            "content": str(self.content_html),
            "category": self.category,
            "posted": self.posted.isoformat(timespec="minutes"),
            "image": self.image_url,
            "author": self.user.username if self.user else None,
            "tags": [tag.name for tag in self.tags],
            "likes": self.likes_count,
            "comments": len(self.comments),
            "liked": self.is_liked_by(viewer) if viewer else False,
            "bookmarked": self.is_bookmarked_by(viewer) if viewer else False,
            "url": url_for("posts.detail_post", id=self.id),
        }

    @property
    def top_comments(self) -> list["Comment"]:
        """Коментарі першого рівня (відповіді показуються під ними)."""
        return [comment for comment in self.comments if comment.parent_id is None]

    @property
    def content_html(self):
        """Безпечний HTML вмісту поста (очищений від XSS)."""
        return render_content(self.content)

    @property
    def image_url(self) -> str | None:
        return url_for("media", filename=self.image) if self.image else None

    def __str__(self):
        return self.title

    def __repr__(self):
        return f"<Post(title={self.title})>"


class Tag(db.Model):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    # Зв'язок "багато до багатьох" з постами
    posts: Mapped[list["Post"]] = relationship(secondary=post_tags, back_populates="tags")

    def __str__(self):
        return self.name

    def __repr__(self):
        return f"<Tag({self.name})>"


class Comment(db.Model):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Вкладені коментарі: відповідь посилається на батьківський коментар
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("comments.id", ondelete="CASCADE"))

    post: Mapped["Post"] = relationship(back_populates="comments")
    user: Mapped["User"] = relationship(back_populates="comments")
    parent: Mapped["Comment | None"] = relationship(back_populates="replies", remote_side=[id])
    replies: Mapped[list["Comment"]] = relationship(
        back_populates="parent", cascade="all, delete-orphan", order_by="Comment.created_at")

    def __repr__(self):
        return f"<Comment(id={self.id}, post_id={self.post_id})>"
