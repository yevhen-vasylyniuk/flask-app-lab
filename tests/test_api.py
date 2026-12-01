import unittest

from flask import g

from app import create_app, db
from app.posts.models import Post
from app.users.models import User


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        self.client = self.app.test_client()
        self.author = self.make_user("author")
        self.reader = self.make_user("reader")
        self.post = self.make_post("Перший пост")

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.ctx.pop()

    def make_user(self, username):
        user = User(username=username, email=f"{username}@example.com", password="hash")
        db.session.add(user)
        db.session.commit()
        return user

    def make_post(self, title, **fields):
        post = Post(title=title, content="<p>Текст</p>", category="tech", user=self.author, **fields)
        db.session.add(post)
        db.session.commit()
        return post

    def login(self, user):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user.id)
        g.pop("_login_user", None)

    # --- Читання ---
    def test_list_posts_json(self):
        self.make_post("Прихований", is_active=False)
        response = self.client.get("/api/v1/posts")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, "application/json")
        data = response.get_json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["items"][0]["title"], "Перший пост")
        self.assertEqual(data["items"][0]["author"], "author")

    def test_list_posts_pagination(self):
        for number in range(5):
            self.make_post(f"Пост {number}")
        data = self.client.get("/api/v1/posts?per_page=2&page=2").get_json()
        self.assertEqual((data["page"], data["pages"], data["total"], len(data["items"])), (2, 3, 6, 2))

    def test_get_post_and_404(self):
        self.assertEqual(self.client.get(f"/api/v1/posts/{self.post.id}").get_json()["id"], self.post.id)
        response = self.client.get("/api/v1/posts/999")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"]["status"], 404)

    def test_user_info_has_no_private_data(self):
        data = self.client.get("/api/v1/users/author").get_json()
        self.assertEqual(data["username"], "author")
        self.assertNotIn("email", data)
        self.assertNotIn("password", data)

    # --- Лайки ---
    def test_like_requires_auth(self):
        response = self.client.post(f"/api/v1/posts/{self.post.id}/like")
        self.assertEqual(response.status_code, 401)
        self.assertIn("автентифікація", response.get_json()["error"]["message"])

    def test_like_and_unlike(self):
        self.login(self.reader)
        response = self.client.post(f"/api/v1/posts/{self.post.id}/like")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json(), {"liked": True, "likes": 1})
        # Повторний лайк не дублюється
        self.assertEqual(self.client.post(f"/api/v1/posts/{self.post.id}/like").get_json()["likes"], 1)
        self.assertIn(self.reader, self.post.liked_by)

        response = self.client.delete(f"/api/v1/posts/{self.post.id}/like")
        self.assertEqual(response.get_json(), {"liked": False, "likes": 0})

    def test_like_requires_csrf_when_enabled(self):
        self.app.config["WTF_CSRF_ENABLED"] = True
        self.login(self.reader)
        response = self.client.post(f"/api/v1/posts/{self.post.id}/like")
        self.assertEqual(response.status_code, 400)
        self.assertIn("CSRF", response.get_json()["error"]["message"])

    # --- Обране ---
    def test_bookmark_and_favorites_page(self):
        self.login(self.reader)
        self.assertEqual(self.client.post(f"/api/v1/posts/{self.post.id}/bookmark").status_code, 201)
        self.assertIn(self.post, self.reader.bookmarked_posts)
        page = self.client.get("/favorites").get_data(as_text=True)
        self.assertIn("Перший пост", page)
        self.client.delete(f"/api/v1/posts/{self.post.id}/bookmark")
        self.assertNotIn("Перший пост", self.client.get("/favorites").get_data(as_text=True))

    # --- Підписки ---
    def test_follow_and_unfollow(self):
        self.login(self.reader)
        response = self.client.post("/api/v1/users/author/follow")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json(), {"following": True, "followers": 1})
        self.assertTrue(self.reader.is_following(self.author))
        self.assertTrue(self.client.get("/api/v1/users/author").get_json()["is_following"])

        response = self.client.delete("/api/v1/users/author/follow")
        self.assertEqual(response.get_json(), {"following": False, "followers": 0})

    def test_cannot_follow_self(self):
        self.login(self.reader)
        response = self.client.post("/api/v1/users/reader/follow")
        self.assertEqual(response.status_code, 400)

    def test_openapi_spec(self):
        spec = self.client.get("/api/v1/openapi.json").get_json()
        self.assertEqual(spec["openapi"], "3.0.3")
        self.assertIn("/posts/{post_id}/like", spec["paths"])
        self.assertEqual(self.client.get("/api/v1/docs").status_code, 200)


if __name__ == "__main__":
    unittest.main()
