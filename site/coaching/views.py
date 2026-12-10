import json
from collections import Counter
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import connection
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import content, criteria, drills
from .forms import DeleteAccountForm, GameForm, RefCompForm, SignupForm
from .models import TIERS, Declaration, DrillRun, Game, LessonProgress

DECLARABLE = {"tutoriel"}


@login_not_required
def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return HttpResponse("ok", content_type="text/plain")


def body_json(request):
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def as_int(value, low, high):
    return value if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high else None


# ------------------------------------------------------------------ comptes

def client_ip(request):
    """L'adresse du visiteur, pour limiter les essais.

    Derrière le reverse proxy (modes lan et production), c'est la dernière adresse de X-Forwarded-For : celle que le
    proxy a vue lui-même, la seule qu'un visiteur ne peut pas inventer.
    """
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if settings.STRICT and forwarded:
        return forwarded.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR", "")


class ThrottledLoginForm(AuthenticationForm):
    MAX_FAILURES, WINDOW = 10, 900

    def clean(self):
        key = "login:%s:%s" % (client_ip(self.request), (self.data.get("username") or "").lower()[:150])
        if cache.get(key, 0) >= self.MAX_FAILURES:
            raise ValidationError("Trop d'essais. Réessaie dans quelques minutes.")
        try:
            result = super().clean()
        except ValidationError:
            cache.set(key, cache.get(key, 0) + 1, self.WINDOW)
            raise
        cache.delete(key)
        return result


class CoachLoginView(LoginView):
    form_class = ThrottledLoginForm
    redirect_authenticated_user = True


@login_not_required
def signup(request):
    """Créer son compte, quand l'installation l'autorise (COACH_SIGNUP). Un compte ne voit que ses propres données."""
    if not settings.COACH_SIGNUP_OPEN:
        raise Http404
    if request.user.is_authenticated:
        return redirect("home")
    form = SignupForm(request.POST or None)
    if request.method == "POST":
        key = "signup:%s" % client_ip(request)
        if cache.get(key, 0) >= settings.COACH_SIGNUP_PER_DAY:
            form.add_error(None, "Trop de comptes créés depuis cette adresse aujourd'hui. Réessaie demain.")
        elif form.is_valid():
            user = form.save()
            cache.set(key, cache.get(key, 0) + 1, 86400)
            login(request, user)
            messages.success(request, "Bienvenue, %s. Ton compte est créé : commence par la première leçon." % user.get_username())
            return redirect("home")
    return render(request, "registration/signup.html", {"form": form})


def account(request):
    """Mon compte : changer de mot de passe, ou supprimer le compte et tout ce qu'il a noté."""
    if settings.COACH_SOLO_USER:
        raise Http404                                   # installation sans mot de passe : rien à gérer ici
    user = request.user
    action = request.POST.get("action") if request.method == "POST" else ""
    password_form = PasswordChangeForm(user, request.POST if action == "password" else None)
    delete_form = DeleteAccountForm(user, request.POST if action == "delete" else None)
    if action == "password" and password_form.is_valid():
        password_form.save()
        update_session_auth_hash(request, user)         # la session en cours reste ouverte
        messages.success(request, "Mot de passe changé.")
        return redirect("account")
    if action == "delete" and delete_form.is_valid():
        logout(request)
        user.delete()                                   # emporte ses leçons, ses séries, ses parties et ses déclarations
        messages.success(request, "Ton compte et tout ce que tu avais noté sont supprimés.")
        return redirect("login")
    return render(request, "coaching/account.html", {
        "password_form": password_form, "delete_form": delete_form,
        "lessons_done": user.lessons.exclude(done_at=None).count(), "runs": user.drill_runs.count(),
        "games_count": user.games.count(),
    })


# ------------------------------------------------------------------ ce que le site sait du joueur

def game_stats(games):
    """Les chiffres d'un lot de parties (les plus récentes d'abord)."""
    if not games:
        return None
    n = len(games)
    return {
        "count": n,
        "average": sum(g.placement for g in games) / n,
        "top4": round(100 * sum(1 for g in games if g.top4) / n),
        "wins": sum(1 for g in games if g.placement == 1),
        "low": round(100 * sum(1 for g in games if g.placement >= 7) / n),
        "places": [sum(1 for g in games if g.placement == p) for p in range(1, 9)],
    }


def player_state(user):
    facts = criteria.Facts(user)
    phases, current = criteria.evaluate(facts)
    return facts, phases, current


def next_lesson(phases, current):
    """La première leçon non validée, dans l'ordre du parcours, sans dépasser la phase en cours."""
    for phase in phases:
        if phase["id"] > current:
            break
        for lesson in phase["lessons"]:
            if not lesson["done"]:
                return lesson
    return None


def drill_cards(facts):
    cards = []
    for name, drill in drills.DRILLS.items():
        runs = facts.runs.get(name, [])
        cards.append({"name": name, "titre": drill["titre"], "desc": drill["desc"], "lesson": content.lesson(drill["lecon"]),
                      "lesson_done": facts.lesson_done(drill["lecon"]), "streak": facts.drill_streak(name),
                      "mastered": facts.drill_mastered(name), "last": runs[0] if runs else None, "runs": len(runs)})
    return cards


# ------------------------------------------------------------------ aujourd'hui

DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def week_strip(facts, today):
    """La semaine en cours, du lundi au dimanche : un jour compte dès qu'une leçon, une série ou une partie y est notée."""
    monday = today - timedelta(days=today.weekday())
    active = facts.active_days
    return [{"label": name[0].upper(), "name": name, "active": monday + timedelta(days=i) in active,
             "today": monday + timedelta(days=i) == today, "future": monday + timedelta(days=i) > today}
            for i, name in enumerate(DAYS)]


def routine(facts, lesson, cards, today):
    """La séance du jour en trois temps : apprendre, répéter, jouer. Le premier temps pas encore fait est mis en avant."""
    steps = []
    if lesson:
        steps.append({"kind": "Apprendre · %d min" % lesson["minutes"], "title": lesson["titre"], "text": lesson["but"],
                      "url": reverse("lesson", args=[lesson["slug"]]),
                      "cta": "Commencer la leçon" if lesson["best"] is None else "Reprendre la leçon",
                      "today": today in facts.lesson_days})
    else:
        steps.append({"kind": "Apprendre", "title": "Les leçons de ta phase sont validées",
                      "text": "Tu peux en relire une, ou prendre de l'avance sur la phase suivante.",
                      "url": reverse("course"), "cta": "Ouvrir le parcours", "closed": True})
    drill = (next((c for c in cards if c["lesson_done"] and not c["mastered"]), None)
             or next((c for c in cards if not c["mastered"]), None))
    if drill:
        left = settings.COACH_DRILL_RUNS - min(drill["streak"], settings.COACH_DRILL_RUNS)
        steps.append({"kind": "Répéter · 2 min", "title": drill["titre"],
                      "text": "Dix questions. Encore %d série%s réussie%s d'affilée et c'est acquis." % (left, "s" * (left > 1), "s" * (left > 1)),
                      "url": reverse("drill", args=[drill["name"]]), "cta": "Lancer", "today": today in facts.drill_days})
    else:
        steps.append({"kind": "Répéter", "title": "Tous tes entraînements sont acquis",
                      "text": "Une série de temps en temps garde les réflexes.",
                      "url": reverse("drills"), "cta": "Voir", "closed": True})
    steps.append({"kind": "Jouer · puis 30 secondes de bilan", "title": "Joue, puis note ta partie",
                  "text": "Ta place, ta compo, quelques questions. C'est ce bilan qui valide tes critères.",
                  "url": reverse("game_new"), "cta": "Noter", "today": today in facts.game_days})
    main = next((i for i, step in enumerate(steps) if not step.get("today") and not step.get("closed")), None)
    for i, step in enumerate(steps):
        step.update(n=i + 1, main=i == main)
    return steps


def home(request):
    facts, phases, current = player_state(request.user)
    phase = next(p for p in phases if p["id"] == current)
    today = timezone.localdate()
    week = week_strip(facts, today)
    return render(request, "coaching/home.html", {
        "phase": phase, "phases": phases, "steps": routine(facts, next_lesson(phases, current), drill_cards(facts), today),
        "week": week, "week_count": sum(1 for day in week if day["active"]),
        "recent": facts.games[:10], "stats": game_stats(facts.ranked[:20]), "games_count": len(facts.games),
        "rank": facts.rank_game, "tutorial_done": "tutoriel" in facts.declared,
    })


# ------------------------------------------------------------------ parcours

def course(request):
    facts, phases, current = player_state(request.user)
    for phase in phases:
        phase["lessons_done"] = sum(1 for lesson in phase["lessons"] if lesson["done"])
    done, total = sum(p["lessons_done"] for p in phases), sum(len(p["lessons"]) for p in phases)
    return render(request, "coaching/course.html", {"phases": phases, "current": current, "next": next_lesson(phases, current),
                                                    "done": done, "total": total, "percent": round(100 * done / total) if total else 0})


def lesson_detail(request, slug):
    lesson = content.lesson(slug)
    if not lesson:
        raise Http404
    progress = LessonProgress.objects.filter(owner=request.user, lesson=slug).first()
    following = content.following(slug)
    payload = {
        "steps": content.player_steps(lesson),
        "done_url": reverse("lesson_done", args=[slug]),
        "next_url": reverse("lesson", args=[following["slug"]]) if following else reverse("course"),
        "next_label": "Leçon suivante : " + following["titre"] if following else "Retour au parcours",
        "back_url": reverse("course"),
        "pass_score": settings.COACH_PASS_SCORE,
        "kind": "lesson",
    }
    return render(request, "coaching/lesson.html", {"lesson": lesson, "progress": progress, "payload": payload,
                                                    "texts": [s for s in payload["steps"] if s["type"] == "texte"]})


@require_POST
def lesson_done(request, slug):
    lesson = content.lesson(slug)
    data = body_json(request)
    if not lesson or data is None:
        return HttpResponseBadRequest("demande illisible")
    total = content.question_count(lesson)
    correct = as_int(data.get("correct"), 0, total)
    if correct is None or data.get("total") != total:
        return HttpResponseBadRequest("score incohérent")
    percent = round(100 * correct / total)
    progress, _ = LessonProgress.objects.get_or_create(owner=request.user, lesson=slug)
    progress.tries += 1
    progress.best = max(progress.best, percent)
    passed = percent >= settings.COACH_PASS_SCORE
    if passed and not progress.done_at:
        progress.done_at = timezone.now()
    progress.save()
    return JsonResponse({"percent": percent, "passed": passed, "best": progress.best, "validated": bool(progress.done_at)})


# ------------------------------------------------------------------ antisèche

def cheatsheet(request):
    """Les repères à garder sous les yeux pendant la partie, limités aux phases que le joueur a commencées."""
    _, phases, current = player_state(request.user)
    learned = max([current] + [p["id"] for p in phases if any(lesson["done"] for lesson in p["lessons"])])
    try:
        phase = min(max(int(request.GET.get("phase", learned)), 0), len(phases) - 1)
    except ValueError:
        phase = learned
    return render(request, "coaching/cheatsheet.html", {"sheet": content.cheatsheet(phase), "phase": phase,
                                                        "learned": learned, "phases": phases})


# ------------------------------------------------------------------ entraînement

def drill_list(request):
    facts = criteria.Facts(request.user)
    return render(request, "coaching/drills.html", {"cards": drill_cards(facts), "need": settings.COACH_DRILL_RUNS,
                                                    "score": settings.COACH_DRILL_SCORE})


def drill_detail(request, name):
    drill = drills.DRILLS.get(name)
    if not drill:
        raise Http404
    questions = [content.question_payload(q) for q in drills.generate(name, drills.RUN_LENGTH)]
    payload = {
        "steps": questions,
        "done_url": reverse("drill_done", args=[name]),
        "next_url": reverse("drill", args=[name]),
        "next_label": "Refaire une série",
        "back_url": reverse("drills"),
        "pass_score": settings.COACH_DRILL_SCORE,
        "kind": "drill",
    }
    return render(request, "coaching/drill.html", {"drill": drill, "name": name, "payload": payload,
                                                   "lesson": content.lesson(drill["lecon"])})


@require_POST
def drill_done(request, name):
    data = body_json(request)
    if name not in drills.DRILLS or data is None:
        return HttpResponseBadRequest("demande illisible")
    total = as_int(data.get("total"), 1, drills.RUN_LENGTH)
    correct = as_int(data.get("correct"), 0, total or 0)
    if total is None or correct is None:
        return HttpResponseBadRequest("score incohérent")
    run = DrillRun.objects.create(owner=request.user, drill=name, correct=correct, total=total,
                                  seconds=as_int(data.get("seconds"), 0, 36000))
    facts = criteria.Facts(request.user)
    return JsonResponse({"percent": run.percent, "passed": run.percent >= settings.COACH_DRILL_SCORE,
                         "streak": facts.drill_streak(name), "need": settings.COACH_DRILL_RUNS,
                         "mastered": facts.drill_mastered(name)})


# ------------------------------------------------------------------ parties

def game_list(request):
    games = list(request.user.games.all())
    ranked = [g for g in games if g.queue == "classee"]
    page = Paginator(games, 50).get_page(request.GET.get("page"))
    comps = Counter(g.comp for g in games if g.comp)
    by_comp = []
    for comp, count in comps.most_common(8):
        mine = [g for g in games if g.comp == comp]
        by_comp.append({"comp": comp, "count": count, "average": sum(g.placement for g in mine) / count,
                        "top4": round(100 * sum(1 for g in mine if g.top4) / count)})
    causes = Counter(g.get_cause_display() for g in games if g.has_cause and not g.top4)
    return render(request, "coaching/games.html", {
        "page": page, "count": len(games), "last20": game_stats(ranked[:20]), "all_ranked": game_stats(ranked),
        "by_comp": by_comp, "causes": causes.most_common(5),
    })


def game_form(request, pk=None):
    game = get_object_or_404(Game, pk=pk, owner=request.user) if pk else None
    facts, _, current = player_state(request.user)
    initial = {}
    if not game and facts.games:
        last = facts.games[0]
        initial = {"queue": last.queue, "patch": last.patch}
        ranked = facts.rank_game
        if ranked:
            initial.update(tier=ranked.tier, division=ranked.division)
    form = GameForm(request.POST or None, instance=game, initial=initial, phase=current, ref_comp=facts.ref_comp)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        saved.owner = request.user
        saved.save()
        messages.success(request, "Partie modifiée." if game else "Partie notée : %s place." % ("1re" if saved.placement == 1 else "%de" % saved.placement))
        return redirect("games" if game else "home")
    comps = sorted({g.comp for g in facts.games if g.comp})
    return render(request, "coaching/game_form.html", {"form": form, "game": game, "comps": comps, "phase": current,
                                                       "ref_comp": facts.ref_comp})


@require_POST
def game_delete(request, pk):
    get_object_or_404(Game, pk=pk, owner=request.user).delete()
    messages.success(request, "Partie supprimée.")
    return redirect("games")


# ------------------------------------------------------------------ ma compo de référence

REF_TARGET_GAMES = 20       # le repère : une vingtaine de parties pour connaître une compo
REF_CHECK_DAYS = 14         # un patch toutes les deux semaines : la compo se revérifie
REF_CONTEST_ALERT = (3, 10) # « compo contestée » cause de 3 des 10 dernières parties jouées avec elle


def share(games, field, wanted=bool):
    """La part des parties où la réponse convient, parmi celles où la question a une réponse (None sans réponse)."""
    answered = [g for g in games if getattr(g, field) is not None]
    if not answered:
        return None
    return {"percent": round(100 * sum(1 for g in answered if wanted(getattr(g, field))) / len(answered)), "count": len(answered)}


def ref_comp_stats(ref, games, phase):
    """La routine sur les parties jouées avec la compo de référence depuis qu'elle est choisie (les plus récentes d'abord)."""
    mine = [g for g in games if g.ref_played == "ref" and g.created_at >= ref.chosen_at]
    dead = [g.gold_left for g in mine if g.gold_left is not None and g.placement > 1]
    contested = sum(1 for g in mine[:REF_CONTEST_ALERT[1]] if g.cause == "conteste")
    return {
        "count": len(mine), "target": REF_TARGET_GAMES,
        "results": game_stats(mine),
        "hit_50": share(mine, "hit_50"),
        "no_guide": share(mine, "no_guide"),
        "gold_left": {"average": sum(dead) / len(dead), "count": len(dead)} if dead else None,
        "level_45": share(mine, "level_45", lambda v: v >= 8) if phase >= 2 else None,
        "contested": contested >= REF_CONTEST_ALERT[0],
    }


def my_comp(request):
    """Ma compo : la compo de référence, son repli, et la routine mesurée sur les parties jouées avec elle."""
    facts, _, current = player_state(request.user)
    ref = facts.ref_comp
    action = request.POST.get("action") if request.method == "POST" else ""
    if action == "keep" and ref:                            # « elle tient toujours » : le délai repart
        ref.checked_at = timezone.now()
        ref.save(update_fields=["checked_at"])
        messages.success(request, "Noté. Le site te reposera la question dans %d jours." % REF_CHECK_DAYS)
        return redirect("my_comp")
    form = RefCompForm(request.POST if action == "choose" else None,
                       initial={"carrier": ref.carrier} if ref else None)
    if action == "choose" and form.is_valid():
        chosen = form.save(commit=False)
        chosen.owner = request.user                         # un nouveau choix : l'ancien reste, avec sa date
        chosen.save()
        messages.success(request, "Ta compo de référence : %s. Ton repli : %s." % (chosen.name, chosen.fallback))
        return redirect("my_comp")
    due = bool(ref) and timezone.now() >= ref.checked_at + timedelta(days=REF_CHECK_DAYS)
    return render(request, "coaching/my_comp.html", {
        "ref": ref, "form": form, "changing": action == "choose" or request.GET.get("changer") == "1",
        "stats": ref_comp_stats(ref, facts.games, current) if ref else None, "check_due": due, "phase": current,
        "history": list(request.user.ref_comps.all()[1:]), "contest_alert": REF_CONTEST_ALERT, "check_days": REF_CHECK_DAYS,
    })


# ------------------------------------------------------------------ progression

def progress(request):
    facts, phases, current = player_state(request.user)
    tier = facts.tier
    ladder = [{"key": key, "label": label, "on": key == tier, "goal": key == "master"} for key, label in TIERS]
    return render(request, "coaching/progress.html", {
        "phases": phases, "current": current, "ladder": ladder, "rank": facts.rank_game,
        "met": sum(p["met"] for p in phases), "total": sum(len(p["criteria"]) for p in phases),
        "tutorial_done": "tutoriel" in facts.declared,
    })


@require_POST
def declare(request, key):
    if key not in DECLARABLE:
        raise Http404
    if request.POST.get("undo"):
        Declaration.objects.filter(owner=request.user, key=key).delete()
    else:
        Declaration.objects.get_or_create(owner=request.user, key=key)
    target = request.POST.get("next", "")
    return redirect(target if target in (reverse("home"), reverse("progress")) else "progress")
