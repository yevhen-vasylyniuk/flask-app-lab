import io
import shutil
import unittest
from datetime import datetime

from flask import g
from PIL import Image

from app import create_app, db
from app.posts.models import Post, Tag
from app.users.models import User, ROLE_ADMIN


class PostsTestCase(unittest.TestCase):
    def setUp(self):
        """Тестовий застосунок з in-memory SQLite і чистими таблицями."""
        self.app = create_app("testing")
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        self.client = self.app.test_client()
        self.author = self.make_user("author")
        self.other = self.make_user("petro")

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        shutil.rmtree(self.app.config["MEDIA_FOLDER"], ignore_errors=True)
        self.ctx.pop()

    # --- Допоміжні методи ---
    def make_user(self, username="user1", role="user"):
        user = User(username=username, email=f"{username}@example.com", password="hash", role=role)
        db.session.add(user)
        db.session.commit()
        return user

    def login(self, user):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user.id)  # так Flask-Login зберігає користувача
        # Контекст застосунку спільний для всього тесту, тож скидаємо закешованого в g користувача
        g.pop("_login_user", None)

    def make_post(self, **fields):
        data = {"title": "Test post", "content": "Test content", "category": "tech", "user": self.author}
        data.update(fields)
        post = Post(**data)
        db.session.add(post)
        db.session.commit()
        return post

    def make_tags(self, *names):
        tags = [Tag(name=name) for name in names]
        db.session.add_all(tags)
        db.session.commit()
        return tags

    def form_data(self, **overrides):
        data = {
            "title": "Новий пост",
            "content": "<p>Текст <strong>нового</strong> поста</p>",
            "enabled": "y",
            "publish_date": "2026-11-20T10:30",
            "category": "news",
        }
        data.update(overrides)
        return data

    @staticmethod
    def png_file(name="photo.png"):
        buffer = io.BytesIO()
        Image.new("RGB", (1600, 900), "teal").save(buffer, "PNG")
        buffer.seek(0)
        return buffer, name

    # --- Створення ---
    def test_create_requires_login(self):
        response = self.client.get("/post/create")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/users/login", response.location)

    def test_create_post_author_is_current_user(self):
        self.login(self.other)
        response = self.client.post("/post/create", data=self.form_data())
        post = db.session.scalar(db.select(Post))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, f"/post/{post.id}")
        self.assertEqual(post.title, "Новий пост")
        self.assertEqual(post.posted, datetime(2026, 11, 20, 10, 30))
        self.assertEqual(post.user, self.other)
        self.assertIn(post, self.other.posts)

        page = self.client.get(response.location).get_data(as_text=True)
        self.assertIn("Пост успішно додано", page)
        self.assertIn("<strong>нового</strong>", page)  # форматування збережено

    def test_create_post_invalid(self):
        self.login(self.author)
        response = self.client.post("/post/create", data=self.form_data(title="", content=""))
        self.assertEqual(response.status_code, 200)
        self.assertIn("Вкажіть заголовок", response.get_data(as_text=True))
        self.assertIsNone(db.session.scalar(db.select(Post)))

    def test_create_form_has_editor(self):
        self.login(self.author)
        page = self.client.get("/post/create").get_data(as_text=True)
        self.assertIn('name="publish_date"', page)
        self.assertIn("ckeditor", page.lower())
        self.assertNotIn('name="author_id"', page)  # автор — завжди поточний користувач

    def test_xss_is_removed_from_content(self):
        self.login(self.author)
        self.client.post("/post/create", data=self.form_data(
            content='<p onclick="steal()">Привіт</p><script>alert(1)</script><a href="javascript:alert(1)">x</a>'))
        post = db.session.scalar(db.select(Post))
        self.assertNotIn("<script", post.content)
        self.assertNotIn("onclick", post.content)
        self.assertNotIn("javascript:", post.content)
        self.assertIn("Привіт", post.content)

    def test_content_with_only_tags_is_rejected(self):
        self.login(self.author)
        response = self.client.post("/post/create", data=self.form_data(content="<script>alert(1)</script>"))
        self.assertIn("Напишіть текст поста", response.get_data(as_text=True))
        self.assertIsNone(db.session.scalar(db.select(Post)))

    def test_create_post_with_image(self):
        self.login(self.author)
        data = self.form_data(image=self.png_file())
        self.client.post("/post/create", data=data, content_type="multipart/form-data")
        post = db.session.scalar(db.select(Post))
        self.assertTrue(post.image.startswith("posts/") and post.image.endswith(".jpg"))
        response = self.client.get(f"/media/{post.image}")
        self.assertEqual(response.status_code, 200)
        with Image.open(io.BytesIO(response.data)) as saved:
            self.assertLessEqual(saved.width, 1200)  # Pillow зменшив зображення

    def test_fake_image_is_rejected(self):
        self.login(self.author)
        data = self.form_data(image=(io.BytesIO(b"<?php echo 1; ?>"), "shell.png"))
        response = self.client.post("/post/create", data=data, content_type="multipart/form-data")
        self.assertIn("не є коректним зображенням", response.get_data(as_text=True))
        self.assertIsNone(db.session.scalar(db.select(Post)))

    def test_create_post_with_tags(self):
        flask_tag, python_tag, _ = self.make_tags("Flask", "Python", "Study")
        self.login(self.author)
        self.client.post("/post/create", data=self.form_data(tags=[str(flask_tag.id), str(python_tag.id)]))
        post = db.session.scalar(db.select(Post))
        self.assertEqual({tag.name for tag in post.tags}, {"Flask", "Python"})
        self.assertIn(post, flask_tag.posts)

    # --- Список, фільтри, пагінація ---
    def test_list_posts(self):
        self.make_post(title="Old post", posted=datetime(2026, 1, 1))
        self.make_post(title="New post", posted=datetime(2026, 6, 1))
        self.make_post(title="Hidden post", is_active=False)

        response = self.client.get("/post")
        page = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertLess(page.index("New post"), page.index("Old post"))  # новіші вище
        self.assertNotIn("Hidden post", page)

    def test_pagination(self):
        for number in range(1, 9):
            self.make_post(title=f"Post #{number:02}", posted=datetime(2026, 1, number))
        first = self.client.get("/post").get_data(as_text=True)
        second = self.client.get("/post?page=2").get_data(as_text=True)
        self.assertIn("Post #08", first)
        self.assertNotIn("Post #02", first)  # 6 постів на сторінці
        self.assertIn("Post #02", second)
        self.assertIn("Сторінка 2 з 2", second)
        self.assertEqual(self.client.get("/post?page=5").status_code, 404)

    def test_filter_by_tag_and_category(self):
        (flask_tag,) = self.make_tags("Flask")
        self.make_post(title="Tagged", tags=[flask_tag], category="news")
        self.make_post(title="Untagged", category="tech")
        by_tag = self.client.get("/post?tag=Flask").get_data(as_text=True)
        self.assertIn("Tagged", by_tag)
        self.assertNotIn("Untagged", by_tag)
        by_category = self.client.get("/post?category=tech").get_data(as_text=True)
        self.assertIn("Untagged", by_category)
        self.assertNotIn(">Tagged<", by_category)

    # --- Перегляд ---
    def test_view_post_detail(self):
        post = self.make_post(title="Detail post", content="Full content", user=self.other)
        response = self.client.get(f"/post/{post.id}")
        page = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        for text in ("Detail post", "Full content", "petro"):
            self.assertIn(text, page)
        self.assertNotIn("Редагувати", page)  # гість не бачить кнопок керування

    def test_hidden_post_visible_only_to_author(self):
        post = self.make_post(is_active=False)
        self.assertEqual(self.client.get(f"/post/{post.id}").status_code, 404)
        self.login(self.author)
        self.assertEqual(self.client.get(f"/post/{post.id}").status_code, 200)

    def test_detail_shows_tags(self):
        tags = self.make_tags("Flask", "Python")
        post = self.make_post(tags=tags)
        page = self.client.get(f"/post/{post.id}").get_data(as_text=True)
        self.assertIn("#Flask", page)
        self.assertIn("#Python", page)

    # --- Редагування та права доступу ---
    def test_update_form_prefilled(self):
        post = self.make_post(title="Old title", posted=datetime(2026, 3, 5, 8, 15))
        self.login(self.author)
        response = self.client.get(f"/post/{post.id}/update")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'value="Old title"', response.data)
        self.assertIn(b'value="2026-03-05T08:15"', response.data)

    def test_update_post(self):
        flask_tag, python_tag = self.make_tags("Flask", "Python")
        post = self.make_post(title="Old title", tags=[flask_tag])
        self.login(self.author)
        response = self.client.post(f"/post/{post.id}/update", data=self.form_data(
            title="New title", category="other", enabled="", tags=[str(python_tag.id)]))
        self.assertEqual(response.status_code, 302)

        updated = db.session.get(Post, post.id)
        self.assertEqual(updated.title, "New title")
        self.assertEqual(updated.category, "other")
        self.assertFalse(updated.is_active)
        self.assertEqual([tag.name for tag in updated.tags], ["Python"])
        self.assertEqual(updated.user, self.author)

    def test_other_user_cannot_edit_or_delete(self):
        post = self.make_post(title="Not yours")
        self.login(self.other)
        self.assertEqual(self.client.get(f"/post/{post.id}/update").status_code, 403)
        self.assertEqual(self.client.post(f"/post/{post.id}/update", data=self.form_data()).status_code, 403)
        self.assertEqual(self.client.post(f"/post/{post.id}/delete").status_code, 403)
        self.assertEqual(db.session.get(Post, post.id).title, "Not yours")

    def test_admin_can_edit_any_post(self):
        post = self.make_post()
        self.login(self.make_user("boss", role=ROLE_ADMIN))
        self.assertEqual(self.client.get(f"/post/{post.id}/update").status_code, 200)

    # --- Видалення ---
    def test_delete_confirm_page(self):
        post = self.make_post(title="To delete")
        self.login(self.author)
        response = self.client.get(f"/post/{post.id}/delete")
        self.assertEqual(response.status_code, 200)
        self.assertIn("To delete", response.get_data(as_text=True))
        self.assertIsNotNone(db.session.get(Post, post.id))

    def test_delete_post(self):
        post = self.make_post()
        self.login(self.author)
        response = self.client.post(f"/post/{post.id}/delete", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Пост видалено", response.get_data(as_text=True))
        self.assertIsNone(db.session.get(Post, post.id))

    # --- Зв'язки ---
    def test_tag_shared_by_many_posts(self):
        (tag,) = self.make_tags("Flask")
        first = self.make_post(title="First", tags=[tag])
        second = self.make_post(title="Second", tags=[tag])
        self.assertEqual(set(tag.posts), {first, second})

    def test_user_posts_relation(self):
        post = self.make_post(user=self.other)
        self.assertEqual(self.other.posts, [post])
        self.assertEqual(self.author.posts, [])

    # --- 404 ---
    def test_404_not_found(self):
        self.login(self.author)
        self.assertEqual(self.client.get("/post/999").status_code, 404)
        self.assertEqual(self.client.get("/post/999/update").status_code, 404)
        response = self.client.get("/nonexistent-page")
        self.assertEqual(response.status_code, 404)
        self.assertIn("Сторінку не знайдено", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
