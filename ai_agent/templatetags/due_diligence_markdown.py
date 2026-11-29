import re

from django import template
from django.utils.safestring import mark_safe
from markdown_it import MarkdownIt

register = template.Library()


@register.filter
def due_diligence_markdown(value):
    """Render untrusted due diligence Markdown without HTML, links or images."""
    text = re.sub(r"\(\[([^\]]+)\]\(\[URL省略\]", r"（出典: \1）", value or "")
    parser = (
        MarkdownIt("commonmark", {"html": False})
        .enable("table")
        .disable(["link", "image", "autolink"])
    )
    return mark_safe(parser.render(text))
