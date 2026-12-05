from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Crée le compte de test (en local) ou le premier administrateur (en production). Rien en mode lan."

    def handle(self, *args, **options):
        if settings.PRODUCTION:
            name, password = settings.COACH_ADMIN_USER, settings.COACH_ADMIN_PASSWORD
        elif settings.COACH_ENV == "local":
            name, password = settings.COACH_TEST_USER, settings.COACH_TEST_PASSWORD
        else:
            return
        if not name or not password:
            return
        User = get_user_model()
        if not User.objects.filter(username=name).exists():
            User.objects.create_superuser(username=name, password=password)
            self.stdout.write("Compte créé : %s" % name)
