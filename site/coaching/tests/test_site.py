"""Tests du site : contenu du parcours, générateurs d'exercices, critères, pages.

  docker compose --profile tests run --rm tests
"""
import json
import random
import re
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from coaching import content, criteria, drills
from coaching.models import Declaration, DrillRun, Game, LessonProgress, RefComp

User = get_user_model()


def game(owner, placement, days_ago=0, **extra):
    return Game.objects.create(owner=owner, placement=placement, played_on=date(2026, 12, 3) - timedelta(days=days_ago), **extra)


def crit(user, cid):
    phases, _ = criteria.evaluate(criteria.Facts(user))
    return next(c for p in phases for c in p["criteria"] if c["id"] == cid)


class ContentTests(TestCase):
    def test_parcours_loads_and_is_ordered(self):
        phases = content.phases()
        self.assertEqual([p["id"] for p in phases], [0, 1, 2, 3, 4, 5])
        self.assertGreaterEqual(len(phases[0]["lecons"]), 5)
        self.assertGreaterEqual(len(phases[1]["lecons"]), 5)
        slugs = [lesson["slug"] for lesson in content.lessons()]
        self.assertEqual(len(slugs), len(set(slugs)))

    def test_every_lesson_plays(self):
        for lesson in content.lessons():
            steps = content.player_steps(lesson, random.Random(1))
            questions = [s for s in steps if s["type"] != "texte"]
            self.assertEqual(len(questions), content.question_count(lesson), lesson["slug"])
            for step in questions:
                if step["type"] == "choix":
                    self.assertTrue(0 <= step["bonne"] < len(step["options"]), lesson["slug"])
                elif step["type"] == "associer":
                    self.assertEqual(sorted(step["answer"]), list(range(len(step["left"]))), lesson["slug"])
                else:
                    self.assertIsInstance(step["bonne"], int)

    def test_lesson_criteria_and_drill_lessons_exist(self):
        known = {c[0] for c in criteria.CRITERIA}
        for lesson in content.lessons():
            if lesson["critere"]:
                self.assertIn(lesson["critere"], known)
        for name, drill in drills.DRILLS.items():
            self.assertIsNotNone(content.lesson(drill["lecon"]), name)

    def test_following_lesson(self):
        slugs = [lesson["slug"] for lesson in content.lessons()]
        self.assertEqual(content.following(slugs[0])["slug"], slugs[1])
        self.assertIsNone(content.following(slugs[-1]))

    def test_french_typography(self):
        html = str(content.text.inline("Combien d'or ? 30 % : « oui »"))
        self.assertIn("d’or ?", html)
        self.assertIn("30 % :", html)
        self.assertIn("« oui »", html)


class CheatsheetTests(TestCase):
    def test_sheet_grows_with_the_phases(self):
        sizes = []
        for phase in range(6):
            sheet = content.cheatsheet(phase)
            self.assertEqual([s["id"] for s in sheet["stages"]], [1, 2, 3, 4, 5, 6])
            lines = sheet["toujours"] + [line for s in sheet["stages"] for line in s["lignes"]]
            self.assertTrue(all(line["phase"] <= phase for line in lines))
            sizes.append(len(lines))
        self.assertEqual(sizes, sorted(sizes))
        self.assertLess(sizes[1], sizes[5])
        self.assertTrue(all(s["lignes"] for s in content.cheatsheet(1)["stages"]))      # dès la phase 1, chaque stage a ses repères

    def test_level_marks_match_the_tempo_drill(self):
        """Les niveaux de l'antisèche sont ceux de l'exercice « tempo » : une seule vérité."""
        lines = {(line["quand"], line["html"]) for s in content.cheatsheet(1)["stages"] for line in s["lignes"]}
        for when, level in drills.TEMPO:
            self.assertTrue(any(q == when and "niveau %d" % level in html.lower() for q, html in lines), (when, level))


class DrillTests(TestCase):
    def test_rules(self):
        self.assertEqual([drills.interest(g) for g in (0, 9, 10, 34, 49, 50, 72)], [0, 0, 1, 3, 4, 5, 5])
        self.assertEqual([drills.streak_bonus(n) for n in (1, 2, 3, 4, 5, 6, 9)], [0, 0, 1, 1, 2, 3, 3])

    def test_generators_are_sound(self):
        for name in drills.DRILLS:
            for seed in range(40):
                questions = drills.generate(name, 6, random.Random(seed))
                self.assertGreaterEqual(len(questions), 4, name)
                self.assertEqual(len({q["q"] for q in questions}), len(questions), name)
                for q in questions:
                    if q["type"] == "choix":
                        self.assertEqual(len(set(q["options"])), len(q["options"]), q["q"])
                        self.assertTrue(0 <= q["bonne"] < len(q["options"]))
                    else:
                        self.assertIsInstance(q["bonne"], int)

    def test_income_matches_the_rule(self):
        pattern = re.compile(r"Tu as (\d+) or pendant le combat\. Tu le (gagnes|perds)(?:, sans série en cours|, et c'est ta (\d+)(?:re|e) )")
        for seed in range(300):
            q = drills.revenu(random.Random(seed))
            gold, outcome, length = pattern.match(q["q"]).groups()
            gold, win, length = int(gold), outcome == "gagnes", int(length or 1)
            self.assertEqual(q["bonne"], 5 + drills.interest(gold) + win + drills.streak_bonus(length), q["q"])
            self.assertFalse(win and gold % 10 == 9, "cas limite : l'or de la victoire changerait de tranche")

    def test_round_kinds(self):
        for seed in range(200):
            q = drills.notation(random.Random(seed))
            stage, rnd = map(int, re.search(r"`(\d)-(\d)`", q["q"]).groups())
            if stage == 1:
                expected = 1 if rnd == 1 else 2
            else:
                expected = 1 if rnd == 4 else 2 if rnd == 7 else 0
            self.assertEqual(q["bonne"], expected, q["q"])

    def test_free_gold(self):
        for seed in range(300):
            q = drills.or_libre(random.Random(seed))
            gold = int(re.search(r"Tu as (\d+) or", q["q"]).group(1))
            if "sans perdre" in q["q"]:
                self.assertEqual(drills.interest(gold - q["bonne"]), drills.interest(gold))
                self.assertLess(drills.interest(gold - q["bonne"] - 1), drills.interest(gold))
            elif "manque" in q["q"]:
                self.assertEqual(drills.interest(gold + q["bonne"]), drills.interest(gold) + 1)
            else:
                self.assertEqual(q["bonne"], drills.interest(gold))


class CriteriaTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("joueur", password="un-mot-de-passe-long")

    def test_new_player_starts_at_phase_zero(self):
        phases, current = criteria.evaluate(criteria.Facts(self.user))
        self.assertEqual(current, 0)
        self.assertEqual(sum(p["met"] for p in phases), 0)
        self.assertEqual(sum(len(p["criteria"]) for p in phases), 24)

    def test_drill_criterion_needs_two_runs_in_a_row(self):
        DrillRun.objects.create(owner=self.user, drill="revenu", correct=10, total=10)
        self.assertFalse(crit(self.user, "p0-b")["done"])
        DrillRun.objects.create(owner=self.user, drill="revenu", correct=9, total=10)
        self.assertTrue(crit(self.user, "p0-b")["done"])
        DrillRun.objects.create(owner=self.user, drill="revenu", correct=6, total=10)      # la dernière série casse la suite
        self.assertFalse(crit(self.user, "p0-b")["done"])

    def test_tutorial_and_ten_games(self):
        for i in range(10):
            game(self.user, 5, days_ago=i, queue="normale")
        self.assertFalse(crit(self.user, "p0-a")["done"])
        Declaration.objects.create(owner=self.user, key="tutoriel")
        self.assertTrue(crit(self.user, "p0-a")["done"])

    def test_fifty_gold_four_games_out_of_five(self):
        for i, hit in enumerate([True, True, False, True, True]):
            game(self.user, 4, days_ago=i, hit_50=hit)
        self.assertTrue(crit(self.user, "p1-a")["done"])
        game(self.user, 6, hit_50=False)                 # la plus récente : il n'y a plus que 3 oui sur les 5 dernières
        self.assertFalse(crit(self.user, "p1-a")["done"])

    def test_gold_left_ignores_wins(self):
        for i in range(5):
            game(self.user, 3, days_ago=i + 1, gold_left=4)
        game(self.user, 1, gold_left=None)
        self.assertTrue(crit(self.user, "p1-b")["done"])
        game(self.user, 6, gold_left=31)
        self.assertFalse(crit(self.user, "p1-b")["done"])

    def test_average_and_rank(self):
        for i in range(20):
            game(self.user, 3 if i % 2 else 4, days_ago=i, tier="argent", division=1, lp=50)
        self.assertFalse(crit(self.user, "p1-d")["done"])               # bonne moyenne, mais pas encore Or
        game(self.user, 2, tier="or", division=4, lp=10)
        self.assertTrue(crit(self.user, "p1-d")["done"])
        self.assertFalse(crit(self.user, "p2-d")["done"])

    def test_reference_comp_without_guide(self):
        for i in range(5):
            game(self.user, 4, days_ago=i + 10, no_guide=True, comp="Pentakill")
        self.assertFalse(crit(self.user, "p1-c")["done"])               # pas de compo de référence : rien ne compte
        self.assertEqual(crit(self.user, "p1-c")["url"], reverse("my_comp"))
        RefComp.objects.create(owner=self.user, name="Pentakill", carrier="magique", fallback="Sorciers")
        self.assertFalse(crit(self.user, "p1-c")["done"])               # parties notées avant le choix, sans réponse
        for i, played in enumerate(["ref", "repli", "ref", "ref", "ref"]):
            game(self.user, 5, days_ago=i, no_guide=True, ref_played=played)
        self.assertTrue(crit(self.user, "p1-c")["done"])
        self.assertEqual(crit(self.user, "p1-c")["url"], reverse("game_new"))
        RefComp.objects.create(owner=self.user, name="Gardiens", carrier="physique", fallback="Duellistes")
        self.assertTrue(crit(self.user, "p1-c")["done"])                # changer de compo ne retire rien
        game(self.user, 3, ref_played="autre", no_guide=True)
        self.assertFalse(crit(self.user, "p1-c")["done"])
        game(self.user, 3, ref_played="ref", no_guide=False)
        self.assertFalse(crit(self.user, "p1-c")["done"])

    def test_pivot_and_causes(self):
        game(self.user, 3, pivot=True)
        self.assertTrue(crit(self.user, "p3-b")["done"])
        for i in range(10):
            game(self.user, 6, days_ago=i + 1, cause="eco")
        self.assertTrue(crit(self.user, "p3-c")["done"])
        self.assertFalse(crit(self.user, "p5-b")["done"])               # il manque le round de bascule
        game(self.user, 7, cause="inconnu")
        self.assertFalse(crit(self.user, "p3-c")["done"])


@override_settings(COACH_SOLO_USER="")
class PageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("joueur", password="un-mot-de-passe-long")
        self.client.force_login(self.user)

    def post_json(self, url, data):
        return self.client.post(url, json.dumps(data), content_type="application/json")

    def test_pages_answer(self):
        game(self.user, 6, cause="eco", tier="fer", division=2, lp=40, comp="Pentakill")
        game(self.user, 2, days_ago=1, comp="Pentakill")
        for name in ("home", "course", "drills", "games", "game_new", "progress", "cheatsheet", "my_comp"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        for lesson in content.lessons():
            self.assertEqual(self.client.get(reverse("lesson", args=[lesson["slug"]])).status_code, 200, lesson["slug"])
        for name in drills.DRILLS:
            self.assertEqual(self.client.get(reverse("drill", args=[name])).status_code, 200, name)
        self.assertEqual(self.client.get(reverse("lesson", args=["inconnue"])).status_code, 404)

    def test_cheatsheet_follows_the_player(self):
        page = self.client.get(reverse("cheatsheet"))
        self.assertEqual(page.context["phase"], 0)                       # rien de validé : la phase 0
        self.assertNotContains(page, "Fast 9")
        LessonProgress.objects.create(owner=self.user, lesson="plan-standard", best=100, tries=1, done_at=timezone.now())
        page = self.client.get(reverse("cheatsheet"))
        self.assertEqual(page.context["phase"], 1)                       # une leçon de la phase 1 validée : ses repères arrivent
        self.assertContains(page, "niveau 4")
        self.assertNotContains(page, "Fast 9")
        self.assertContains(self.client.get(reverse("cheatsheet") + "?phase=5"), "Fast 9")
        for odd in ("abc", "99", "-3"):
            self.assertEqual(self.client.get(reverse("cheatsheet") + "?phase=" + odd).status_code, 200)
        self.assertContains(self.client.get(reverse("course")), reverse("cheatsheet") + "?phase=1")

    def test_a_criterion_leads_to_where_it_is_worked(self):
        page = self.client.get(reverse("progress"))
        self.assertContains(page, 'href="%s"' % reverse("drill", args=["revenu"]))     # « combien d'or au prochain round »
        self.assertContains(page, 'href="%s"' % reverse("game_new"))
        self.assertEqual(crit(self.user, "p0-d")["url"], reverse("drill", args=["notation"]))
        self.assertEqual(crit(self.user, "p1-a")["url"], reverse("game_new"))

    def test_home_is_a_three_step_session(self):
        page = self.client.get(reverse("home"))
        steps = page.context["steps"]
        self.assertEqual([s["n"] for s in steps], [1, 2, 3])
        self.assertTrue(steps[0]["main"])                                # rien de fait aujourd'hui : la leçon d'abord
        self.assertEqual(steps[0]["url"], reverse("lesson", args=["partie"]))
        self.assertEqual((len(page.context["week"]), page.context["week_count"]), (7, 0))
        Game.objects.create(owner=self.user, placement=3, played_on=timezone.localdate())
        LessonProgress.objects.create(owner=self.user, lesson="partie", best=50, tries=1)
        page = self.client.get(reverse("home"))
        steps = page.context["steps"]
        self.assertTrue(steps[0]["today"] and steps[2]["today"])
        self.assertEqual([s["main"] for s in steps], [False, True, False])   # leçon et partie faites : reste l'entraînement
        self.assertEqual(page.context["week_count"], 1)
        self.assertContains(page, "fait aujourd")

    def test_hexagon_ring_fills_with_progress(self):
        from coaching.templatetags.coach import hex_ring
        self.assertNotIn("ring-fill", hex_ring(0, 4, "critères"))
        self.assertIn('stroke-dasharray="81 325"', hex_ring(1, 4, "critères"))
        full = hex_ring(4, 4, "critères")
        self.assertIn("ring-fill", full)
        self.assertNotIn("dasharray", full)
        self.assertIn('aria-label="4 sur 4 critères"', full)

    def test_course_counts_validated_lessons(self):
        LessonProgress.objects.create(owner=self.user, lesson="partie", best=100, tries=1, done_at=timezone.now())
        page = self.client.get(reverse("course"))
        self.assertEqual((page.context["done"], page.context["total"]), (1, len(content.lessons())))
        self.assertContains(page, "1 leçon validée sur")

    def test_static_files_carry_a_fingerprint(self):
        page = self.client.get(reverse("home")).content.decode()
        self.assertRegex(page, r'coaching/site\.css\?v=[0-9a-f]{10}"')
        self.assertRegex(page, r'coaching/site\.js\?v=[0-9a-f]{10}"')

    def test_everything_is_private(self):
        self.client.logout()
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
        self.assertEqual(self.client.get(reverse("health")).content, b"ok")

    def test_lesson_validation(self):
        slug = content.lessons()[0]["slug"]
        total = content.question_count(content.lesson(slug))
        url = reverse("lesson_done", args=[slug])
        self.assertEqual(self.post_json(url, {"correct": total, "total": total + 3}).status_code, 400)
        self.assertEqual(self.post_json(url, {"correct": total + 1, "total": total}).status_code, 400)
        low = self.post_json(url, {"correct": 1, "total": total}).json()
        self.assertFalse(low["passed"])
        self.assertIsNone(LessonProgress.objects.get(owner=self.user, lesson=slug).done_at)
        good = self.post_json(url, {"correct": total, "total": total}).json()
        self.assertTrue(good["passed"] and good["validated"])
        progress = LessonProgress.objects.get(owner=self.user, lesson=slug)
        self.assertEqual((progress.best, progress.tries), (100, 2))
        self.post_json(url, {"correct": 0, "total": total})                 # un mauvais essai ne retire pas la validation
        self.assertIsNotNone(LessonProgress.objects.get(owner=self.user, lesson=slug).done_at)

    def test_drill_run_is_recorded(self):
        url = reverse("drill_done", args=["revenu"])
        self.assertEqual(self.post_json(url, {"correct": 11, "total": 10}).status_code, 400)
        first = self.post_json(url, {"correct": 10, "total": 10, "seconds": 80}).json()
        self.assertEqual((first["passed"], first["streak"], first["mastered"]), (True, 1, False))
        second = self.post_json(url, {"correct": 9, "total": 10}).json()
        self.assertTrue(second["mastered"])
        self.assertEqual(self.post_json(reverse("drill_done", args=["inconnu"]), {"correct": 1, "total": 1}).status_code, 400)

    def test_noting_a_game(self):
        response = self.client.post(reverse("game_new"), {"placement": "6", "queue": "classee", "played_on": "2026-12-03",
                                                          "comp": "  Pentakill   reroll ", "gold_left": "22", "cause": "eco",
                                                          "cause_note": "relancé à 3-1", "tier": "fer", "division": "2", "lp": "35"})
        self.assertRedirects(response, reverse("home"))
        saved = Game.objects.get(owner=self.user)
        self.assertEqual((saved.placement, saved.comp, saved.gold_left, saved.rank_label), (6, "Pentakill reroll", 22, "Fer II · 35 LP"))
        self.assertIsNone(saved.hit_50)                                     # question d'une phase plus avancée : pas posée
        self.assertEqual(self.client.post(reverse("game_new"), {"queue": "classee", "played_on": "2026-12-03"}).status_code, 200)
        self.assertEqual(Game.objects.count(), 1)                           # sans place, rien n'est enregistré

    def test_noting_a_game_with_a_reference_comp(self):
        base = {"placement": "4", "queue": "classee", "played_on": "2026-12-03"}
        self.assertNotIn("ref_played", self.client.get(reverse("game_new")).context["form"].fields)
        RefComp.objects.create(owner=self.user, name="Pentakill", carrier="magique", fallback="Sorciers")
        self.assertContains(self.client.get(reverse("game_new")), "Mon repli : Sorciers")
        self.client.post(reverse("game_new"), {**base, "ref_played": "ref", "comp": "tapé par erreur"})
        self.client.post(reverse("game_new"), {**base, "ref_played": "repli"})
        self.client.post(reverse("game_new"), {**base, "ref_played": "autre", "comp": "Reroll Annie"})
        self.assertEqual(list(Game.objects.order_by("id").values_list("ref_played", "comp")),
                         [("ref", "Pentakill"), ("repli", "Sorciers"), ("autre", "Reroll Annie")])
        first = Game.objects.order_by("id").first()
        RefComp.objects.create(owner=self.user, name="Gardiens", carrier="physique", fallback="Duellistes")
        self.client.post(reverse("game_edit", args=[first.pk]), {**base, "placement": "2", "ref_played": "ref", "comp": "Pentakill"})
        first.refresh_from_db()
        self.assertEqual((first.placement, first.comp), (2, "Pentakill"))   # la partie garde la compo du jour

    def test_my_comp_page(self):
        url = reverse("my_comp")
        self.assertContains(self.client.get(url), "Choisis ta compo de référence")
        self.assertEqual(self.client.post(url, {"action": "choose", "name": "Pentakill", "carrier": "magique",
                                                "fallback": " pentakill "}).status_code, 200)   # le repli est une autre compo
        self.assertRedirects(self.client.post(url, {"action": "choose", "name": " Pentakill ", "carrier": "magique",
                                                    "fallback": "Sorciers"}), url)
        ref = RefComp.objects.get(owner=self.user)
        self.assertEqual((ref.name, ref.fallback), ("Pentakill", "Sorciers"))
        for i, cause in enumerate(["conteste", "conteste", "eco", "conteste"]):
            game(self.user, 6, days_ago=i, ref_played="ref", cause=cause, hit_50=i % 2 == 0, gold_left=12, no_guide=True)
        game(self.user, 2, ref_played="autre")                            # pas jouée avec la compo : hors des chiffres
        page = self.client.get(url)
        stats = page.context["stats"]
        self.assertEqual((stats["count"], stats["hit_50"]["percent"], stats["no_guide"]["percent"]), (4, 50, 100))
        self.assertEqual(stats["gold_left"]["average"], 12)
        self.assertTrue(stats["contested"])
        self.assertContains(page, "souvent contestée")
        self.assertFalse(page.context["check_due"])
        RefComp.objects.filter(pk=ref.pk).update(checked_at=timezone.now() - timedelta(days=15))
        self.assertContains(self.client.get(url), "Elle tient toujours")
        self.assertRedirects(self.client.post(url, {"action": "keep"}), url)
        self.assertFalse(self.client.get(url).context["check_due"])     # le délai repart
        self.client.post(url, {"action": "choose", "name": "Gardiens", "carrier": "physique", "fallback": "Duellistes"})
        page = self.client.get(url)
        self.assertEqual(page.context["ref"].name, "Gardiens")
        self.assertEqual([old.name for old in page.context["history"]], ["Pentakill"])   # l'ancien choix reste
        self.assertEqual(page.context["stats"]["count"], 0)              # les chiffres repartent du nouveau choix
        other = User.objects.create_user("autre", password="un-mot-de-passe-long")
        RefComp.objects.create(owner=other, name="Secret", carrier="physique", fallback="Autre secret")
        self.assertNotContains(self.client.get(url), "Secret")

    def test_winner_has_no_gold_left(self):
        self.client.post(reverse("game_new"), {"placement": "1", "queue": "classee", "played_on": "2026-12-03", "gold_left": "40"})
        self.assertIsNone(Game.objects.get(owner=self.user).gold_left)

    def test_games_belong_to_their_owner(self):
        other = User.objects.create_user("autre", password="un-mot-de-passe-long")
        theirs = game(other, 3)
        self.assertEqual(self.client.get(reverse("game_edit", args=[theirs.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("game_delete", args=[theirs.pk])).status_code, 404)
        self.assertTrue(Game.objects.filter(pk=theirs.pk).exists())

    def test_tutorial_declaration(self):
        self.client.post(reverse("declare", args=["tutoriel"]))
        self.assertTrue(Declaration.objects.filter(owner=self.user, key="tutoriel").exists())
        self.client.post(reverse("declare", args=["tutoriel"]), {"undo": "1"})
        self.assertFalse(Declaration.objects.filter(owner=self.user).exists())
        self.assertEqual(self.client.post(reverse("declare", args=["autre"])).status_code, 404)


@override_settings(COACH_SIGNUP_OPEN=True, COACH_SOLO_USER="")
class AccountTests(TestCase):
    """Les comptes : inscription, mot de passe, suppression. Un compte ne voit que ses données."""

    PASSWORD = "un-mot-de-passe-long"

    def setUp(self):
        cache.clear()

    def signup(self, name, password=None, **extra):
        password = password or self.PASSWORD
        return self.client.post(reverse("signup"), {"username": name, "password1": password, "password2": password, **extra})

    def test_signup_creates_an_ordinary_account_and_logs_in(self):
        self.assertContains(self.client.get(reverse("login")), reverse("signup"))
        self.assertRedirects(self.signup("nouvelle"), reverse("home"))
        user = User.objects.get(username="nouvelle")
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertEqual(self.client.get(reverse("progress")).status_code, 200)       # connectée d'emblée
        self.assertRedirects(self.client.get(reverse("signup")), reverse("home"))     # déjà connectée : rien à créer

    def test_signup_refuses_what_it_should(self):
        User.objects.create_user("Prise", password=self.PASSWORD)
        for name, password, extra in (
            ("prise", None, {}),                         # même nom, à la casse près
            ("courte", "abc", {}),                       # mot de passe trop court
            ("banal", "password123", {}),                # mot de passe trop répandu
            ("x" * 31, None, {}),                        # nom trop long
            ("robot", None, {"site": "http://spam"}),    # piège à robots rempli
        ):
            self.assertEqual(self.signup(name, password, **extra).status_code, 200, name)
        self.assertEqual(User.objects.count(), 1)

    def test_signup_is_limited_per_address(self):
        for i in range(5):
            self.assertEqual(self.signup("joueur%d" % i).status_code, 302)
            self.client.logout()
        self.assertContains(self.signup("de-trop"), "Trop de comptes")
        self.assertFalse(User.objects.filter(username="de-trop").exists())

    @override_settings(COACH_SIGNUP_OPEN=False)
    def test_signup_can_be_closed(self):
        self.assertEqual(self.client.get(reverse("signup")).status_code, 404)
        self.assertEqual(self.signup("personne").status_code, 404)
        self.assertNotContains(self.client.get(reverse("login")), reverse("signup"))

    def test_password_change_keeps_the_session(self):
        self.signup("nouvelle")
        url = reverse("account")
        wrong = self.client.post(url, {"action": "password", "old_password": "faux", "new_password1": "encore-un-autre-long", "new_password2": "encore-un-autre-long"})
        self.assertEqual(wrong.status_code, 200)
        done = self.client.post(url, {"action": "password", "old_password": self.PASSWORD, "new_password1": "encore-un-autre-long", "new_password2": "encore-un-autre-long"})
        self.assertRedirects(done, url)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertTrue(User.objects.get(username="nouvelle").check_password("encore-un-autre-long"))

    def test_deleting_an_account_takes_its_data_and_nothing_else(self):
        other = User.objects.create_user("voisin", password=self.PASSWORD)
        game(other, 3)
        self.signup("nouvelle")
        user = User.objects.get(username="nouvelle")
        game(user, 5)
        LessonProgress.objects.create(owner=user, lesson="partie", best=100, tries=1)
        url = reverse("account")
        self.assertEqual(self.client.post(url, {"action": "delete", "password": "faux"}).status_code, 200)
        self.assertTrue(User.objects.filter(username="nouvelle").exists())
        self.assertRedirects(self.client.post(url, {"action": "delete", "password": self.PASSWORD}), reverse("login"))
        self.assertFalse(User.objects.filter(username="nouvelle").exists())
        self.assertEqual(Game.objects.count(), 1)                                      # celle du voisin
        self.assertEqual(LessonProgress.objects.count(), 0)
        self.assertRedirects(self.client.get(reverse("home")), reverse("login") + "?next=/")

    @override_settings(COACH_SOLO_USER="moi", COACH_SIGNUP_OPEN=False)
    def test_solo_install_has_no_account_page(self):
        self.assertEqual(self.client.get(reverse("account")).status_code, 404)
        self.assertEqual(self.client.get(reverse("signup")).status_code, 404)

    @override_settings(STRICT=True)
    def test_visitor_address_comes_from_the_proxy(self):
        from coaching.views import client_ip
        request = self.client.get(reverse("health"), HTTP_X_FORWARDED_FOR="1.2.3.4, 203.0.113.9").wsgi_request
        self.assertEqual(client_ip(request), "203.0.113.9")                          # la dernière : celle que le proxy a vue


class SoloTests(TestCase):
    @override_settings(COACH_SOLO_USER="moi")
    def test_private_install_logs_in_without_password(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        user = User.objects.get(username="moi")
        self.assertFalse(user.has_usable_password())
        self.assertContains(response, "Phase 0")

    @override_settings(COACH_SOLO_USER="moi")
    def test_health_check_opens_no_session(self):
        for _ in range(3):
            self.assertEqual(self.client.get(reverse("health")).status_code, 200)
        self.assertEqual(Session.objects.count(), 0)
