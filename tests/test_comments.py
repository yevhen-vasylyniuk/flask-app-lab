import unittest

from flask import g

from app import create_app, db
from app.posts.models import Post, Comment
from app.users.models import User, ROLE_ADMIN


class CommentsTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        self.client = self.app.test_client()
        self.author = self.make_user("author")
        self.reader = self.make_user("reader")
        self.post = Post(title="Пост", content="Текст", category="tech", user=self.author)
        db.session.add(self.post)
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.ctx.pop()

    def make_user(self, username, role="user"):
        user = User(username=username, email=f"{username}@example.com", password="hash", role=role)
        db.session.add(user)
        db.session.commit()
        return user

    def login(self, user):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user.id)
        g.pop("_login_user", None)

    def make_comment(self, user, body="Коментар", parent=None):
        comment = Comment(body=body, post=self.post, user=user, parent=parent)
        db.session.add(comment)
        db.session.commit()
        return comment

    def test_guest_cannot_comment(self):
        response = self.client.post(f"/post/{self.post.id}/comments", data={"body": "Привіт"})
        self.assertEqual(response.status_code, 302)
        self.assertIn("/users/login", response.location)
        self.assertEqual(self.post.comments, [])

    def test_add_comment(self):
        self.login(self.reader)
        response = self.client.post(f"/post/{self.post.id}/comments", data={"body": "  Класний пост!  "})
        comment = db.session.scalar(db.select(Comment))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith(f"/post/{self.post.id}#comment-{comment.id}"))
        self.assertEqual(comment.body, "Класний пост!")
        self.assertEqual(comment.user, self.reader)
        page = self.client.get(f"/post/{self.post.id}").get_data(as_text=True)
        self.assertIn("Класний пост!", page)
        self.assertIn("Коментарі <span class=\"text-muted fs-6\">(1)</span>", page)

    def test_empty_comment_rejected(self):
        self.login(self.reader)
        response = self.client.post(f"/post/{self.post.id}/comments", data={"body": ""}, follow_redirects=True)
        self.assertIn("Коментар не може бути порожнім", response.get_data(as_text=True))
        self.assertEqual(self.post.comments, [])

    def test_comment_html_is_escaped(self):
        self.login(self.reader)
        self.client.post(f"/post/{self.post.id}/comments", data={"body": "<script>alert(1)</script>"})
        page = self.client.get(f"/post/{self.post.id}").get_data(as_text=True)
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)

    def test_reply_to_comment(self):
        parent = self.make_comment(self.author, "Питання")
        self.login(self.reader)
        self.client.post(f"/post/{self.post.id}/comments", data={"body": "Відповідь", "parent_id": str(parent.id)})
        reply = db.session.scalar(db.select(Comment).where(Comment.body == "Відповідь"))
        self.assertEqual(reply.parent, parent)
        self.assertEqual(parent.replies, [reply])
        self.assertEqual(self.post.top_comments, [parent])

    def test_edit_own_comment(self):
        comment = self.make_comment(self.reader, "Стара версія")
        self.login(self.reader)
        self.assertEqual(self.client.get(f"/post/comments/{comment.id}/edit").status_code, 200)
        self.client.post(f"/post/comments/{comment.id}/edit", data={"body": "Нова версія"})
        self.assertEqual(db.session.get(Comment, comment.id).body, "Нова версія")
        self.assertIsNotNone(comment.updated_at)

    def test_cannot_edit_foreign_comment(self):
        comment = self.make_comment(self.reader)
        self.login(self.author)  # навіть автор поста не редагує чужий коментар
        self.assertEqual(self.client.post(f"/post/comments/{comment.id}/edit", data={"body": "x"}).status_code, 403)

    def test_post_author_can_delete_comment(self):
        comment = self.make_comment(self.reader)
        self.login(self.author)
        response = self.client.post(f"/post/comments/{comment.id}/delete")
        self.assertEqual(response.status_code, 302)
        self.assertIsNone(db.session.get(Comment, comment.id))

    def test_stranger_cannot_delete_comment(self):
        comment = self.make_comment(self.author)
        self.login(self.make_user("stranger"))
        self.assertEqual(self.client.post(f"/post/comments/{comment.id}/delete").status_code, 403)
        self.assertIsNotNone(db.session.get(Comment, comment.id))

    def test_admin_can_delete_any_comment(self):
        comment = self.make_comment(self.reader)
        self.login(self.make_user("boss", role=ROLE_ADMIN))
        self.client.post(f"/post/comments/{comment.id}/delete")
        self.assertIsNone(db.session.get(Comment, comment.id))

    def test_deleting_post_deletes_comments(self):
        parent = self.make_comment(self.reader)
        self.make_comment(self.author, parent=parent)
        db.session.delete(self.post)
        db.session.commit()
        self.assertEqual(db.session.scalar(db.select(db.func.count(Comment.id))), 0)


if __name__ == "__main__":
    unittest.main()
