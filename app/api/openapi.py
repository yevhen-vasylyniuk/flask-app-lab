"""Специфікація OpenAPI 3 для Swagger UI (/api/v1/docs)."""


def _json(description, schema_ref=None):
    content = {"application/json": {"schema": {"$ref": schema_ref}}} if schema_ref else {}
    return {"description": description, **({"content": content} if content else {})}


def build_spec(base_url: str) -> dict:
    post_id = {"name": "post_id", "in": "path", "required": True, "schema": {"type": "integer"}}
    username = {"name": "username", "in": "path", "required": True, "schema": {"type": "string"}}
    auth_errors = {"401": _json("Потрібна автентифікація", "#/components/schemas/Error"),
                   "404": _json("Не знайдено", "#/components/schemas/Error")}
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "FlaskSocial REST API",
            "version": "1.0",
            "description": "Змінювальні запити потребують входу на сайт і заголовка X-CSRFToken.",
        },
        "servers": [{"url": base_url}],
        "paths": {
            "/posts": {"get": {
                "summary": "Список публікацій з пагінацією", "tags": ["Пости"],
                "parameters": [
                    {"name": "page", "in": "query", "schema": {"type": "integer", "default": 1}},
                    {"name": "per_page", "in": "query", "schema": {"type": "integer", "default": 6, "maximum": 50}},
                    {"name": "author", "in": "query", "schema": {"type": "string"}},
                ],
                "responses": {"200": _json("Сторінка постів", "#/components/schemas/PostPage")},
            }},
            "/posts/{post_id}": {"get": {
                "summary": "Один пост", "tags": ["Пости"], "parameters": [post_id],
                "responses": {"200": _json("Пост", "#/components/schemas/Post"),
                              "404": _json("Не знайдено", "#/components/schemas/Error")},
            }},
            "/posts/{post_id}/like": {
                "post": {"summary": "Вподобати пост", "tags": ["Реакції"], "parameters": [post_id],
                         "responses": {"201": _json("Лайк додано"), "200": _json("Вже вподобано"), **auth_errors}},
                "delete": {"summary": "Прибрати лайк", "tags": ["Реакції"], "parameters": [post_id],
                           "responses": {"200": _json("Лайк прибрано"), **auth_errors}},
            },
            "/posts/{post_id}/bookmark": {
                "post": {"summary": "Додати в обране", "tags": ["Реакції"], "parameters": [post_id],
                         "responses": {"201": _json("Додано"), **auth_errors}},
                "delete": {"summary": "Прибрати з обраного", "tags": ["Реакції"], "parameters": [post_id],
                           "responses": {"200": _json("Прибрано"), **auth_errors}},
            },
            "/users/{username}": {"get": {
                "summary": "Публічний профіль користувача", "tags": ["Користувачі"], "parameters": [username],
                "responses": {"200": _json("Профіль", "#/components/schemas/User"),
                              "404": _json("Не знайдено", "#/components/schemas/Error")},
            }},
            "/users/{username}/follow": {
                "post": {"summary": "Підписатися", "tags": ["Користувачі"], "parameters": [username],
                         "responses": {"201": _json("Підписка оформлена"),
                                       "400": _json("Підписка на себе", "#/components/schemas/Error"), **auth_errors}},
                "delete": {"summary": "Відписатися", "tags": ["Користувачі"], "parameters": [username],
                           "responses": {"200": _json("Відписано"), **auth_errors}},
            },
            "/notifications/unread": {"get": {
                "summary": "Кількість непрочитаних сповіщень", "tags": ["Сповіщення"],
                "responses": {"200": _json("Лічильник"), "401": auth_errors["401"]},
            }},
        },
        "components": {"schemas": {
            "Error": {"type": "object", "properties": {"error": {"type": "object", "properties": {
                "status": {"type": "integer"}, "message": {"type": "string"}}}}},
            "Post": {"type": "object", "properties": {
                "id": {"type": "integer"}, "title": {"type": "string"}, "content": {"type": "string"},
                "category": {"type": "string"}, "posted": {"type": "string"}, "image": {"type": "string"},
                "author": {"type": "string"}, "tags": {"type": "array", "items": {"type": "string"}},
                "likes": {"type": "integer"}, "comments": {"type": "integer"},
                "liked": {"type": "boolean"}, "bookmarked": {"type": "boolean"}, "url": {"type": "string"}}},
            "PostPage": {"type": "object", "properties": {
                "items": {"type": "array", "items": {"$ref": "#/components/schemas/Post"}},
                "page": {"type": "integer"}, "pages": {"type": "integer"}, "total": {"type": "integer"}}},
            "User": {"type": "object", "properties": {
                "username": {"type": "string"}, "name": {"type": "string"}, "bio": {"type": "string"},
                "avatar": {"type": "string"}, "posts": {"type": "integer"}, "followers": {"type": "integer"},
                "following": {"type": "integer"}, "is_following": {"type": "boolean"}, "url": {"type": "string"}}},
        }},
    }
