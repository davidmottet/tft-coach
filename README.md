# Cap Master : un coach pour Teamfight Tactics

Cap Master apprend Teamfight Tactics à quelqu'un qui part de zéro, dans l'ordre où il faut l'apprendre, et suit sa
pratique jusqu'au rang Master. C'est un site web à installer chez soi avec Docker. Il est en français.

![L'accueil : la séance du jour en trois temps, la semaine, les critères à valider](docs/accueil.png)

## Ce que fait le site

- **Un parcours de 29 leçons** sur six phases, de la découverte du jeu au rang Master. Une leçon dure cinq minutes : le
  sens en clair, un exemple chiffré, puis des questions. Il faut 80 % pour la valider.
- **Six entraînements** tirés au sort sur les bases chiffrées : revenu, intérêts, lecture d'un round, composants,
  chances de la boutique, tempo des niveaux. Dix questions, deux minutes.
- **Un bilan de trente secondes après chaque partie** : ta place, ta compo, quelques questions. Le journal en tire ta
  place moyenne, ton taux de top 4 et les causes de tes mauvaises parties.
- **24 critères, quatre par phase**, que le site valide lui-même d'après tes entraînements et tes bilans. Tu ne coches
  rien à la main, et le site te dit toujours quelle est la prochaine étape.
- **Une compo de référence** : tu choisis une compo et son repli, tu les joues à chaque partie, et la page « Ma compo »
  mesure ta routine avec elle (50 or au stage 3, or restant à ta mort, parties sans guide, résultats).
- **Une antisèche pour la partie** : les repères de chaque stage, limités à ce que tu as déjà appris.
- **Une séance du jour** : apprendre cinq minutes, répéter deux minutes, jouer puis noter sa partie. L'accueil montre
  ce qui reste à faire aujourd'hui et les jours travaillés dans la semaine.

| Un entraînement | L'antisèche |
|---|---|
| ![Une question de l'entraînement « Calculer son revenu »](docs/entrainement.png) | ![L'antisèche, stage par stage](docs/antiseche.png) |

Ce que le site ne fait pas : il ne donne aucune compo (elles changent à chaque patch, il renvoie vers les sites de
statistiques), et il ne lit rien du jeu. Tout repose sur ce que tu notes.

## Deux façons de s'en servir

1. **L'installer chez soi**, pour soi ou pour quelques amis : c'est l'objet de ce dépôt, et cela prend une commande.
2. **Une instance en ligne** est prévue pour ceux qui ne veulent rien installer. Ses inscriptions ne sont pas encore
   ouvertes.

## Essayer en deux minutes

Il faut Docker avec Compose, rien d'autre.

```bash
git clone https://github.com/davidmottet/tft-coach.git
cd tft-coach/site
docker compose up -d --build
```

Puis ouvre http://localhost:8010. Clique sur « Créer un compte », ou connecte-toi avec le compte de test, dont le nom
et le mot de passe sont dans `site/.env.example`.

Ce mode `local` sert à essayer et à développer : il n'est ouvert que sur ta machine, et ses mots de passe sont des
valeurs d'exemple. Pour une vraie installation, lis la suite.

## Installer pour de bon

Le site a trois modes, choisis par `COACH_ENV` :

| Mode | Pour quoi | Ce qui change |
|---|---|---|
| `local` | Essayer, développer | Compte de test créé au démarrage, inscription ouverte, valeurs par défaut |
| `lan` | Chez soi, derrière un reverse proxy en HTTPS | Secrets obligatoires, cookies HTTPS, connexion sans mot de passe possible |
| `production` | Un site public | Comme `lan`, mais les comptes sont obligatoires |

Dans les deux derniers modes, le site refuse de démarrer sans clé secrète ni vrai mot de passe de base de données.

### 1. Le fichier `.env`

Dans `site/`, copie `.env.example` en `.env`, puis génère les deux secrets sans les afficher :

```bash
cd site && cp .env.example .env
```

```bash
sed -i.bak "s/^COACH_SECRET_KEY=.*/COACH_SECRET_KEY=$(openssl rand -hex 32)/; s/^COACH_DB_PASSWORD=.*/COACH_DB_PASSWORD=$(openssl rand -hex 24)/" .env && rm .env.bak
```

Sans `openssl` sur la machine, `head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n'` donne une valeur équivalente.

Règle ensuite dans `.env` le mode, le nom du site (`COACH_ALLOWED_HOSTS`, `COACH_CSRF_ORIGINS`) et la façon d'entrer
(voir « Comptes »). Le mot de passe de la base se choisit avant le premier démarrage : il est inscrit dans la base à
sa création.

### 2a. Chez soi, derrière un reverse proxy

Si un reverse proxy tourne déjà dans Docker (Caddy, Traefik, nginx), le site le rejoint sur son réseau sans publier
de port. Dans `.env` :

```ini
COMPOSE_FILE=compose.yaml:compose.proxy.yaml
COACH_ENV=lan
COACH_ALLOWED_HOSTS=coach.exemple.lan
COACH_CSRF_ORIGINS=https://coach.exemple.lan
COACH_PROXY_NETWORK=proxy
```

Puis fais pointer le proxy sur `coach-tft:8000`. Avec Caddy :

```
coach.exemple.lan {
    reverse_proxy coach-tft:8000
}
```

### 2b. En public, derrière Traefik

```ini
COMPOSE_FILE=compose.yaml:compose.traefik.yaml
COACH_ENV=production
COACH_HOST=coach.exemple.org
COACH_ALLOWED_HOSTS=coach.exemple.org
COACH_CSRF_ORIGINS=https://coach.exemple.org
COACH_ADMIN_USER=admin
COACH_ADMIN_PASSWORD=un-mot-de-passe-long-et-unique
COACH_SIGNUP=1
```

`compose.traefik.yaml` pose les labels pour un Traefik existant (réseau, point d'entrée et résolveur de certificats
réglables, voir le fichier). Éprouvé avec Traefik 3 et un certificat Let's Encrypt obtenu par défi TLS : le nom du site
doit donc pointer directement sur le serveur avant le premier démarrage.

### 3. Démarrer

```bash
docker compose up -d --build
```

Les migrations de la base s'appliquent au démarrage. `docker compose ps` doit montrer `web` et `db` en bonne santé.

## Comptes

| Façon d'entrer | Réglage | Pour qui |
|---|---|---|
| Sans mot de passe | `COACH_SOLO_USER=<nom>` | Un seul joueur sur un réseau privé : tout visiteur est ce joueur. Refusé en mode `production` |
| Inscription ouverte | `COACH_SIGNUP=1` | Chacun crée son compte : un nom et un mot de passe, ni e-mail ni nom réel |
| Comptes créés à la main | `COACH_SIGNUP=0` | L'administrateur crée les comptes dans `/admin/` |

- **Premier administrateur.** En mode `production`, il est créé au démarrage à partir de `COACH_ADMIN_USER` et
  `COACH_ADMIN_PASSWORD`. Sinon : `docker compose exec web python manage.py createsuperuser`.
- **Mot de passe oublié.** Il n'y a pas de récupération par e-mail, puisque le site n'a pas d'e-mail. L'administrateur
  le réinitialise : `docker compose exec web python manage.py changepassword <nom>`.
- **Mon compte.** Chaque joueur peut changer son mot de passe et supprimer son compte. La suppression efface tout de
  suite ses leçons, ses séries et ses parties.
- **Abus.** Dix essais de connexion ratés bloquent un nom pendant un quart d'heure, et une même adresse ne crée pas
  plus de cinq comptes par jour.

## Réglages

Tous se lisent dans `site/.env` (modèle : `site/.env.example`).

| Variable | Rôle | Par défaut |
|---|---|---|
| `COACH_ENV` | `local`, `lan` ou `production` | `local` |
| `COACH_SECRET_KEY` | Clé secrète de Django. Obligatoire hors du mode local | |
| `COACH_DB_PASSWORD` | Mot de passe de PostgreSQL. Obligatoire hors du mode local | valeur d'exemple |
| `COACH_ALLOWED_HOSTS` | Noms sous lesquels le site répond, séparés par des virgules | `localhost,127.0.0.1` |
| `COACH_CSRF_ORIGINS` | Adresses complètes du site (`https://…`), pour les formulaires | |
| `COACH_BIND` | Adresse et port publiés en local | `127.0.0.1:8010` |
| `COACH_SOLO_USER` | Connexion sans mot de passe sous ce nom | |
| `COACH_SIGNUP` | `1` ouvre l'inscription, `0` la ferme | ouverte en local, fermée ailleurs |
| `COACH_ADMIN_USER`, `COACH_ADMIN_PASSWORD` | Premier administrateur, en mode `production` | |
| `COACH_TEST_USER`, `COACH_TEST_PASSWORD` | Compte de test, en mode `local` seulement | valeurs d'exemple |
| `COACH_CARNET_URL` | Lien vers une page de référence à toi, affiché dans le menu | |
| `COMPOSE_FILE` | Fichiers Compose à empiler (voir « Installer pour de bon ») | `compose.yaml` |

## Sauvegarder, restaurer, mettre à jour

Tout ce que les joueurs notent est dans la base PostgreSQL, volume Docker `coach-tft_db`.

Sauvegarder (une copie compressée dans `site/data/backups/`, les quatorze dernières sont gardées) :

```bash
sh scripts/backup.sh
```

Restaurer une copie dans une base vide :

```bash
docker compose down && docker volume rm coach-tft_db && docker compose up -d --wait db
```

```bash
gunzip -c data/backups/<fichier>.sql.gz | docker compose exec -T db psql -q -U coach coach && docker compose up -d
```

La première commande **efface la base en place** : ne la lance qu'avec une copie sous la main.

Mettre à jour :

```bash
git pull && docker compose up -d --build
```

### Changer de version majeure de PostgreSQL

Une base créée par une version majeure de PostgreSQL ne s'ouvre pas avec la suivante : après un simple `git pull`
qui passe de PostgreSQL 16 à 19, le conteneur `db` refuse de démarrer (il signale des données d'une autre version) et
le site reste arrêté. Les données ne sont pas touchées, mais il faut les faire passer d'une version à l'autre par une
sauvegarde et un import. Dans `site/`, en commençant avec l'ancienne version en service :

1. Récupérer la nouvelle version et construire l'image, sans rien arrêter :

   ```bash
   git pull && docker compose build web
   ```

2. Arrêter le site (la coupure commence ici), puis sauvegarder pendant que l'ancienne base tourne encore :

   ```bash
   docker compose stop web && sh scripts/backup.sh
   ```

   La commande affiche le nom du fichier. Vérifier que la sauvegarde est complète : la commande suivante doit
   répondre `1` ; sinon, ne pas aller plus loin.

   ```bash
   gunzip -c data/backups/<fichier>.sql.gz | grep -c '^-- PostgreSQL database dump complete'
   ```

   (La mention n'est pas forcément sur les toutes dernières lignes : les versions récentes de `pg_dump` ajoutent
   une ligne `\unrestrict` après elle.)

3. Tout arrêter et mettre l'ancien volume de côté sous un autre nom, puis le supprimer :

   ```bash
   docker compose down
   docker volume create coach-tft_db-pg16
   docker run --rm -v coach-tft_db:/de:ro -v coach-tft_db-pg16:/vers postgres:16-alpine sh -c 'cp -a /de/. /vers/'
   docker volume rm coach-tft_db
   ```

4. Démarrer la nouvelle base, vide, y importer la sauvegarde et relancer le site :

   ```bash
   docker compose up -d --wait db
   gunzip -c data/backups/<fichier>.sql.gz | docker compose exec -T db psql -q -v ON_ERROR_STOP=1 -U coach coach
   docker compose up -d --wait
   ```

   L'import n'affiche que des résultats de `setval` ; une ligne `ERROR` l'arrête.

5. Vérifier le site et la progression des comptes. Quand tout va bien depuis quelques jours, le volume mis de côté
   peut être supprimé : `docker volume rm coach-tft_db-pg16`.

Sur une petite base, la coupure dure moins d'une minute (une vingtaine de secondes à l'essai).

Retour arrière : `docker compose down`, revenir au commit précédent (`git checkout <commit>`), supprimer le volume
`coach-tft_db` de la nouvelle version, le recréer vide (`docker volume create coach-tft_db`), y recopier
`coach-tft_db-pg16` avec la même commande `cp -a` dans l'autre sens, puis `docker compose up -d --build`. Ce qui a
été noté depuis la migration est alors perdu : une sauvegarde faite par la nouvelle version ne s'importe pas dans
l'ancienne.

Avec la mise en ligne sur approbation (ci-dessous) : ne pas approuver une version qui change de version majeure tant
que cette migration n'est pas faite. Sinon la mise à jour échoue (la base ne démarre pas) et le script revient de
lui-même à la version précédente, après quelques minutes de coupure et une alerte. Le bon ordre : fusionner, faire la
migration à la main sur le serveur (le `git pull` de l'étape 1 amène le commit fusionné), puis approuver ; le serveur
voit qu'il est déjà à jour et ne fait rien.

### Mise en ligne sur approbation (facultatif)

Pour une instance publique, le dépôt sait attendre un accord avant chaque mise en ligne, sans donner à GitHub
le moindre accès au serveur :

1. une fusion dans `main` lance le workflow « Déploiement » : les tests, puis une attente d'approbation ;
2. l'approbation inscrit le commit comme autorisé dans les déploiements du dépôt, rien de plus ;
3. le serveur, par cron, lit cette inscription (API publique, sans jeton) et se met à jour lui-même :
   sauvegarde, reconstruction, contrôle de santé, retour au commit précédent en cas d'échec.

À régler une fois :

- sur GitHub, un environnement `production` avec au moins un approbateur (Settings → Environments), puis la
  variable de dépôt `DEPLOIEMENT=oui` (Settings → Variables). Sans approbateur, tout serait autorisé d'office ;
- sur le serveur, `site/scripts/deploiement.sh` copié hors du dépôt, son fichier de réglages et une ligne de cron :
  tout est décrit en tête du script.

Un retour arrière ne passe pas par là : il se fait à la main (`git checkout <commit>` puis reconstruction).

## Modifier le site

Le parcours et l'antisèche sont de simples fichiers YAML : on peut corriger une leçon ou en écrire une sans toucher au
code. Voir [site/README.md](site/README.md) pour l'organisation du code, l'écriture du contenu et les tests, et
[site/CONCEPTION.md](site/CONCEPTION.md) pour les choix et leurs raisons.

```bash
docker compose --profile tests run --rm --build tests
```

Les mêmes tests tournent sur GitHub à chaque pull request (`.github/workflows/tests.yml`).

### Voir une version avec les données d'un serveur

Pour juger un changement sur de vraies données, `scripts/apercu.sh` copie la base d'une installation en service dans une
base locale à part, puis lance le code du dossier dessus. Rien n'est modifié sur le serveur. Dans `site/`, crée un
fichier `.apercu.env` (il ne part jamais dans le dépôt) :

```ini
COACH_REMOTE=moi@mon-serveur
COACH_REMOTE_DIR=/chemin/vers/tft-coach/site
COACH_PREVIEW_USER=mon-compte
```

```bash
sh scripts/apercu.sh
```

L'aperçu s'ouvre sur http://localhost:8012, sous ce compte et sans mot de passe. Il est joignable depuis ta machine
seulement, et sa copie contient les données de tous les comptes du serveur. `sh scripts/apercu.sh stop` l'arrête et
efface la copie.

## Limites connues

- Les chiffres du jeu (table de la boutique, nombre de copies, tempo des niveaux) viennent des tables du set 18 et de
  la version de test du set 19. Ils sont réunis dans `site/coaching/drills.py` et à revoir à chaque set.
- Pas d'import des parties par l'API Riot : elle ne donne que la photo de fin de partie.
- Pas de récupération de mot de passe par e-mail, pas d'export de ses données.
- Une seule langue : le français.

## Vie privée

Le site garde un nom d'utilisateur, l'empreinte d'un mot de passe (jamais le mot de passe lui-même), et ce que le joueur
note lui-même. Il ne demande ni e-mail
ni nom réel, n'appelle aucun service extérieur, ne charge rien depuis un autre site et demande aux moteurs de recherche
de ne pas l'indexer.

## Licence

Le code et les leçons sont publiés sous la licence [PolyForm Noncommercial 1.0.0](LICENSE.md).

- **Permis** : utiliser le site, le modifier et le redistribuer pour tout usage non commercial. Cela couvre l'usage
  personnel, les projets entre amis, les associations, l'enseignement et la recherche.
- **Interdit sans accord de l'auteur** : tout usage commercial, par exemple vendre le site, en faire un service payant
  ou l'intégrer à une offre commerciale.
- **À garder** : la licence et la ligne « Required Notice » accompagnent toute copie.

Ce n'est donc pas une licence « open source » au sens strict : le code est ouvert à la lecture et à l'usage non
commercial. Pour un usage commercial, ouvre une discussion sur le dépôt.

## Mention légale

Cap Master was created under Riot Games' "Legal Jibber Jabber" policy using assets owned by Riot Games. Riot Games does
not endorse or sponsor this project.

Teamfight Tactics et Riot Games sont des marques de Riot Games, Inc. Ce projet n'utilise aucune image du jeu.
