"""Очищення HTML з візуального редактора від небезпечного коду (захист від XSS)."""
import re

import bleach
from markupsafe import Markup, escape

ALLOWED_TAGS = {
    "p", "br", "strong", "b", "em", "i", "u", "s", "strike", "sub", "sup",
    "h2", "h3", "h4", "blockquote", "code", "pre", "hr",
    "ul", "ol", "li", "a", "span",
}
ALLOWED_ATTRIBUTES = {
    "a": ["href", "title", "target", "rel"],
}
ALLOWED_PROTOCOLS = {"http", "https", "mailto"}
# Вміст цих тегів видаляємо повністю, а не лише самі теги
DANGEROUS_BLOCKS = re.compile(r"<(script|style|iframe|object)[^>]*>.*?</\1\s*>", re.IGNORECASE | re.DOTALL)


def clean_html(html: str | None) -> str:
    """Залишає лише дозволені теги й атрибути: <script>, onclick, javascript: тощо вирізаються."""
    if not html:
        return ""
    html = DANGEROUS_BLOCKS.sub("", html)
    cleaned = bleach.clean(html, tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRIBUTES,
                           protocols=ALLOWED_PROTOCOLS, strip=True)
    # Зовнішні посилання відкриваємо без передачі прав сторінці (rel=nofollow noopener)
    return bleach.linkify(cleaned, callbacks=[bleach.callbacks.nofollow, bleach.callbacks.target_blank])


def render_content(text: str | None) -> Markup:
    """HTML поста для шаблону. Старі пости без розмітки показуємо з переносами рядків."""
    if not text:
        return Markup("")
    if "<" not in text:
        paragraphs = escape(text).split("\n")
        return Markup("<br>").join(paragraphs)
    return Markup(clean_html(text))
