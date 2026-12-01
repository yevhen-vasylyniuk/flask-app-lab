"""Безпечне збереження зображень за допомогою Pillow."""
import os
import uuid

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF"}


class InvalidImage(ValueError):
    pass


def save_image(file_storage, subfolder: str, size: tuple[int, int], crop: bool = False) -> str:
    """Перевіряє, що файл — справжнє зображення, зменшує його і зберігає як JPEG.

    Повертає шлях відносно MEDIA_FOLDER, наприклад "avatars/3f2a….jpg".
    Ім'я файлу генерується (UUID), тому оригінальна назва ніде не використовується.
    """
    try:
        image = Image.open(file_storage.stream)
        image.load()
    except (UnidentifiedImageError, OSError) as error:
        raise InvalidImage("Файл не є коректним зображенням.") from error

    if image.format not in ALLOWED_FORMATS:
        raise InvalidImage("Дозволені лише JPG, PNG, WEBP або GIF.")

    image = ImageOps.exif_transpose(image)  # правильна орієнтація фото з телефону
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        background = Image.new("RGB", image.size, "white")
        background.paste(image, mask=image.getchannel("A"))
        image = background
    else:
        image = image.convert("RGB")

    if crop:
        image = ImageOps.fit(image, size, Image.Resampling.LANCZOS)
    else:
        image.thumbnail(size, Image.Resampling.LANCZOS)

    folder = os.path.join(current_app.config["MEDIA_FOLDER"], subfolder)
    os.makedirs(folder, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.jpg"
    image.save(os.path.join(folder, filename), "JPEG", quality=85, optimize=True)
    return f"{subfolder}/{filename}"


def delete_image(relative_path: str | None) -> None:
    if not relative_path:
        return
    path = os.path.join(current_app.config["MEDIA_FOLDER"], relative_path)
    if os.path.isfile(path):
        os.remove(path)
