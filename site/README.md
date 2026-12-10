# Le site : notes pour qui le modifie

La présentation, l'installation et les réglages sont dans le [README du dépôt](../README.md). Ici : où est quoi, comment
écrire du contenu, comment tester. Les choix et leurs raisons sont dans [CONCEPTION.md](CONCEPTION.md).

Django 6.1, PostgreSQL 19, tout dans Docker, aucune dépendance côté navigateur (pas de framework, pas de police distante).

## Les pages

| Adresse | Ce qu'on y fait |
|---|---|
| `/` | Aujourd'hui : la séance du jour en trois temps (leçon, entraînement, partie à noter), la semaine, les critères de la phase |
| `/parcours/` | Les leçons, phase par phase. Une leçon = du texte court et des questions ; 80 % pour la valider |
| `/antiseche/` | L'antisèche à garder ouverte pendant la partie : les repères stage par stage, limités aux phases déjà commencées (`?phase=3` pour en voir une autre) |
| `/entrainement/` | Dix questions tirées au sort sur une base chiffrée (revenu, dizaines, rounds, composants, boutique, tempo) |
| `/parties/` | Le journal des parties et ses chiffres ; `/parties/noter/` est le bilan de 30 secondes après une partie |
| `/ma-compo/` | Ma compo de référence et son repli (des noms libres, aucune liste), la routine mesurée sur les parties jouées avec elle, l'alerte « compo contestée » et la revérification après un patch |
| `/progression/` | Les six phases et leurs 24 critères, validés par le site, jamais cochés à la main. Un clic sur un critère ouvre son explication et mène à la page où il se travaille |
| `/connexion/`, `/inscription/`, `/compte/` | Se connecter, créer un compte (si l'installation l'autorise), changer de mot de passe ou supprimer son compte |
| `/admin/` | L'administration de Django, pour les comptes « staff » |
| `/sante/` | Réponse « ok » pour le healthcheck |

## Où est quoi

| Fichier | Rôle |
|---|---|
| `coach/settings.py` | Les réglages, tous lus dans l'environnement (`COACH_*`), et les garde-fous des trois modes |
| `coaching/content/phase*.yaml` | Le parcours : phases, leçons, questions. Lu et vérifié au démarrage (`content.py`) |
| `coaching/content/antiseche.yaml` | L'antisèche : des lignes courtes par stage, chacune avec la phase où elle s'apprend |
| `coaching/drills.py` | Les générateurs d'exercices et les règles chiffrées (intérêts, séries, table de la boutique) |
| `coaching/criteria.py` | Les 24 critères, la façon dont chacun se mesure, et la page où il se travaille |
| `coaching/forms.py` | Le bilan de partie (`QUESTIONS_BY_PHASE` dit quelles questions arrivent à quelle phase), l'inscription, la suppression de compte |
| `coaching/views.py` | Les pages ; en tête, les comptes et la limite d'essais |
| `coaching/middleware.py` | La connexion automatique des installations à un seul joueur |
| `coaching/text.py` | Typographie française et Markdown minimal, appliqués à l'affichage |
| `coaching/static/coaching/site.js` | Menus, critères, antisèche (stage choisi, écran allumé), et le lecteur de leçons et d'entraînement |
| `coaching/static/coaching/site.css` | Toute l'apparence, en variables : une couleur par phase (`--p0` à `--p5`, dans l'ordre des coûts de champions), l'hexagone `.hex` partout où le site compte quelque chose, clair et sombre selon le système |
| `coaching/templatetags/coach.py` | Filtres d'affichage ; `{% hex_ring %}` dessine l'hexagone qui se remplit ; `{% asset %}` ajoute au style et au script une empreinte de leur contenu, pour qu'une mise à jour ne reste pas en cache |
| `compose.yaml` | La base : `db`, `web`, et le service `tests` |
| `compose.proxy.yaml`, `compose.traefik.yaml` | À empiler pour une installation derrière un reverse proxy, ou publique derrière Traefik |
| `scripts/apercu.sh` | Aperçu local d'une version avec les données d'un serveur (voir le README du dépôt) |

Le code n'est pas monté dans le conteneur : après une modification, `docker compose up -d --build`.

### Écrire une leçon

Une leçon est une entrée de `lecons:` dans le fichier de sa phase. Chaque étape est un dictionnaire à une seule clé :
`texte`, `choix` (q, options, bonne, pourquoi), `nombre` (q, bonne, unite, pourquoi), `associer` (q, paires) ou `exercice`
(gen, n, consigne). On écrit avec des espaces et des apostrophes simples : la typographie est posée à l'affichage.
Un texte qui contient « : » se met entre guillemets, sauf dans un bloc `|`. Une erreur d'écriture arrête le démarrage
avec le nom du fichier et de la leçon. Prévoir au moins cinq questions par leçon : avec quatre, une seule erreur la fait rater.

### Écrire une ligne d'antisèche

Dans `antiseche.yaml`, une ligne a une `phase` (0 à 5), un `texte` entre guillemets, et un `quand` facultatif (un round,
comme `"2-1"`). Elle se range dans `toujours:` (avec un `titre`) ou dans les `lignes:` d'un stage, dans l'ordre d'affichage :
les rounds d'abord. Une ligne ne dit que ce qu'une leçon de sa phase enseigne, et jamais une compo. Les niveaux écrits
dans l'antisèche doivent rester ceux de `drills.TEMPO` : un test le vérifie.

## Tests

```bash
docker compose --profile tests run --rm --build tests
```

46 tests : le parcours (29 leçons, 204 questions) se charge et chaque leçon se joue, l'antisèche grandit avec les phases et
garde les niveaux de l'exercice de tempo, les générateurs donnent des réponses conformes aux règles, les critères se valident
sur des parties d'essai et mènent à la bonne page, la compo de référence se choisit, se change et se recopie dans le bilan, les comptes se créent, se limitent et se suppriment avec leurs seules
données, l'accueil compose la séance du jour et la semaine, les pages répondent et restent privées.
