import functools
import hashlib

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from .. import text

register = template.Library()
NBSP = " "


def number(v, decimals=0, unit=""):
    if v is None or v == "":
        return "–"
    out = ("%.*f" % (int(decimals), float(v))).replace(".", ",")
    return out + (NBSP + unit if unit else "")


@functools.lru_cache(maxsize=None)
def _fingerprint(path):
    found = finders.find(path)
    return hashlib.sha1(open(found, "rb").read()).hexdigest()[:10] if found else ""


@register.simple_tag
def asset(path):
    """L'adresse d'un fichier statique, suivie d'une empreinte de son contenu.

    Après une mise à jour du site, le navigateur recharge ainsi la feuille de style et le script tout de suite,
    au lieu de garder l'ancienne version en cache à côté d'une page nouvelle.
    """
    mark = _fingerprint(path)
    return static(path) + ("?v=" + mark if mark else "")


@register.filter
def fr(v, decimals=0):
    return number(v, decimals)


@register.filter
def pct(v, decimals=0):
    return number(v, decimals, "%")


@register.filter
def md(value):
    return text.block(value)


@register.filter
def mdi(value):
    return text.inline(value)


@register.filter
def typo(value):
    return text.typo(str(value or ""))


@register.filter
def place(value):
    """1 → 1re, 4 → 4e."""
    try:
        return text.ordinal(int(value))
    except (TypeError, ValueError):
        return "–"


@register.filter
def pl(value, forms="s"):
    """Accord en français : pluriel à partir de 2 (« 0 partie », « 1 partie », « 2 parties »).

    forms : la marque du pluriel (« s »), ou « singulier,pluriel » (« le lot,les lots »).
    """
    try:
        count = abs(float(value))
    except (TypeError, ValueError):
        count = len(value) if hasattr(value, "__len__") else 0
    one, _, many = forms.rpartition(",")
    return many if count >= 2 else one


@register.filter
def initial(name):
    return (name or "?").strip()[:1].upper()


@register.filter
def percent_of(part, whole):
    try:
        return round(100 * float(part) / float(whole))
    except (TypeError, ValueError, ZeroDivisionError):
        return 0


ICONS = {
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "chevron": '<path d="M6 9l6 6 6-6"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "book": '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 0 6.5 23H20"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.2"/>',
    "list": '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
    "chart": '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "logout": '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h10"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "edit": '<path d="M4 20h4L19 9l-4-4L4 16z"/>',
}


@register.simple_tag
def icon(name, size=20):
    return format_html(
        '<svg class="ico" width="{0}" height="{0}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{1}</svg>', size, mark_safe(ICONS.get(name, "")))


@register.simple_tag
def hex_ring(done, total, label="", size=104):
    """Un hexagone dont le contour se remplit : « 1/4 critères ». Le tour complet fait 325 unités."""
    total = max(int(total or 0), 1)
    done = min(max(int(done or 0), 0), total)
    points = "60,6 107,33 107,87 60,114 13,87 13,33"
    fill = ""
    if done:
        dash = "" if done == total else format_html(' stroke-dasharray="{} 325"', round(325 * done / total))
        fill = format_html('<polygon class="ring-fill" points="{}" stroke-width="9" stroke-linejoin="round" stroke-linecap="round"{}/>', points, dash)
    return format_html(
        '<svg class="ring" width="{0}" height="{0}" viewBox="0 0 120 120" role="img" aria-label="{1} sur {2} {3}">'
        '<polygon class="ring-track" points="{4}" stroke-width="9" stroke-linejoin="round"/>{5}'
        '<text x="60" y="{6}" text-anchor="middle" font-size="{7}" font-weight="800">{1}/{2}</text>'
        '<text class="ring-sub" x="60" y="80" text-anchor="middle" font-size="13">{3}</text></svg>',
        size, done, total, label, points, fill, 60 if label else 70, 30 if total < 10 else 26)


@register.simple_tag
def form_dots(games):
    """Les dernières parties en pastilles, la plus ancienne à gauche : vert dans le top 4, rouge au-delà."""
    dots = "".join(
        format_html('<span class="dot {}" title="{}">{}</span>', "good" if g.top4 else "bad",
                    "%s, %s" % (g.played_on.strftime("%d/%m"), g.get_queue_display().lower()), g.placement)
        for g in reversed(list(games)))
    return mark_safe('<span class="dots">%s</span>' % dots)


@register.simple_tag
def place_bars(places):
    """Répartition des places de 1 à 8, en barres."""
    top = max(places) or 1
    bars = "".join(
        format_html('<span class="pb {}"><i style="height:{}%"></i><b>{}</b><small>{}</small></span>',
                    "good" if i < 4 else "bad", round(100 * n / top), n, i + 1)
        for i, n in enumerate(places))
    return mark_safe('<span class="place-bars" role="img" aria-label="Répartition de tes places">%s</span>' % bars)
