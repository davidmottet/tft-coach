"""Le parcours : phases et leçons, écrites en YAML dans coaching/content/phase*.yaml.

Une leçon est une suite d'étapes. Chaque étape est un dictionnaire à une seule clé :
  texte     du Markdown minimal
  choix     q, options, bonne (indice), pourquoi
  nombre    q, bonne (entier), unite, pourquoi
  associer  q, paires [[gauche, droite], ...]
  exercice  gen (nom d'un générateur de drills.py), n, consigne
Le contenu est lu une fois, vérifié, et gardé en mémoire : une erreur d'écriture arrête le démarrage.

L'antisèche (content/antiseche.yaml) est à part : des lignes courtes rangées par stage, chacune avec sa phase.
"""
import functools
import random
import re
from pathlib import Path

import yaml

from . import drills, text

DIR = Path(__file__).resolve().parent / "content"
STEP_TYPES = ("texte", "choix", "nombre", "associer", "exercice")


class ContentError(Exception):
    pass


def _step(raw, where):
    if not isinstance(raw, dict) or len(raw) != 1:
        raise ContentError("%s : une étape est un dictionnaire à une seule clé." % where)
    kind, body = next(iter(raw.items()))
    if kind not in STEP_TYPES:
        raise ContentError("%s : type d'étape inconnu « %s »." % (where, kind))
    if kind == "texte":
        if not isinstance(body, str) or not body.strip():
            raise ContentError("%s : texte vide." % where)
        return {"type": "texte", "md": body}
    if not isinstance(body, dict):
        raise ContentError("%s : « %s » attend des champs." % (where, kind))
    if kind == "choix":
        options = body.get("options") or []
        if len(options) < 2 or not isinstance(body.get("bonne"), int) or not 0 <= body["bonne"] < len(options):
            raise ContentError("%s : choix sans options valides ou sans bonne réponse." % where)
        return {"type": "choix", "q": body["q"], "options": [str(o) for o in options], "bonne": body["bonne"],
                "pourquoi": body.get("pourquoi", "")}
    if kind == "nombre":
        if not isinstance(body.get("bonne"), int):
            raise ContentError("%s : nombre sans bonne réponse entière." % where)
        return {"type": "nombre", "q": body["q"], "bonne": body["bonne"], "unite": body.get("unite", ""),
                "pourquoi": body.get("pourquoi", "")}
    if kind == "associer":
        pairs = body.get("paires") or []
        if len(pairs) < 2 or any(len(p) != 2 for p in pairs):
            raise ContentError("%s : associer attend au moins deux paires." % where)
        return {"type": "associer", "q": body["q"], "paires": [[str(a), str(b)] for a, b in pairs]}
    if body.get("gen") not in drills.DRILLS:
        raise ContentError("%s : générateur inconnu « %s »." % (where, body.get("gen")))
    return {"type": "exercice", "gen": body["gen"], "n": int(body.get("n", 5)), "consigne": body.get("consigne", "")}


@functools.lru_cache(maxsize=1)
def load():
    phases, seen = [], set()
    for path in sorted(DIR.glob("phase*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        phase = {"id": int(raw["phase"]), "titre": raw["titre"], "sous_titre": raw.get("sous_titre", ""),
                 "resume": raw.get("resume", ""), "a_venir": list(raw.get("a_venir") or []), "lecons": []}
        for item in raw.get("lecons") or []:
            slug = item["slug"]
            where = "%s, leçon %s" % (path.name, slug)
            if slug in seen:
                raise ContentError("%s : slug déjà utilisé." % where)
            seen.add(slug)
            steps = [_step(s, "%s, étape %d" % (where, i + 1)) for i, s in enumerate(item.get("etapes") or [])]
            if not any(s["type"] != "texte" for s in steps):
                raise ContentError("%s : une leçon a au moins une question." % where)
            phase["lecons"].append({"slug": slug, "titre": item["titre"], "minutes": int(item.get("minutes", 5)),
                                    "but": item.get("but", ""), "critere": item.get("critere", ""),
                                    "phase": phase["id"], "etapes": steps})
        phases.append(phase)
    phases.sort(key=lambda p: p["id"])
    _cheatsheet()
    return phases


def phases():
    return load()


def lessons():
    return [lesson for phase in load() for lesson in phase["lecons"]]


def lesson(slug):
    return next((item for item in lessons() if item["slug"] == slug), None)


def following(slug):
    """La leçon suivante dans le parcours, ou None après la dernière."""
    flat = lessons()
    index = next((i for i, item in enumerate(flat) if item["slug"] == slug), None)
    return flat[index + 1] if index is not None and index + 1 < len(flat) else None


@functools.lru_cache(maxsize=1)
def _cheatsheet():
    """L'antisèche (content/antiseche.yaml), lue une fois et vérifiée : chaque ligne porte la phase où elle s'apprend."""
    raw = yaml.safe_load((DIR / "antiseche.yaml").read_text(encoding="utf-8"))

    def line(item, where, with_title=False):
        if not isinstance(item, dict) or item.get("phase") not in range(6):
            raise ContentError("%s : il faut une phase de 0 à 5." % where)
        if not isinstance(item.get("texte"), str) or not item["texte"].strip():
            raise ContentError("%s : texte vide." % where)
        when = item.get("quand", "")
        if when and not re.fullmatch(r"\d-\d", str(when)):
            raise ContentError("%s : « quand » attend un round, comme 2-1." % where)
        out = {"phase": item["phase"], "quand": str(when), "html": text.inline(item["texte"])}
        if with_title:
            if not item.get("titre"):
                raise ContentError("%s : titre manquant." % where)
            out["titre"] = item["titre"]
        return out

    always = [line(item, "antisèche, toujours, ligne %d" % (i + 1), True) for i, item in enumerate(raw.get("toujours") or [])]
    stages = []
    for stage in raw.get("stages") or []:
        where = "antisèche, stage %s" % stage.get("id")
        stages.append({"id": int(stage["id"]), "titre": stage["titre"], "court": str(stage["court"]), "cap": stage.get("cap", ""),
                       "lignes": [line(item, "%s, ligne %d" % (where, i + 1)) for i, item in enumerate(stage.get("lignes") or [])]})
    if [s["id"] for s in stages] != [1, 2, 3, 4, 5, 6]:
        raise ContentError("antisèche : il faut les stages 1 à 6, dans l'ordre.")
    return {"toujours": always, "stages": stages}


def cheatsheet(phase):
    """L'antisèche d'un joueur arrivé à cette phase : les lignes de cette phase et des précédentes."""
    full = _cheatsheet()
    keep = lambda lines: [item for item in lines if item["phase"] <= phase]
    return {"toujours": keep(full["toujours"]), "stages": [{**s, "lignes": keep(s["lignes"])} for s in full["stages"]]}


def question_payload(q):
    """Une question prête pour le lecteur de leçon (textes déjà en HTML)."""
    out = {"type": q["type"], "q": text.inline(q["q"])}
    if q["type"] == "choix":
        out.update(options=[text.inline(o) for o in q["options"]], bonne=q["bonne"], why=text.inline(q.get("pourquoi", "")))
    elif q["type"] == "nombre":
        out.update(bonne=q["bonne"], unite=text.typo(q.get("unite", "")), why=text.inline(q.get("pourquoi", "")))
    if q.get("aide"):
        out["aide"] = text.block(q["aide"])
    return out


def player_steps(item, rng=None):
    """Les étapes d'une leçon pour le navigateur. Les exercices sont tirés au sort à chaque ouverture."""
    rng = rng or random.Random()
    out = []
    for step in item["etapes"]:
        if step["type"] == "texte":
            out.append({"type": "texte", "html": text.block(step["md"])})
        elif step["type"] == "associer":
            left = [a for a, _ in step["paires"]]
            right = [b for _, b in step["paires"]]
            shuffled = right[:]
            while len(right) > 1 and shuffled == right:
                rng.shuffle(shuffled)
            out.append({"type": "associer", "q": text.inline(step["q"]), "left": [text.inline(a) for a in left],
                        "right": [text.inline(b) for b in shuffled], "answer": [shuffled.index(b) for b in right]})
        elif step["type"] == "exercice":
            if step["consigne"]:
                out.append({"type": "texte", "html": text.block("**À toi.** " + step["consigne"])})
            out.extend(question_payload(q) for q in drills.generate(step["gen"], step["n"], rng))
        else:
            out.append(question_payload(step))
    return out


def question_count(item):
    return sum(step["n"] if step["type"] == "exercice" else 1 for step in item["etapes"] if step["type"] != "texte")
