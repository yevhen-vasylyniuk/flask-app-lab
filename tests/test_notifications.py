import unittest

from flask import g

from app import create_app, db, mail
from app.notifications.models import Notification
from app.posts.models import Post, Comment
from app.users.models import User


class NotificationsTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        self.client = self.app.test_client()
        self.author = self.make_user("author")
        self.reader = self.make_user("reader")
        self.post = Post(title="Пост автора", content="Текст", category="tech", user=self.author)
        db.session.add(self.post)
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.ctx.pop()

    def make_user(self, username):
        user = User(username=username, email=f"{username}@example.com", password="hash")
        user.get_profile()
        db.session.add(user)
        db.session.commit()
        return user

    def login(self, user):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user.id)
        g.pop("_login_user", None)

    def notifications_of(self, user):
        return db.session.scalars(db.select(Notification).where(Notification.user_id == user.id)).all()

    def test_follow_creates_notification_and_email(self):
        self.login(self.reader)
        with mail.record_messages() as outbox:
            self.client.post("/api/v1/users/author/follow")
        (notification,) = self.notifications_of(self.author)
        self.assertEqual((notification.kind, notification.actor), ("follow", self.reader))
        self.assertEqual(len(outbox), 1)
        self.assertEqual(outbox[0].recipients, ["author@example.com"])
        self.assertIn("reader підписався", outbox[0].subject)
        self.assertIn("/u/reader", outbox[0].body)

    def test_comment_notifies_post_author(self):
        self.login(self.reader)
        with mail.record_messages() as outbox:
            self.client.post(f"/post/{self.post.id}/comments", data={"body": "Цікаво!"})
        (notification,) = self.notifications_of(self.author)
        self.assertEqual(notification.kind, "comment")
        self.assertEqual(notification.comment.body, "Цікаво!")
        self.assertEqual(len(outbox), 1)
        self.assertIn("Пост автора", outbox[0].subject)
        self.assertIn("Цікаво!", outbox[0].html)

    def test_reply_notifies_comment_author(self):
        third = self.make_user("third")
        parent = Comment(body="Питання", post=self.post, user=third)
        db.session.add(parent)
        db.session.commit()
        self.login(self.reader)
        self.client.post(f"/post/{self.post.id}/comments", data={"body": "Відповідь", "parent_id": str(parent.id)})
        self.assertEqual([n.kind for n in self.notifications_of(third)], ["reply"])
        self.assertEqual([n.kind for n in self.notifications_of(self.author)], ["comment"])

    def test_no_notification_for_own_actions(self):
        self.login(self.author)
        with mail.record_messages() as outbox:
            self.client.post(f"/post/{self.post.id}/comments", data={"body": "Сам собі"})
            self.client.post(f"/api/v1/posts/{self.post.id}/like")
        self.assertEqual(self.notifications_of(self.author), [])
        self.assertEqual(outbox, [])

    def test_like_notification_without_email_and_not_duplicated(self):
        self.login(self.reader)
        with mail.record_messages() as outbox:
            self.client.post(f"/api/v1/posts/{self.post.id}/like")
            self.client.delete(f"/api/v1/posts/{self.post.id}/like")
            self.client.post(f"/api/v1/posts/{self.post.id}/like")
        self.assertEqual([n.kind for n in self.notifications_of(self.author)], ["like"])
        self.assertEqual(outbox, [])  # про лайки листи не надсилаються

    def test_email_can_be_disabled_in_profile(self):
        self.author.profile.email_notifications = False
        db.session.commit()
        self.login(self.reader)
        with mail.record_messages() as outbox:
            self.client.post("/api/v1/users/author/follow")
        self.assertEqual(len(self.notifications_of(self.author)), 1)  # внутрішнє сповіщення є
        self.assertEqual(outbox, [])

    def test_bell_counter_and_page_marks_read(self):
        self.login(self.reader)
        self.client.post("/api/v1/users/author/follow")
        self.login(self.author)
        self.assertEqual(self.client.get("/api/v1/notifications/unread").get_json(), {"unread": 1})
        page = self.client.get("/feed").get_data(as_text=True)
        self.assertIn("notification-badge", page)

        page = self.client.get("/notifications").get_data(as_text=True)
        self.assertIn("підписався(-лась) на вас", page)
        self.assertIn("нове", page)
        self.assertEqual(self.client.get("/api/v1/notifications/unread").get_json(), {"unread": 0})

    def test_notifications_require_login(self):
        self.assertEqual(self.client.get("/notifications").status_code, 302)
        self.assertEqual(self.client.get("/api/v1/notifications/unread").status_code, 401)


if __name__ == "__main__":
    unittest.main()
