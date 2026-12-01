import unittest

from flask import g

from app import create_app, db
from app.posts.models import Post, Comment, post_likes
from app.users.models import User, ROLE_ADMIN


class AdminTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        self.client = self.app.test_client()
        self.admin = self.make_user("boss", role=ROLE_ADMIN)
        self.user = self.make_user("user")
        self.post = Post(title="Пост", content="Текст", category="tech", user=self.user)
        db.session.add_all([self.post, Comment(body="Коментар", post=self.post, user=self.admin)])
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

    def test_guest_redirected_to_login(self):
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/users/login?next=/admin/")

    def test_regular_user_forbidden(self):
        self.login(self.user)
        for url in ("/admin/", "/admin/user/", "/admin/post/", "/admin/comment/"):
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_admin_sees_all_sections(self):
        self.login(self.admin)
        for url in ("/admin/", "/admin/user/", "/admin/post/", "/admin/comment/", "/admin/tag/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        dashboard = self.client.get("/admin/").get_data(as_text=True)
        self.assertIn("Статистика активності", dashboard)
        self.assertIn("activityChart", dashboard)

    def test_admin_menu_link_only_for_admin(self):
        self.login(self.user)
        self.assertNotIn("Адмін-панель", self.client.get("/post").get_data(as_text=True))
        self.login(self.admin)
        self.assertIn("Адмін-панель", self.client.get("/post").get_data(as_text=True))

    def test_password_hidden_in_user_details(self):
        self.login(self.admin)
        page = self.client.get(f"/admin/user/details/?id={self.user.id}").get_data(as_text=True)
        self.assertIn("user@example.com", page)
        self.assertNotIn("Password", page)

    def test_admin_changes_role(self):
        self.login(self.admin)
        self.client.post(f"/admin/user/edit/?id={self.user.id}",
                         data={"username": "user", "email": "user@example.com", "role": ROLE_ADMIN})
        self.assertTrue(db.session.get(User, self.user.id).is_admin)

    def test_admin_edits_post_with_sanitizing(self):
        self.login(self.admin)
        self.client.post(f"/admin/post/edit/?id={self.post.id}", data={
            "title": "Змінено адміном", "content": "<p>ok</p><script>alert(1)</script>",
            "category": "news", "posted": "2026-11-30 10:00:00", "user": str(self.user.id)})
        post = db.session.get(Post, self.post.id)
        self.assertEqual(post.title, "Змінено адміном")
        self.assertEqual(post.content, "<p>ok</p>")

    def test_admin_deletes_comment(self):
        comment = db.session.scalar(db.select(Comment))
        self.login(self.admin)
        self.client.post("/admin/comment/delete/", data={"id": str(comment.id)})
        self.assertIsNone(db.session.get(Comment, comment.id))

    def test_dashboard_counts(self):
        db.session.execute(post_likes.insert().values(user_id=self.admin.id, post_id=self.post.id))
        db.session.commit()
        self.login(self.admin)
        page = self.client.get("/admin/").get_data(as_text=True)
        self.assertIn("Лайків", page)
        self.assertIn("@user", page)  # у таблиці найактивніших

    def test_make_admin_command(self):
        runner = self.app.test_cli_runner()
        result = runner.invoke(args=["make-admin", "user"])
        self.assertIn("user: роль admin", result.output)
        self.assertTrue(db.session.get(User, self.user.id).is_admin)
        result = runner.invoke(args=["make-admin", "nobody"])
        self.assertNotEqual(result.exit_code, 0)


if __name__ == "__main__":
    unittest.main()
