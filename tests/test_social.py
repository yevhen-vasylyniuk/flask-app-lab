import io
import shutil
import unittest
from datetime import datetime

from flask import g
from PIL import Image

from app import create_app, db
from app.posts.models import Post, Tag
from app.users.models import User, Profile


class SocialTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        self.client = self.app.test_client()
        self.anna = self.make_user("anna", full_name="Анна Коваль", bio="Пишу про Flask")
        self.bohdan = self.make_user("bohdan")
        self.carl = self.make_user("carl")

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        shutil.rmtree(self.app.config["MEDIA_FOLDER"], ignore_errors=True)
        self.ctx.pop()

    def make_user(self, username, **profile):
        user = User(username=username, email=f"{username}@example.com", password="hash")
        user.profile = Profile(**profile)
        db.session.add(user)
        db.session.commit()
        return user

    def make_post(self, user, title, **fields):
        fields.setdefault("posted", datetime(2026, 11, 1))
        post = Post(title=title, content="Текст", category="tech", user=user, **fields)
        db.session.add(post)
        db.session.commit()
        return post

    def login(self, user):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user.id)
        g.pop("_login_user", None)

    # --- Модель підписок (самопосилальний «багато до багатьох») ---
    def test_follow_model(self):
        self.assertTrue(self.anna.follow(self.bohdan))
        self.assertFalse(self.anna.follow(self.bohdan))  # повторно — без дубліката
        self.assertFalse(self.anna.follow(self.anna))  # на себе не можна
        db.session.commit()
        self.assertTrue(self.anna.is_following(self.bohdan))
        self.assertFalse(self.bohdan.is_following(self.anna))
        self.assertEqual(self.bohdan.followers, [self.anna])
        self.assertTrue(self.anna.unfollow(self.bohdan))
        self.assertEqual(self.anna.following, [])

    def test_profile_is_one_to_one(self):
        self.assertEqual(self.anna.profile.user, self.anna)
        self.assertEqual(self.anna.display_name, "Анна Коваль")
        self.assertEqual(self.carl.display_name, "carl")  # без повного імені — логін

    def test_registration_creates_profile(self):
        self.client.post("/users/register", data={"username": "newbie", "email": "newbie@example.com",
                                                  "password": "secret1", "confirm_password": "secret1"})
        user = db.session.scalar(db.select(User).where(User.username == "newbie"))
        self.assertIsNotNone(user.profile)
        self.assertEqual(user.role, "user")

    # --- Профіль ---
    def test_profile_page(self):
        self.make_post(self.anna, "Пост Анни")
        self.make_post(self.anna, "Прихований пост", is_active=False)
        page = self.client.get("/u/anna").get_data(as_text=True)
        for text in ("Анна Коваль", "@anna", "Пишу про Flask", "Пост Анни"):
            self.assertIn(text, page)
        self.assertNotIn("Прихований пост", page)
        self.login(self.anna)
        self.assertIn("Прихований пост", self.client.get("/u/anna").get_data(as_text=True))
        self.assertEqual(self.client.get("/u/nobody").status_code, 404)

    def test_follow_via_form(self):
        self.login(self.anna)
        page = self.client.get("/u/bohdan").get_data(as_text=True)
        self.assertIn("Підписатися", page)
        response = self.client.post("/u/bohdan/follow", follow_redirects=True)
        self.assertIn("Ви підписалися на bohdan", response.get_data(as_text=True))
        self.assertTrue(self.anna.is_following(self.bohdan))
        self.client.post("/u/bohdan/unfollow")
        self.assertFalse(self.anna.is_following(self.bohdan))

    def test_followers_and_following_pages(self):
        self.anna.follow(self.bohdan)
        self.carl.follow(self.bohdan)
        db.session.commit()
        followers = self.client.get("/u/bohdan/followers").get_data(as_text=True)
        self.assertIn("@anna", followers)
        self.assertIn("@carl", followers)
        self.assertIn("@bohdan", self.client.get("/u/anna/following").get_data(as_text=True))

    def test_edit_profile_with_avatar(self):
        self.login(self.carl)
        buffer = io.BytesIO()
        Image.new("RGBA", (800, 500), (255, 0, 0, 128)).save(buffer, "PNG")
        buffer.seek(0)
        response = self.client.post("/settings/profile", content_type="multipart/form-data", data={
            "full_name": "Карл", "bio": "Новий опис", "location": "Київ", "website": "https://example.com",
            "email_notifications": "", "avatar": (buffer, "me.png")})
        self.assertEqual(response.status_code, 302)
        profile = self.carl.profile
        self.assertEqual((profile.full_name, profile.location), ("Карл", "Київ"))
        self.assertFalse(profile.email_notifications)
        with self.client.get(f"/media/{profile.avatar}") as response, Image.open(io.BytesIO(response.data)) as avatar:
            self.assertEqual(avatar.size, (256, 256))  # обрізано до квадрата

    def test_edit_profile_validation(self):
        self.login(self.carl)
        page = self.client.post("/settings/profile", data={"website": "not-a-url", "bio": "x" * 501}).get_data(as_text=True)
        self.assertIn("https://", page)
        self.assertIn("500 символів", page)

    # --- Стрічка ---
    def test_feed_shows_followed_and_own_posts(self):
        self.make_post(self.bohdan, "Від Богдана")
        self.make_post(self.carl, "Від Карла")
        self.make_post(self.anna, "Мій пост")
        self.anna.follow(self.bohdan)
        db.session.commit()
        self.login(self.anna)
        page = self.client.get("/feed").get_data(as_text=True)
        self.assertIn("Від Богдана", page)
        self.assertIn("Мій пост", page)
        self.assertNotIn("Від Карла", page)
        self.assertIn("Кого почитати", page)  # рекомендації: carl

    def test_feed_requires_login(self):
        self.assertIn("/users/login", self.client.get("/feed").location)

    def test_feed_pagination(self):
        for number in range(8):
            self.make_post(self.anna, f"Пост {number}", posted=datetime(2026, 11, number + 1))
        self.login(self.anna)
        self.assertIn("Сторінка 1 з 2", self.client.get("/feed").get_data(as_text=True))
        self.assertIn("Пост 0", self.client.get("/feed?page=2").get_data(as_text=True))

    # --- Пошук ---
    def test_search_posts_by_title_content_and_tag(self):
        tag = Tag(name="SQLAlchemy")
        self.make_post(self.anna, "Міграції в Alembic", tags=[tag])
        self.make_post(self.bohdan, "Інша тема")
        for query in ("alembic", "sqlalchemy"):
            page = self.client.get(f"/search?q={query}").get_data(as_text=True)
            self.assertIn("Міграції в Alembic", page)
            self.assertNotIn("Інша тема", page)

    def test_search_users(self):
        page = self.client.get("/search?q=коваль&type=users").get_data(as_text=True)
        self.assertIn("@anna", page)
        self.assertNotIn("@bohdan", page)

    def test_search_pagination_and_empty(self):
        for number in range(7):
            self.make_post(self.anna, f"Flask урок {number}")
        page = self.client.get("/search?q=flask").get_data(as_text=True)
        self.assertIn("Знайдено: 7", page)
        self.assertIn("Сторінка 1 з 2", page)
        self.assertIn("нічого не знайдено", self.client.get("/search?q=xyz").get_data(as_text=True))

    def test_search_is_safe_from_sql_injection(self):
        self.make_post(self.anna, "Звичайний пост")
        response = self.client.get("/search?q=' OR 1=1 --")
        self.assertEqual(response.status_code, 200)
        self.assertIn("нічого не знайдено", response.get_data(as_text=True))

    def test_people_page(self):
        page = self.client.get("/people").get_data(as_text=True)
        self.assertIn("Усього: 3", page)
        self.assertIn("@carl", page)


if __name__ == "__main__":
    unittest.main()
