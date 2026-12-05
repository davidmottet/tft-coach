"""Exercices tirés au sort sur les bases chiffrées du jeu.

Chaque générateur reçoit un random.Random et rend une question au format du contenu :
  {"type": "choix", "q", "options", "bonne", "pourquoi"} ou {"type": "nombre", "q", "bonne", "unite", "pourquoi"}.
Les règles viennent du carnet « Cap Master TFT » (tables du set 18 et de la version de test du set 19).
"""
import random

from .text import ordinal

ROUND_KINDS = ["Un combat contre un joueur", "Un carrousel", "Des monstres"]

COMPONENTS = [   # nom, ce qu'il donne, à qui il va
    ("Épée à deux mains", "Dégâts d'attaque", "Porteur physique"),
    ("Arc courbe", "Vitesse d'attaque", "Porteur physique"),
    ("Bâton trop grand", "Puissance", "Porteur magique"),
    ("Larme de la déesse", "Mana", "Porteur magique"),
    ("Cotte de mailles", "Armure", "Tank"),
    ("Manteau négatron", "Résistance magique", "Tank"),
    ("Ceinture du géant", "PV", "Tank"),
    ("Gants d'entraînement", "Chances de critique", "Porteur physique"),
]
HOLDERS = ["Porteur physique", "Porteur magique", "Tank"]

SHOP_ODDS = {   # niveau : chance en % par case, pour un champion à 1, 2, 3, 4, 5 or
    5: (45, 33, 20, 2, 0),
    6: (30, 40, 25, 5, 0),
    7: (16, 30, 43, 10, 1),
    8: (15, 20, 32, 30, 3),
    9: (10, 17, 25, 33, 15),
}
SHOP_TABLE = "\n".join(
    ["| Niveau | 1 or | 2 or | 3 or | 4 or | 5 or |", "|---|---|---|---|---|---|"]
    + ["| %d | %s |" % (level, " | ".join("%d %%" % v if v else "·" for v in row)) for level, row in SHOP_ODDS.items()])

TEMPO = [("2-1", 4), ("2-5", 5), ("3-2", 6), ("4-1", 7), ("4-5", 8)]   # plan standard : niveau atteint au plus tard


def streak_bonus(length):
    return 3 if length >= 6 else 2 if length == 5 else 1 if length >= 3 else 0


def interest(gold):
    return min(gold // 10, 5)


def _choix(q, options, right, why="", aide=""):
    return {"type": "choix", "q": q, "options": list(options), "bonne": list(options).index(right), "pourquoi": why, "aide": aide}


def _nombre(q, right, unite="", why="", aide=""):
    return {"type": "nombre", "q": q, "bonne": right, "unite": unite, "pourquoi": why, "aide": aide}


def notation(rng):
    stage = rng.choice([1, 2, 2, 3, 3, 4, 4, 5, 6])
    if stage == 1:
        rnd = rng.randint(1, 4)
        kind = 1 if rnd == 1 else 2
        why = ("`1-1` est le carrousel d'ouverture." if rnd == 1
               else "Au stage 1, les rounds 2 à 4 se jouent contre des monstres.")
    else:
        rnd = rng.randint(1, 7)
        kind = 1 if rnd == 4 else 2 if rnd == 7 else 0
        why = ("Le round 4 de chaque stage est un carrousel." if rnd == 4
               else "Le round 7 de chaque stage est un round de monstres." if rnd == 7
               else "À partir du stage 2, les rounds 1, 2, 3, 5 et 6 sont des combats contre un joueur.")
    return _choix("Que se passe-t-il à `%d-%d` ?" % (stage, rnd), ROUND_KINDS, ROUND_KINDS[kind], why)


def revenu(rng):
    win = rng.random() < 0.5
    length = rng.choice([1, 1, 2, 3, 3, 4, 5, 5, 6, 7])
    gold = rng.randint(0, 67)
    if win and gold % 10 == 9:      # l'or de la victoire ferait changer de tranche : on évite le cas limite
        gold -= 1
    base, inter, bonus = 5, interest(gold), streak_bonus(length)
    total = base + inter + (1 if win else 0) + bonus
    what = "Tu le gagnes" if win else "Tu le perds"
    if length == 1:
        serie = ", sans série en cours"
    else:
        serie = ", et c'est ta %s %s d'affilée" % (ordinal(length), "victoire" if win else "défaite")
    parts = ["5 de base"]
    if inter:
        parts.append("%d d'intérêts" % inter)
    if win:
        parts.append("1 de victoire")
    if bonus:
        parts.append("%d de série" % bonus)
    why = " + ".join(parts) + " = %d or." % total
    if length == 2:
        why += " Deux combats d'affilée ne font pas encore une série : le bonus commence à 3."
    return _nombre("Tu as %d or pendant le combat. %s%s. Combien touches-tu ?" % (gold, what, serie), total, "or", why)


def or_libre(rng):
    form = rng.choice(["libre", "libre", "interets", "manque"])
    if form == "interets":
        gold = rng.randint(0, 78)
        got = interest(gold)
        why = ("Au-dessus de 50 or, les intérêts restent à 5, le maximum." if gold >= 50
               else "%d or, c'est %d tranche%s complète%s de 10." % (gold, got, "s" * (got > 1), "s" * (got > 1)) if got
               else "Sous 10 or, pas d'intérêts.")
        return _nombre("Tu as %d or en banque. Combien d'intérêts touches-tu ?" % gold, got, "or", why)
    if form == "manque":
        gold = rng.choice([g for g in range(6, 50) if g % 10 >= 6])
        missing = 10 - gold % 10
        return _nombre("Tu as %d or. Combien d'or te manque-t-il pour toucher 1 or d'intérêts de plus ?" % gold, missing, "or",
                       "La tranche suivante commence à %d or." % (gold + missing))
    gold = rng.choice([g for g in range(11, 69) if g % 10])
    free = gold - 50 if gold >= 50 else gold % 10
    why = ("Le maximum d'intérêts se touche à 50 or : tout ce qui dépasse est libre." if gold >= 50
           else "Tes intérêts ne changent pas tant que tu gardes %d or." % (gold - free))
    return _nombre("Tu as %d or. Combien peux-tu dépenser sans perdre d'intérêts ?" % gold, free, "or", why)


def composant(rng):
    name, stat, holder = rng.choice(COMPONENTS)
    form = rng.choice(["stat", "stat", "nom", "pour"])
    if form == "stat":
        others = rng.sample([s for _, s, _ in COMPONENTS if s != stat], 3)
        options = others + [stat]
        rng.shuffle(options)
        return _choix("Que donne ce composant : %s ?" % name, options, stat)
    if form == "nom":
        others = rng.sample([n for n, _, _ in COMPONENTS if n != name], 3)
        options = others + [name]
        rng.shuffle(options)
        return _choix("Quel composant donne : %s ?" % stat.lower(), options, name)
    why = {"Porteur physique": "Il renforce les coups : c'est l'affaire du porteur physique.",
           "Porteur magique": "Il renforce ou accélère les sorts : c'est l'affaire du porteur magique.",
           "Tank": "C'est un composant défensif : il va sur le champion qui encaisse."}[holder]
    return _choix("Sur qui va en priorité ce composant : %s ?" % name, HOLDERS, holder, "%s : %s. %s" % (name, stat.lower(), why))


def boutique(rng):
    cost = rng.randint(1, 5)
    if rng.random() < 0.3:
        best = max(SHOP_ODDS, key=lambda level: SHOP_ODDS[level][cost - 1])
        options = ["Niveau %d" % level for level in SHOP_ODDS]
        return _choix("Parmi les niveaux 5 à 9, lequel te donne le plus de chances de voir un champion à %d or ?" % cost,
                      options, "Niveau %d" % best,
                      "Au niveau %d, chaque case a %d %% de chances de montrer un champion à %d or." % (best, SHOP_ODDS[best][cost - 1], cost),
                      SHOP_TABLE)
    level = rng.choice([lv for lv in SHOP_ODDS if SHOP_ODDS[lv][cost - 1]])
    right = SHOP_ODDS[level][cost - 1]
    pool = sorted({v for row in SHOP_ODDS.values() for v in row if v and v != right})
    options = sorted(rng.sample(pool, 3) + [right])
    return _choix("Au niveau %d, quelle est la chance, pour une case de la boutique, de montrer un champion à %d or ?" % (level, cost),
                  ["%d %%" % v for v in options], "%d %%" % right,
                  "Ligne du niveau %d, colonne « %d or »." % (level, cost), SHOP_TABLE)


def tempo(rng):
    when, level = rng.choice(TEMPO)
    if rng.random() < 0.5:
        return _nombre("Plan standard : à `%s` au plus tard, quel niveau dois-tu avoir atteint ?" % when, level, "",
                       "Repères du plan standard : 4 à 2-1, 5 à 2-5, 6 à 3-2, 7 à 4-1, 8 à 4-5 au plus tard.")
    options = [w for w, _ in TEMPO]
    return _choix("Plan standard : à quel round, au plus tard, passes-tu niveau %d ?" % level, ["`%s`" % o for o in options],
                  "`%s`" % when, "Repères du plan standard : 4 à 2-1, 5 à 2-5, 6 à 3-2, 7 à 4-1, 8 à 4-5 au plus tard.")


DRILLS = {   # nom : titre, description, leçon liée, générateur
    "notation": {"titre": "Lire un round", "desc": "Un round, comme 3-4 : dis ce qui s'y passe.", "lecon": "notation", "gen": notation},
    "revenu": {"titre": "Calculer son revenu", "desc": "Une situation : combien d'or touches-tu ?", "lecon": "or", "gen": revenu},
    "or_libre": {"titre": "Dizaines et intérêts", "desc": "Intérêts touchés, or libre, or manquant.", "lecon": "dizaines", "gen": or_libre},
    "composant": {"titre": "Les 8 composants", "desc": "Ce que donne chaque composant, et à qui il va.", "lecon": "composants", "gen": composant},
    "boutique": {"titre": "Lire la boutique", "desc": "Les chances de la boutique, niveau par niveau.", "lecon": "boutique", "gen": boutique},
    "tempo": {"titre": "Le tempo des niveaux", "desc": "Quel niveau à quel round, dans le plan standard.", "lecon": "plan-standard", "gen": tempo},
}
RUN_LENGTH = 10


def generate(name, n, rng=None):
    """n questions différentes du générateur demandé (ou moins s'il n'en existe pas autant)."""
    rng = rng or random.Random()
    make, out, seen = DRILLS[name]["gen"], [], set()
    for _ in range(n * 30):
        q = make(rng)
        if q["q"] not in seen:
            seen.add(q["q"])
            out.append(q)
            if len(out) == n:
                break
    return out
