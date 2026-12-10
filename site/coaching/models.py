from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

TIERS = [
    ("fer", "Fer"), ("bronze", "Bronze"), ("argent", "Argent"), ("or", "Or"), ("platine", "Platine"),
    ("emeraude", "Émeraude"), ("diamant", "Diamant"), ("master", "Master"), ("grandmaster", "Grand Maître"),
    ("challenger", "Challenger"),
]
TIER_ORDER = [key for key, _ in TIERS]
DIVISIONS = [(4, "IV"), (3, "III"), (2, "II"), (1, "I")]

CAUSES = [   # ce qui a coûté la partie, pour une place de 5e à 8e
    ("eco", "Or : intérêts cassés, pas assez d'or au bon moment"),
    ("niveau", "Niveaux en retard sur les autres"),
    ("roll", "Relances au mauvais moment"),
    ("objets", "Objets : composants gardés ou mal posés"),
    ("conteste", "Compo contestée, pas de 2★"),
    ("compo", "Compo mal choisie pour mes objets"),
    ("pv", "Trop de PV perdus au début"),
    ("placement", "Positionnement"),
    ("mental", "Mental : partie jouée énervé ou distrait"),
    ("chance", "Vraie malchance"),
    ("inconnu", "Je ne sais pas"),
]

CARRIERS = [("physique", "Physique"), ("magique", "Magique")]   # le type du porteur d'une compo
REF_PLAYED = [   # « Qu'as-tu joué ? » dans le bilan, quand une compo de référence est choisie
    ("ref", "Ma compo de référence"),
    ("repli", "Mon repli"),
    ("autre", "Autre chose"),
]


def today():
    return timezone.localdate()


class LessonProgress(models.Model):
    """Où en est un joueur sur une leçon du parcours (le contenu lui-même est dans coaching/content/)."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lessons")
    lesson = models.CharField(max_length=40)                      # slug de la leçon
    best = models.PositiveSmallIntegerField(default=0)            # meilleur score, en %
    tries = models.PositiveIntegerField(default=0)
    done_at = models.DateTimeField(null=True, blank=True)         # première fois au-dessus du seuil de validation
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "lesson"], name="lesson_once_per_owner")]

    def __str__(self):
        return "%s : %s (%d %%)" % (self.owner, self.lesson, self.best)


class DrillRun(models.Model):
    """Une série d'entraînement terminée."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="drill_runs")
    drill = models.CharField(max_length=30)                       # nom du générateur (drills.DRILLS)
    correct = models.PositiveSmallIntegerField()
    total = models.PositiveSmallIntegerField()
    seconds = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    @property
    def percent(self):
        return round(100 * self.correct / self.total) if self.total else 0

    def __str__(self):
        return "%s : %s %d/%d" % (self.owner, self.drill, self.correct, self.total)


class Game(models.Model):
    """Une partie jouée, avec son bilan. Les réponses facultatives valent None quand elles n'ont pas été données."""
    QUEUES = [("classee", "Classée"), ("normale", "Normale")]

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="games")
    played_on = models.DateField(default=today)
    queue = models.CharField(max_length=10, choices=QUEUES, default="classee")
    placement = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(8)])
    comp = models.CharField(max_length=80, blank=True)            # nom libre de la compo jouée
    ref_played = models.CharField(max_length=6, choices=REF_PLAYED, blank=True)   # réponse du jour, vide sans compo de référence

    gold_left = models.PositiveSmallIntegerField(null=True, blank=True)        # or restant à l'élimination
    hit_50 = models.BooleanField(null=True, blank=True)                        # 50 or atteints pendant le stage 3
    no_guide = models.BooleanField(null=True, blank=True)                      # jouée sans ouvrir de guide
    level_45 = models.PositiveSmallIntegerField(null=True, blank=True,         # niveau à 4-5
                                                validators=[MinValueValidator(1), MaxValueValidator(10)])
    idle_components = models.PositiveSmallIntegerField(null=True, blank=True)  # composants inutilisés au pire, stage 3
    knew_contest = models.BooleanField(null=True, blank=True)                  # savait qui le contestait avant le stage 4
    pivot = models.BooleanField(null=True, blank=True)                         # a changé de compo en cours de partie
    repositioned = models.BooleanField(null=True, blank=True)                  # a repositionné à chaque round du stage 5

    cause = models.CharField(max_length=12, choices=CAUSES, blank=True)
    cause_note = models.CharField(max_length=300, blank=True)
    turning_round = models.CharField(max_length=5, blank=True)                 # round où la partie a basculé, « 4-1 »

    tier = models.CharField(max_length=12, choices=TIERS, blank=True)          # rang après la partie
    division = models.PositiveSmallIntegerField(null=True, blank=True, choices=DIVISIONS)
    lp = models.PositiveSmallIntegerField(null=True, blank=True)
    patch = models.CharField(max_length=8, blank=True)                         # « 19.1 »
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-played_on", "-created_at", "-id"]

    @property
    def top4(self):
        return self.placement <= 4

    @property
    def has_cause(self):
        return bool(self.cause) and self.cause != "inconnu"

    @property
    def rank_label(self):
        if not self.tier:
            return ""
        label = self.get_tier_display()
        if self.division and self.tier not in ("master", "grandmaster", "challenger"):
            label += " " + self.get_division_display()
        return label + (" · %d LP" % self.lp if self.lp is not None else "")

    def __str__(self):
        return "%s : %s, %de" % (self.owner, self.played_on, self.placement)


class RefComp(models.Model):
    """La compo de référence du joueur et son repli. La plus récente est celle en cours ; les anciennes restent, avec leur date.

    Le site ne connaît que le nom que le joueur leur donne : aucune liste de compos (voir CONCEPTION.md).
    """
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ref_comps")
    name = models.CharField(max_length=80)
    carrier = models.CharField(max_length=10, choices=CARRIERS)
    fallback = models.CharField(max_length=80)                    # le repli, avec un porteur du même type
    chosen_at = models.DateTimeField(default=timezone.now)
    checked_at = models.DateTimeField(default=timezone.now)       # dernière vérification après un patch

    class Meta:
        ordering = ["-chosen_at", "-id"]

    def __str__(self):
        return "%s : %s (repli %s)" % (self.owner, self.name, self.fallback)


class Declaration(models.Model):
    """Ce que le site ne peut pas mesurer et que le joueur déclare lui-même (le tutoriel du jeu, par exemple)."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="declarations")
    key = models.CharField(max_length=30)
    done_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "key"], name="declaration_once_per_owner")]

    def __str__(self):
        return "%s : %s" % (self.owner, self.key)
