from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import String, Boolean, DateTime, ForeignKey, false, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import db

if TYPE_CHECKING:
    from app.posts.models import Post, Comment
    from app.users.models import User

KIND_FOLLOW = "follow"
KIND_LIKE = "like"
KIND_COMMENT = "comment"
KIND_REPLY = "reply"


class Notification(db.Model):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, server_default=func.now())
    # Кому адресоване сповіщення і хто виконав дію
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    post_id: Mapped[int | None] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    comment_id: Mapped[int | None] = mapped_column(ForeignKey("comments.id", ondelete="CASCADE"))

    user: Mapped["User"] = relationship(foreign_keys=[user_id], back_populates="notifications")
    actor: Mapped["User"] = relationship(foreign_keys=[actor_id])
    post: Mapped["Post | None"] = relationship()
    comment: Mapped["Comment | None"] = relationship()

    @property
    def text(self) -> str:
        return {
            KIND_FOLLOW: "підписався(-лась) на вас",
            KIND_LIKE: "вподобав(-ла) ваш пост",
            KIND_COMMENT: "прокоментував(-ла) ваш пост",
            KIND_REPLY: "відповів(-ла) на ваш коментар",
        }.get(self.kind, self.kind)

    @property
    def icon(self) -> str:
        return {KIND_FOLLOW: "bi-person-plus", KIND_LIKE: "bi-heart-fill",
                KIND_COMMENT: "bi-chat-fill", KIND_REPLY: "bi-reply-fill"}.get(self.kind, "bi-bell")

    def __repr__(self):
        return f"<Notification({self.kind} → user {self.user_id})>"
