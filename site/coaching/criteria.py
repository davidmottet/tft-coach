"""Les 24 critères du programme, quatre par phase, et la façon dont le site les mesure.

Un critère ne se coche pas à la main : il se valide à partir des leçons, des séries d'entraînement et des bilans
de parties. Chaque critère sait en revanche dire où il se travaille (clé « link »), pour que la page y mène d'un clic. Seule exception, ce que le site ne peut pas voir (le tutoriel du jeu) : une déclaration (modèle Declaration).
"""
import functools

from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from . import content, drills
from .models import TIER_ORDER, TIERS

TIER_LABELS = dict(TIERS)

PHASES = [   # id, titre, de quel rang à quel rang, LP à gagner, ce qu'on y apprend
    (0, "Découverte", "avant le classé", "10 à 15 parties normales", "Tu apprends l'écran et les règles en parties normales, sans rien risquer."),
    (1, "De Fer à Or", "Fer → Or", "1 000 LP", "À ces rangs, la plupart des joueurs gaspillent leur or. Une économie propre et un plateau en 2★ suffisent pour finir dans le top 4."),
    (2, "D'Or à Platine", "Or → Platine", "400 LP", "Tu sais garder ton or. Il faut maintenant le dépenser au bon moment."),
    (3, "De Platine à Émeraude", "Platine → Émeraude", "400 LP", "Tes adversaires savent économiser. La différence se fait sur l'information : qui joue quoi, et ce que la partie te donne."),
    (4, "D'Émeraude à Diamant", "Émeraude → Diamant", "400 LP", "Tout le monde connaît les compos. Tu gagnes en jouant ce que la partie t'offre."),
    (5, "De Diamant à Master", "Diamant → Master", "400 LP", "Les écarts sont petits. Tu montes par la régularité : moins de 7e et de 8e places."),
]


class Facts:
    """Ce que le site sait d'un joueur, chargé une fois par page."""

    def __init__(self, user):
        self.user = user
        self.games = list(user.games.all())                              # les plus récentes d'abord
        self.ranked = [g for g in self.games if g.queue == "classee"]
        self.lessons = {p.lesson: p for p in user.lessons.all()}
        self.declared = set(user.declarations.values_list("key", flat=True))
        self.ref_comp = user.ref_comps.first()                           # la compo de référence en cours, ou None
        self.runs = {}
        for run in user.drill_runs.all():                                # les plus récentes d'abord
            self.runs.setdefault(run.drill, []).append(run)

    # -- rang
    @property
    def rank_game(self):
        return next((g for g in self.games if g.tier), None)

    @property
    def tier(self):
        game = self.rank_game
        return game.tier if game else ""

    def at_least(self, tier):
        return bool(self.tier) and TIER_ORDER.index(self.tier) >= TIER_ORDER.index(tier)

    # -- leçons et entraînement
    def lesson_done(self, slug):
        progress = self.lessons.get(slug)
        return bool(progress and progress.done_at)

    def drill_streak(self, name):
        """Nombre de séries réussies d'affilée, en partant de la plus récente."""
        count = 0
        for run in self.runs.get(name, []):
            if run.total >= 5 and run.percent >= settings.COACH_DRILL_SCORE:
                count += 1
            else:
                break
        return count

    def drill_mastered(self, name):
        return self.drill_streak(name) >= settings.COACH_DRILL_RUNS

    # -- régularité
    @functools.cached_property
    def lesson_days(self):
        return {timezone.localtime(p.updated_at).date() for p in self.lessons.values()}

    @functools.cached_property
    def drill_days(self):
        return {timezone.localtime(run.created_at).date() for runs in self.runs.values() for run in runs}

    @functools.cached_property
    def game_days(self):
        return {g.played_on for g in self.games}

    @property
    def active_days(self):
        """Les jours où le joueur a fait quelque chose : une leçon, une série ou une partie notée."""
        return self.lesson_days | self.drill_days | self.game_days

    # -- parties
    def answered(self, field, n, games=None):
        """Les n dernières parties où cette question du bilan a une réponse."""
        return [g for g in (self.games if games is None else games) if getattr(g, field) is not None][:n]

    @staticmethod
    def average(games):
        return sum(g.placement for g in games) / len(games) if games else None


def fmt_avg(value):
    return ("%.2f" % value).replace(".", ",") if value is not None else "–"


def result(done, progress="", todo="", link=("game_new",)):
    """link : la page où ce critère se travaille (nom de route, puis ses arguments)."""
    return {"done": bool(done), "progress": progress, "todo": todo, "link": link}


def _drill(name):
    def run(f):
        streak, need = f.drill_streak(name), settings.COACH_DRILL_RUNS
        last = f.runs.get(name, [None])[0]
        progress = "%d série%s réussie%s sur %d" % (min(streak, need), "s" * (streak > 1), "s" * (streak > 1), need)
        if last and streak == 0:
            progress += ", dernière : %d/%d" % (last.correct, last.total)
        return result(streak >= need, progress, "Entraînement « %s »" % drills.DRILLS[name]["titre"], ("drill", name))
    return run


def _share(field, n, need, wanted=lambda v: bool(v), label="parties"):
    """Au moins `need` bonnes réponses sur les n dernières parties où la question a été posée."""
    def run(f):
        games = f.answered(field, n)
        good = sum(1 for g in games if wanted(getattr(g, field)))
        done = len(games) >= n and good >= need
        return result(done, "%d sur tes %d dernières %s notées (il en faut %d sur %d)" % (good, len(games), label, need, n)
                      if games else "aucune partie notée pour l'instant", "Note tes parties")
    return run


def _rank(tier):
    def run(f):
        return result(f.at_least(tier), "rang actuel : %s" % (TIER_LABELS[f.tier] if f.tier else "pas encore noté"),
                      "Indique ton rang quand tu notes une partie classée")
    return run


def p0_a(f):
    played, tuto = len(f.games), "tutoriel" in f.declared
    return result(tuto and played >= 10, "tutoriel %s, %d partie%s notée%s sur 10"
                  % ("fait" if tuto else "à faire", played, "s" * (played > 1), "s" * (played > 1)),
                  "Fais le tutoriel du jeu, puis note tes 10 premières parties")


def p1_b(f):
    games = [g for g in f.games if g.placement > 1 and g.gold_left is not None][:5]
    good = sum(1 for g in games if g.gold_left < 10)
    return result(len(games) >= 5 and good == 5, "%d sur tes %d dernières éliminations avec moins de 10 or (il en faut 5 sur 5)"
                  % (good, len(games)) if games else "aucune partie notée pour l'instant", "Note l'or qu'il te reste à ta mort")


def p1_c(f):
    if not f.ref_comp:
        return result(False, "pas encore de compo de référence", "Choisis ta compo de référence", ("my_comp",))
    games = f.games[:5]
    good = sum(1 for g in games if g.ref_played in ("ref", "repli") and g.no_guide)
    return result(len(games) >= 5 and good == 5,
                  "%d sur tes %d dernières parties notées jouées avec ta compo ou ton repli, sans guide (il en faut 5 sur 5)"
                  % (good, len(games)) if games else "aucune partie notée pour l'instant",
                  "Note chaque partie : ce que tu as joué, et si tu as ouvert un guide")


def p1_d(f):
    games = f.ranked[:20]
    avg = f.average(games)
    done = len(games) >= 20 and avg < 4.2 and f.at_least("or")
    return result(done, "place moyenne %s sur %d partie%s classée%s (il en faut 20), rang %s"
                  % (fmt_avg(avg), len(games), "s" * (len(games) > 1), "s" * (len(games) > 1),
                     TIER_LABELS[f.tier] if f.tier else "pas encore noté"), "Joue en classé et note chaque partie")


def p2_c(f):
    counts = {}
    for g in f.games:
        if g.comp.strip() and g.no_guide:
            key = g.comp.strip().lower()
            counts[key] = counts.get(key, 0) + 1
    solid = sum(1 for n in counts.values() if n >= 3)
    return result(solid >= 3, "%d compo%s jouée%s au moins 3 fois sans guide (il en faut 3)"
                  % (solid, "s" * (solid > 1), "s" * (solid > 1)), "Note le nom de ta compo et si tu as ouvert un guide")


def p3_b(f):
    done = any(g.pivot and g.top4 for g in f.games)
    return result(done, "fait" if done else "pas encore", "Note « j'ai changé de compo » dans ton bilan le jour où ça arrive")


def _causes(with_round):
    def run(f):
        bad = [g for g in f.games if not g.top4][:10]
        good = sum(1 for g in bad if g.has_cause and (g.turning_round or not with_round))
        what = "une cause et un round de bascule" if with_round else "une cause"
        return result(len(bad) >= 10 and good == 10, "%d sur tes %d dernières places de 5e à 8e ont %s (il en faut 10 sur 10)"
                      % (good, len(bad), what) if bad else "aucune place de 5e à 8e notée", "Écris la cause de chaque mauvaise partie")
    return run


def p4_a(f):
    comps = {g.comp.strip().lower() for g in f.games[:10] if g.comp.strip()}
    return result(len(f.games) >= 10 and len(comps) >= 4, "%d compo%s différente%s sur tes %d dernières parties (il en faut 4 sur 10)"
                  % (len(comps), "s" * (len(comps) > 1), "s" * (len(comps) > 1), min(len(f.games), 10)), "Note le nom de ta compo")


def p4_c(f):
    patches = [g.patch for g in f.ranked if g.patch]
    if len(set(patches)) < 2:
        return result(False, "il faut des parties notées sur deux patchs différents", "Indique le patch quand tu notes une partie")
    current = patches[0]
    games = [g for g in f.ranked if g.patch == current][:20]
    avg = f.average(games)
    return result(len(games) >= 20 and avg < 4.2, "place moyenne %s sur %d partie%s du patch %s (il en faut 20)"
                  % (fmt_avg(avg), len(games), "s" * (len(games) > 1), current), "Continue à noter le patch")


def p5_a(f):
    games = f.ranked[:50]
    low = sum(1 for g in games if g.placement >= 7)
    return result(len(games) >= 50 and low < 10, "%d place%s de 7e ou 8e sur tes %d dernières parties classées (moins de 10 sur 50)"
                  % (low, "s" * (low > 1), len(games)), "Joue en classé et note chaque partie")


def p5_c(f):
    games = [g for g in f.ranked if g.tier == "diamant"]
    avg = f.average(games)
    return result(len(games) >= 100 and avg < 4.3, "%d partie%s notée%s en Diamant, place moyenne %s (il en faut 100 sous 4,3)"
                  % (len(games), "s" * (len(games) > 1), "s" * (len(games) > 1), fmt_avg(avg)), "Indique ton rang à chaque partie")


CRITERIA = [   # id, phase, ce que tu sais faire, ce que ça veut dire, comment le site le mesure, fonction
    ("p0-a", 0, "J'ai fini le tutoriel et joué 10 parties normales.",
     "Le tutoriel t'est proposé au premier lancement de TFT. Une partie « normale » est une partie hors classement : mêmes règles, aucun LP en jeu. Au bout de dix parties, tu ne dois plus chercher où cliquer.",
     "Tu déclares le tutoriel ci-dessous, et le site compte les parties que tu notes.", p0_a),
    ("p0-b", 0, "Je sais dire combien d'or je toucherai au prochain round.",
     "Entre deux rounds, le jeu te verse de l'or : 5 de base, plus tes intérêts, plus 1 si tu gagnes le combat, plus ton bonus de série. Exemple : 28 or et une troisième victoire d'affilée donnent 5 + 2 + 1 + 1 = 9 or.",
     "Deux séries d'affilée de l'entraînement « Calculer son revenu » à 90 % ou plus.", _drill("revenu")),
    ("p0-c", 0, "Je connais l'effet des 8 composants.",
     "Un composant est une moitié d'objet. Chacun donne une seule statistique : l'épée des dégâts d'attaque, l'arc de la vitesse d'attaque, le bâton de la puissance, la larme du mana, la cotte de l'armure, le manteau de la résistance magique, la ceinture des PV, les gants des chances de critique.",
     "Deux séries d'affilée de l'entraînement « Les 8 composants » à 90 % ou plus.", _drill("composant")),
    ("p0-d", 0, "Je lis la notation 3-2 sans réfléchir.",
     "Le jeu numérote chaque round avec deux chiffres. Le premier est le stage, la grande manche. Le second est le round dans ce stage. « 3-2 » se lit « stage 3, round 2 ».",
     "Deux séries d'affilée de l'entraînement « Lire un round » à 90 % ou plus.", _drill("notation")),

    ("p1-a", 1, "Je touche 5 or d'intérêts au stage 3 dans 4 parties sur 5.",
     "Toucher 5 or d'intérêts veut dire avoir 50 or ou plus en banque. Le critère : pendant le stage 3, entre 3-1 et 3-7, ta banque atteint 50 or au moins une fois. Si tu n'y arrives pas, tu as trop dépensé au stage 2.",
     "Question du bilan « 50 or atteints au stage 3 ? » : oui dans 4 de tes 5 dernières parties.", _share("hit_50", 5, 4)),
    ("p1-b", 1, "Je meurs avec moins de 10 or.",
     "L'or ne sert plus à rien une fois que tu es éliminé. Quand tes PV sont bas et que le prochain combat peut t'éliminer, tu dépenses tout avant ce combat.",
     "Question du bilan « or restant à ton élimination » : moins de 10 sur tes 5 dernières éliminations.", p1_b),
    ("p1-c", 1, "Je joue ma compo de référence sans regarder de guide.",
     "Une « compo », pour composition, est un plateau de fin de partie : ses 8 champions, leurs traits, les 3 objets du porteur et les 3 objets du tank. Ta compo de référence est celle que tu joues à chaque partie, avec un repli du même type quand elle est contestée. La jouer sans guide veut dire que tu n'ouvres plus le site de statistiques pendant la partie.",
     "Tu choisis ta compo de référence sur la page « Ma compo ». Puis, dans le bilan, « Qu'as-tu joué ? » et « jouée sans ouvrir de guide ? » : ta compo ou ton repli, sans guide, sur tes 5 dernières parties.", p1_c),
    ("p1-d", 1, "Ma place moyenne est sous 4,2 sur 20 parties, et je suis Or.",
     "Ta place moyenne est la somme de tes places divisée par le nombre de parties. La moyenne de tous les joueurs est 4,5. Sous 4,2, tes LP montent régulièrement.",
     "Calculé sur tes 20 dernières parties classées, avec le rang que tu indiques.", p1_d),

    ("p2-a", 2, "Je suis niveau 8 au stage 4 dans presque toutes mes parties.",
     "Au niveau 8, ta boutique propose enfin des champions à 4 or : 30 % par case, contre 10 % au niveau 7. Le critère : tu es niveau 8 à 4-5 au plus tard.",
     "Question du bilan « ton niveau à 4-5 » : 8 ou plus dans 8 de tes 10 dernières parties.", _share("level_45", 10, 8, lambda v: v >= 8)),
    ("p2-b", 2, "Je n'ai jamais plus de 2 composants inutilisés au stage 3.",
     "Un composant inutilisé attend dans ta réserve sans être combiné ni posé. Pendant ce temps il ne te donne rien. Dès que deux composants forment un objet correct pour ton porteur ou ton tank, tu les combines.",
     "Question du bilan « composants en attente au stage 3, au pire » : 2 ou moins sur tes 10 dernières parties.", _share("idle_components", 10, 10, lambda v: v <= 2)),
    ("p2-c", 2, "Je joue trois compos sans antisèche.",
     "Tes composants décident de ce que tu peux jouer : des épées et des arcs vont à un porteur physique, des bâtons et des larmes à un porteur magique. Avec une seule compo, une partie sur deux te donne les mauvais objets. « Sans antisèche » veut dire sans guide de compo : l'antisèche des stages de ce site n'en contient aucune, tu peux la garder ouverte.",
     "Trois compos différentes, chacune notée au moins 3 fois « sans guide ».", p2_c),
    ("p2-d", 2, "Je suis Platine.", "", "Le rang que tu indiques en notant tes parties.", _rank("platine")),

    ("p3-a", 3, "Je sais qui me conteste avant le stage 4.",
     "Te contester, c'est collectionner les mêmes champions que toi, surtout ton porteur. Un champion à 4 or n'existe qu'en 10 exemplaires pour les 8 joueurs. À 3-2 puis à 4-1, fais le tour des 7 plateaux.",
     "Question du bilan « savais-tu qui te contestait ? » : oui dans 8 de tes 10 dernières parties.", _share("knew_contest", 10, 8)),
    ("p3-b", 3, "J'ai changé de compo en cours de partie et fini dans le top 4.",
     "Changer de compo en cours de partie s'appelle un pivot. Il se fait tôt, avant 3-2 si possible : tes champions 1★ se revendent sans perte, et les objets d'un champion vendu reviennent dans ta réserve.",
     "Une partie notée « j'ai changé de compo » avec une place de 1 à 4.", p3_b),
    ("p3-c", 3, "Chacune de mes mauvaises parties a une cause identifiée.",
     "Une mauvaise partie est une place de 5e à 8e. Sa cause tient en une phrase et désigne une décision, pas la malchance.",
     "Tes 10 dernières places de 5e à 8e ont toutes une cause dans leur bilan.", _causes(False)),
    ("p3-d", 3, "Je suis Émeraude.", "", "Le rang que tu indiques en notant tes parties.", _rank("emeraude")),

    ("p4-a", 4, "Je joue 5 compos et je choisis pendant la partie.",
     "À ce rang, tu décides entre 2-1 et 3-2, d'après ce que tu as reçu : tes composants, ton premier augment, tes champions en 2★.",
     "Au moins 4 compos différentes sur tes 10 dernières parties.", p4_a),
    ("p4-b", 4, "Je repositionne à chaque round au stage 5.",
     "Repositionner, c'est déplacer tes champions avant un combat en fonction du plateau d'en face : de quel côté est leur porteur, ont-ils un champion qui saute sur ta dernière rangée.",
     "Question du bilan « repositionné à chaque round du stage 5 ? » : oui dans 8 de tes 10 dernières parties.", _share("repositioned", 10, 8)),
    ("p4-c", 4, "Ma place moyenne reste sous 4,2 après un changement de patch.",
     "Un patch est une mise à jour du jeu, toutes les deux semaines. Les compos fortes changent. Tenir ta moyenne après un patch montre que tu gagnes par ta méthode, pas grâce à une compo trop forte.",
     "Place moyenne sous 4,2 sur 20 parties classées du patch en cours, après au moins un changement de patch.", p4_c),
    ("p4-d", 4, "Je suis Diamant.", "", "Le rang que tu indiques en notant tes parties.", _rank("diamant")),

    ("p5-a", 5, "Moins d'une partie sur cinq finit à la 7e ou à la 8e place.",
     "Les 7e et 8e places sont celles qui coûtent le plus de LP. À ce rang, tu montes en les évitant, plus qu'en gagnant des parties.",
     "Moins de 10 places de 7e ou 8e sur tes 50 dernières parties classées.", p5_a),
    ("p5-b", 5, "Je sais expliquer chacune de mes mauvaises parties.",
     "Tu ne donnes plus seulement la cause : tu donnes le round où la partie a basculé et ce qu'il fallait faire à la place.",
     "Tes 10 dernières places de 5e à 8e ont une cause et un round de bascule.", _causes(True)),
    ("p5-c", 5, "J'ai joué 100 parties en Diamant avec une place moyenne sous 4,3.",
     "100 parties représentent environ 60 heures de jeu. Sur un tel volume, la chance s'efface : une moyenne sous 4,3 contre des joueurs Diamant est un vrai niveau.",
     "100 parties classées notées avec le rang Diamant, et leur place moyenne.", p5_c),
    ("p5-d", 5, "Je suis Master.", "", "Le rang que tu indiques en notant tes parties.", _rank("master")),
]


def evaluate(facts):
    """Les phases avec leurs critères évalués, et l'indice de la phase en cours (la première non terminée)."""
    lesson_phases = {p["id"]: p for p in content.phases()}
    phases = []
    for pid, title, span, lp, intro in PHASES:
        items = []
        for cid, phase, label, meaning, measure, run in CRITERIA:
            if phase == pid:
                state = run(facts)
                items.append({"id": cid, "label": label, "meaning": meaning, "measure": measure, **state,
                              "url": reverse(state["link"][0], args=state["link"][1:])})
        lessons = [{**lesson, "done": facts.lesson_done(lesson["slug"]),
                    "best": facts.lessons[lesson["slug"]].best if lesson["slug"] in facts.lessons else None}
                   for lesson in lesson_phases.get(pid, {}).get("lecons", [])]
        phases.append({"id": pid, "titre": title, "span": span, "lp": lp, "intro": intro, "criteria": items,
                       "lessons": lessons, "a_venir": lesson_phases.get(pid, {}).get("a_venir", []),
                       "met": sum(1 for i in items if i["done"]), "done": all(i["done"] for i in items)})
    current = next((p["id"] for p in phases if not p["done"]), PHASES[-1][0])
    return phases, current
