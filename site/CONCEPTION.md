# Conception

## Principe

Le joueur part de zéro et vise le rang Master. Le site fait trois choses, dans cet ordre :

1. **Il enseigne.** Des leçons de cinq minutes, une notion à la fois : le sens en clair, un exemple chiffré, puis des
   questions. Une leçon se valide à 80 %.
2. **Il fait répéter.** Les bases chiffrées du jeu (revenu, intérêts, rounds, composants, boutique, tempo) se travaillent
   en séries de dix questions tirées au sort, jusqu'à ce que la réponse vienne sans réfléchir.
3. **Il mesure la pratique.** Après chaque partie, un bilan de trente secondes. Les 24 critères du programme, quatre par
   phase, se valident sur ces bilans. Le site dit toujours quelle est la prochaine étape.

Un critère ne se coche jamais à la main : c'est la mesure qui le valide. En revanche, chaque critère se clique : il
ouvre ce qu'il veut dire, comment il se valide, et un bouton vers la page où il se travaille.

S'y ajoute une **antisèche** pour la partie elle-même : les repères appris, rangés stage par stage. Elle ne montre que
les lignes des phases que le joueur a commencées, et grandit donc avec lui.

## Conteneurs

```
navigateur ── HTTPS ──► reverse proxy ──► web : Django + gunicorn ──► db : PostgreSQL 19
```

Pas de tâche de fond, pas de service extérieur : le site ne parle à personne.

## Données

| Table | Contenu |
|---|---|
| `LessonProgress` | Par joueur et par leçon : meilleur score, nombre d'essais, date de validation |
| `DrillRun` | Une série d'entraînement terminée : exercice, bonnes réponses, total, durée |
| `Game` | Une partie et son bilan : place, file, compo, ce qui a été joué (compo de référence, repli ou autre chose), réponses aux questions, cause, rang après la partie |
| `RefComp` | La compo de référence du joueur : son nom, le type de son porteur, le nom de son repli, la date du choix et de la dernière vérification. La plus récente est celle en cours, les anciennes restent |
| `Declaration` | Ce que le site ne peut pas voir et que le joueur déclare (le tutoriel du jeu) |

Le parcours lui-même n'est pas en base : il est écrit en YAML dans le dépôt, relu et vérifié à chaque démarrage.
L'antisèche aussi (`antiseche.yaml`). Chaque ligne de la base appartient à un compte (`owner`), et aucune page ne montre
les données d'un autre compte.

## Comment un critère se valide

| Source | Exemples |
|---|---|
| Entraînement | « Je sais dire combien d'or je toucherai » : deux séries d'affilée à 90 % ou plus |
| Bilans de parties | « 5 or d'intérêts au stage 3 dans 4 parties sur 5 » : la question du bilan, sur les 5 dernières parties |
| Journal | « Place moyenne sous 4,2 sur 20 parties » : calculée sur les parties classées notées |
| Rang | « Je suis Or » : le rang indiqué en notant une partie |
| Déclaration | Le tutoriel du jeu |

Le bilan ne pose que les questions de la phase en cours et des phases précédentes : un débutant en voit une, un joueur
Diamant une dizaine. La phase en cours est la première dont les quatre critères ne sont pas tous validés.

## Comptes

Trois façons d'entrer, selon l'installation :

| Mode | Qui entre |
|---|---|
| Un seul joueur, réseau privé (`COACH_SOLO_USER`) | Tout visiteur est connecté sous ce nom, sans mot de passe. Refusé en production |
| Comptes créés par l'administrateur | Par l'administration de Django ou `createsuperuser` |
| Inscription ouverte (`COACH_SIGNUP=1`) | Chacun crée son compte : un nom et un mot de passe, rien d'autre |

Le site ne demande ni e-mail ni nom réel. La contrepartie : pas de récupération de mot de passe par e-mail, c'est
l'administrateur qui le réinitialise. Chaque joueur peut changer son mot de passe et supprimer son compte, ce qui
efface tout ce qu'il a noté.

Garde-fous : dix essais de connexion ratés bloquent un couple adresse et nom pendant un quart d'heure, cinq comptes au
plus par adresse et par jour, un champ piège contre les robots. Derrière le reverse proxy, l'adresse du visiteur est la
dernière de `X-Forwarded-For`, celle que le proxy a vue lui-même.

## Vie privée et sécurité

- Tout est derrière la connexion (`LoginRequiredMiddleware`), aucune page n'est indexée.
- `.env` et `data/` restent hors du dépôt.
- Hors du mode local, la clé secrète et le mot de passe de la base sont obligatoires, et les cookies ne voyagent qu'en HTTPS.
- Le site ne lit rien du jeu et ne conseille jamais en fonction de la partie en cours : c'est ce que Riot interdit aux
  outils tiers. L'antisèche est une page fixe, la même à chaque partie, comme une note posée à côté de l'écran.

## Hors de cette version

- Import des parties par l'API Riot.
- Récupération de mot de passe par e-mail, export de ses données.
- Révisions espacées des questions ratées.
- Une autre langue que le français.

## Décisions prises

1. **Un vrai projet à part, pour un seul joueur d'abord** (3 décembre 2026) : installé chez lui, mais écrit pour être
   ouvert à d'autres sans tout refaire.
2. **Pas de clé Riot au départ** (3 décembre 2026) : l'API ne donne que la fin de partie, sans l'or round par round
   ni les décisions. Le suivi repose sur le bilan saisi après chaque partie.
3. **Les critères se valident par la mesure, pas par une case** (3 décembre 2026) : confirmé à l'usage le lendemain.
4. **Aucune compo dans le site** (3 décembre 2026) : elles changent à chaque patch. Le site apprend à les jouer et renvoie
   vers les sites de statistiques.
5. **Le parcours couvre les six phases** (3 décembre 2026) : 28 leçons.
6. **Les chiffres du jeu viennent des tables du set 18 et de la version de test du set 19** (3 décembre 2026) : à vérifier
   en jeu. Ils sont réunis dans `coaching/drills.py`.
7. **Une antisèche pour la partie** (4 décembre 2026) : demandée à l'usage, pour se rappeler pendant la partie les repères
   de chaque stage. Des lignes par stage étiquetées par phase, une barre pour ne montrer qu'un stage sur téléphone,
   aucune compo (lire l'antisèche ne compte donc pas comme « ouvrir un guide » dans le bilan). La première version de ce
   document disait que le site ne s'utilise jamais pendant la partie : c'était trop large, seule l'aide calculée sur la
   partie en cours est exclue.
8. **Les critères se cliquent, mais ne se cochent toujours pas** (4 décembre 2026) : le rond ressemblait à une case à
   cocher et ne réagissait pas. Le rond et la ligne ouvrent maintenant l'explication et un bouton vers l'entraînement
   ou le bilan qui valide le critère.
9. **L'achat d'XP est écrit dans l'antisèche** (4 décembre 2026) : la leçon du plan standard dit « niveau 4 à 2-1 » sans
   dire que cela s'achète (4 or les 4 XP). L'antisèche le dit ; la leçon reste à compléter.
10. **Code public, comptes, et plus tard une instance en ligne** (5 décembre 2026) : le projet suit le modèle « à
    installer soi-même, ou à utiliser en ligne si on ne veut pas s'en occuper ». D'où l'inscription (un nom, un mot de
    passe), la page « Mon compte », et deux fichiers Compose de déploiement génériques. Le mode à un seul joueur sans
    mot de passe reste, pour les installations privées. Une instance en ligne tourne depuis le même jour, inscriptions
    fermées en attendant ses mentions légales.
11. **Licence non commerciale** (5 décembre 2026) : PolyForm Noncommercial 1.0.0. Chacun peut installer, modifier et
    partager le site hors de tout usage commercial ; l'usage commercial reste réservé à l'auteur. Une licence
    « open source » au sens strict (MIT, AGPL) aurait autorisé la revente.
12. **Une interface de coach, aux formes du jeu** (6 décembre 2026) : la première version ressemblait à un carnet
    technique. La refonte reprend les codes d'une application de coaching (une séance du jour en trois temps, la
    semaine d'activité, des anneaux de progression) et ceux de TFT (l'hexagone du plateau, une couleur par phase dans
    l'ordre des coûts de champions, l'or pour les rounds). Aucune image du jeu. Pas de police distante non plus : le
    site ne charge toujours rien depuis un autre site. La maquette a servi de référence, le code suit.
13. **Une compo de référence, qui rend la phase 1 mesurable** (10 décembre 2026) : la leçon « Ta première compo » demandait
    déjà de n'en jouer qu'une, mais le site ne savait pas laquelle. Le joueur note sur la page « Ma compo » le nom qu'il
    donne à sa compo, le type de son porteur et son repli (même type, pour garder ses objets) : des noms libres, toujours
    aucune compo dans le site. Le bilan demande alors « Qu'as-tu joué ? » au lieu du nom, et recopie ce nom dans la partie.
    `p1-c` se valide sur les 5 dernières parties notées, toutes jouées avec la compo ou son repli, sans guide ; une
    partie compte selon la réponse du jour, changer de compo ne retire rien. Toujours 24 critères ; le parcours passe à
    29 leçons. Restent hors du site : une liste de compos, une fiche de compo (elle servirait de guide en partie).
