"""Mise en forme des textes du contenu : typographie française, puis Markdown minimal.

Le contenu (leçons, exercices, critères) s'écrit simplement, avec des espaces et des apostrophes ordinaires.
Les espaces insécables et les apostrophes typographiques sont posées ici, à l'affichage.
"""
import re

from django.utils.safestring import mark_safe
from markdown_it import MarkdownIt

NBSP, FINE = " ", " "
_md = MarkdownIt("commonmark").enable("table")


def typo(text):
    text = re.sub(r" ([:;?!»])", NBSP + r"\1", text)
    text = text.replace("« ", "«" + NBSP)
    text = re.sub(r"(\d) %", r"\1" + FINE + "%", text)
    text = re.sub(r"(\d) (\d{3})\b", r"\1" + FINE + r"\2", text)
    text = re.sub(r"(\d) (LP|PV|XP|or|h|min)\b", r"\1" + NBSP + r"\2", text)
    return text.replace("'", "’")


def block(text):
    """Paragraphes, listes, tableaux. `3-2` devient une pastille de round."""
    return mark_safe(_md.render(typo(text or "")))


def inline(text):
    """Une phrase : gras et `3-2` seulement, sans <p>."""
    return mark_safe(_md.renderInline(typo(str(text if text is not None else ""))))


def ordinal(n):
    return "1re" if n == 1 else "%de" % n
