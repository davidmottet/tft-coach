"""Ce dont la barre du haut et la page de connexion ont besoin sur toutes les pages."""
from django.conf import settings


def nav(request):
    out = {"signup_open": settings.COACH_SIGNUP_OPEN}
    user = getattr(request, "user", None)
    if user and user.is_authenticated:
        out.update(nav_name=user.get_username(), carnet_url=settings.COACH_CARNET_URL, solo=bool(settings.COACH_SOLO_USER))
    return out
