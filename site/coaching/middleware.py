from django.conf import settings
from django.contrib.auth import get_user_model, login


class SoloUserMiddleware:
    """Installation privée : connecte tout visiteur sous COACH_SOLO_USER, sans mot de passe.

    Sert sur un réseau privé, pour une installation à un seul joueur.
    Les réglages refusent ce mode en production.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        name = settings.COACH_SOLO_USER
        # /sante/ est appelé toutes les dix secondes par le conteneur : pas de session pour lui.
        if name and not request.user.is_authenticated and request.path != "/sante/":
            User = get_user_model()
            user, created = User.objects.get_or_create(username=name, defaults={"is_staff": True, "is_superuser": True})
            if created:
                user.set_unusable_password()
                user.save()
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return self.get_response(request)
