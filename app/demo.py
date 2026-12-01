"""Демонстраційні дані соцмережі: flask seed-demo.

Пароль усіх нових демо-користувачів — demo123 (лише для локальної розробки).
"""
import io
import random
from datetime import datetime, timedelta

from PIL import Image, ImageDraw
from werkzeug.datastructures import FileStorage

from app import db
from app.media import save_image
from app.notifications.models import Notification, KIND_FOLLOW, KIND_LIKE, KIND_COMMENT
from app.posts.models import Post, Tag, Comment, post_likes, bookmarks
from app.users.models import User, Profile, follows

DEMO_PASSWORD = "demo123"

USERS = [
    ("maria_s", "maria.s@example.com", "Марія Савчук", "Frontend-розробниця. Люблю React і чистий CSS.", "Львів", (236, 72, 153)),
    ("andrii.k", "andrii.k@example.com", "Андрій Кравець", "Backend на Python, Flask і PostgreSQL. Ментор у студклубі.", "Київ", (16, 185, 129)),
    ("iryna_p", "iryna.p@example.com", "Ірина Петренко", "Data Science, ML і трохи фотографії.", "Харків", (245, 158, 11)),
    ("taras_d", "taras.d@example.com", "Тарас Дмитренко", "DevOps-ентузіаст: Docker, CI/CD, Linux.", "Одеса", (99, 102, 241)),
]

PROFILES = {
    "yevhen": ("Євген Василинюк", "Студент КНУіВС, ІПЗ. Цікавлюся розвитком ШІ та веброзробкою на Flask.", "Київ",
               "https://github.com/yevhen-vasylyniuk", (43, 108, 176)),
    "petro": ("Петро Вацко", "Пишу про новини кафедри та навчання.", "Житомир", None, (220, 38, 38)),
    "olena_k": ("Олена Коваленко", "QA-інженерка, тестую все, що рухається.", "Вінниця", None, (124, 58, 237)),
    "user1": ("Іван Мельник", "Тільки починаю шлях у програмуванні.", "Полтава", None, (75, 85, 99)),
}

POSTS = [
    ("maria_s", "5 порад для адаптивної верстки", "tech", ["CSS", "Frontend"], (236, 72, 153),
     "<p>Адаптивність — це не лише медіазапити. Ось що мені допомагає щодня:</p>"
     "<ol><li>Mobile-first підхід</li><li><strong>CSS Grid</strong> для макета, Flexbox для компонентів</li>"
     "<li>Одиниці <code>rem</code> і <code>clamp()</code></li><li>Тестування на реальних пристроях</li>"
     "<li>Менше фреймворків — більше розуміння</li></ol>"),
    ("andrii.k", "REST API на Flask: з чого почати", "tech", ["Flask", "Python", "API"], (16, 185, 129),
     "<p>Хороший API — це передбачувані <strong>URL</strong>, правильні <em>HTTP-методи</em> і коди стану.</p>"
     "<blockquote>GET читає, POST створює, DELETE видаляє — і жодних дій через GET.</blockquote>"
     "<p>У наступному пості покажу, як документувати API через Swagger.</p>"),
    ("iryna_p", "Як я почала вивчати машинне навчання", "publication", ["ML", "Навчання"], (245, 158, 11),
     "<p>Рік тому я нічого не знала про ML. Мій план був простий: <strong>Python → NumPy → pandas → scikit-learn</strong>.</p>"
     "<p>Найважливіше — практика на реальних датасетах і не боятися помилок.</p>"),
    ("taras_d", "Docker для студентських проєктів", "tech", ["DevOps", "Docker"], (99, 102, 241),
     "<p>Контейнер — це гарантія, що проєкт запуститься однаково і у вас, і у викладача.</p>"
     "<ul><li><code>Dockerfile</code> з офіційного образу python</li><li><code>docker compose</code> для БД</li>"
     "<li>Змінні середовища замість паролів у коді</li></ul>"),
    ("yevhen", "Робимо соцмережу на Flask: підсумки лабораторних", "publication", ["Flask", "Навчання"], (43, 108, 176),
     "<p>За дев'ять лабораторних мій застосунок виріс від сторінки резюме до <strong>соцмережі</strong>: "
     "профілі, підписки, коментарі, лайки, сповіщення, REST API та адмінка.</p>"
     "<p>Найцікавіше було розібратися зі зв'язками <em>багато до багатьох</em> і проблемою N+1.</p>"),
    ("maria_s", "Темна тема без болю", "tech", ["CSS", "Frontend"], (190, 24, 93),
     "<p>Bootstrap 5.3 підтримує <code>data-bs-theme=\"dark\"</code> з коробки. Достатньо змінювати один атрибут.</p>"),
    ("olena_k", "Чому тести — це не втрата часу", "publication", ["Тестування", "Python"], (124, 58, 237),
     "<p>Кожен знайдений тестом баг — це баг, якого не знайде користувач.</p>"
     "<p>Почніть з малого: один тест на кожен маршрут.</p>"),
    ("andrii.k", "SQLAlchemy 2.0: select() замість query()", "tech", ["Python", "SQLAlchemy"], (5, 150, 105),
     "<p>Новий стиль: <code>db.session.scalars(db.select(User))</code>. Він однаковий для ORM і Core.</p>"),
    ("iryna_p", "Осінній Київ через об'єктив", "other", ["Фото"], (217, 119, 6),
     "<p>Трохи відпочинку від коду — прогулянка Андріївським узвозом.</p>"),
    ("taras_d", "GitHub Actions за 10 хвилин", "tech", ["DevOps", "Git"], (79, 70, 229),
     "<p>Автоматичний запуск тестів на кожен push — найпростіший CI, який варто додати в будь-який проєкт.</p>"),
]

COMMENTS = [
    "Дуже корисно, дякую!", "Зберегла собі в обране 🔖", "А можна приклад коду?", "Згоден на всі 100%",
    "Якраз шукав про це", "Класно пояснено 👍", "Чекаю на продовження!", "Спробую на своєму проєкті",
]


def _gradient_image(color, size=(1200, 700), seed=0) -> FileStorage:
    """Генерує зображення-обкладинку з градієнтом і колами (без зовнішніх файлів)."""
    rng = random.Random(seed)
    image = Image.new("RGB", size, color)
    draw = ImageDraw.Draw(image)
    width, height = size
    for y in range(height):
        shade = y / height
        draw.line([(0, y), (width, y)], fill=tuple(int(c * (1 - 0.45 * shade)) for c in color))
    for _ in range(7):
        radius = rng.randint(60, 220)
        x, y = rng.randint(0, width), rng.randint(0, height)
        tint = tuple(min(255, c + rng.randint(30, 90)) for c in color)
        draw.ellipse([x - radius, y - radius, x + radius, y + radius], outline=tint, width=rng.randint(4, 14))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    buffer.seek(0)
    return FileStorage(buffer, filename="cover.png")


def _avatar_image(color, seed) -> FileStorage:
    return _gradient_image(color, size=(300, 300), seed=seed)


def seed_demo():
    rng = random.Random(2026)
    now = datetime.now().replace(second=0, microsecond=0)

    def days_ago(max_days):
        return now - timedelta(days=rng.randint(0, max_days), hours=rng.randint(0, 12), minutes=rng.randint(0, 59))

    # Користувачі та профілі
    users = {user.username: user for user in db.session.scalars(db.select(User))}
    for username, email, full_name, bio, location, color in USERS:
        if username not in users:
            user = User(username=username, email=email, password=User.hash_password(DEMO_PASSWORD),
                        created_at=days_ago(30))
            user.profile = Profile(full_name=full_name, bio=bio, location=location)
            user.profile.avatar = save_image(_avatar_image(color, len(users)), "avatars", (256, 256), crop=True)
            db.session.add(user)
            users[username] = user
    for username, (full_name, bio, location, website, color) in PROFILES.items():
        if username in users:
            profile = users[username].get_profile()
            if not profile.full_name:
                profile.full_name, profile.bio, profile.location, profile.website = full_name, bio, location, website
                profile.avatar = save_image(_avatar_image(color, hash(username) % 100), "avatars", (256, 256), crop=True)
    if "yevhen" in users:
        users["yevhen"].role = "admin"
    db.session.commit()

    # Теги
    tags = {tag.name: tag for tag in db.session.scalars(db.select(Tag))}

    def tag(name):
        if name not in tags:
            tags[name] = Tag(name=name)
            db.session.add(tags[name])
        return tags[name]

    # Пости з обкладинками
    existing_titles = set(db.session.scalars(db.select(Post.title)))
    for index, (username, title, category, tag_names, color, content) in enumerate(POSTS):
        if title in existing_titles or username not in users:
            continue
        post = Post(title=title, content=content, category=category, user=users[username],
                    posted=days_ago(13), tags=[tag(name) for name in tag_names])
        post.image = save_image(_gradient_image(color, seed=index), "posts", (1200, 800))
        db.session.add(post)
    db.session.commit()

    all_users = list(users.values())
    posts = list(db.session.scalars(db.select(Post).where(Post.is_active)))

    # Підписки (лише при першому запуску — команда ідемпотентна)
    if not db.session.scalar(db.select(db.func.count()).select_from(follows)):
        for user in all_users:
            for other in rng.sample(all_users, k=min(4, len(all_users))):
                user.follow(other)
        db.session.commit()

    # Коментарі, лайки, обране — розподілені за останні 2 тижні (для графіків статистики)
    if not db.session.scalar(db.select(db.func.count(Comment.id))):
        for post in posts:
            for author in rng.sample(all_users, k=rng.randint(1, 3)):
                db.session.add(Comment(body=rng.choice(COMMENTS), post=post, user=author,
                                       created_at=max(post.posted, days_ago(13))))
    db.session.commit()

    already_liked = db.session.scalar(db.select(db.func.count()).select_from(post_likes))
    for post in [] if already_liked else posts:
        for user in rng.sample(all_users, k=rng.randint(1, len(all_users) - 1)):
            if user not in post.liked_by:
                db.session.execute(post_likes.insert().values(user_id=user.id, post_id=post.id,
                                                              created_at=max(post.posted, days_ago(13))))
        if rng.random() < 0.4:
            saver = rng.choice(all_users)
            if saver not in post.bookmarked_by:
                db.session.execute(bookmarks.insert().values(user_id=saver.id, post_id=post.id,
                                                             created_at=days_ago(5)))
    db.session.commit()

    # Сповіщення для головного демо-користувача
    target = users.get("yevhen")
    if target and not target.notifications:
        my_post = next((p for p in posts if p.user == target), None)
        others = [u for u in all_users if u != target]
        for actor in others[:3]:
            db.session.add(Notification(user=target, actor=actor, kind=KIND_FOLLOW, created_at=days_ago(3)))
        if my_post:
            for actor in others[3:6]:
                db.session.add(Notification(user=target, actor=actor, kind=KIND_LIKE, post=my_post,
                                            created_at=days_ago(2)))
            for comment in [c for c in my_post.comments if c.user != target][:2]:
                db.session.add(Notification(user=target, actor=comment.user, kind=KIND_COMMENT, post=my_post,
                                            comment=comment, created_at=comment.created_at))
        db.session.commit()

    return {
        "users": len(all_users),
        "posts": len(posts),
        "comments": db.session.scalar(db.select(db.func.count(Comment.id))),
        "likes": db.session.scalar(db.select(db.func.count()).select_from(post_likes)),
        "follows": db.session.scalar(db.select(db.func.count()).select_from(follows)),
    }
