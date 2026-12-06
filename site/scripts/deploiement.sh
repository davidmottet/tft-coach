#!/bin/sh
# Mise en ligne autorisée depuis GitHub, tirée par le serveur.
#
# Lancé par cron toutes les quelques minutes, ce script demande à GitHub (API publique, sans jeton) quel
# commit porte le dernier déploiement réussi de l'environnement « production », c'est-à-dire le dernier commit
# approuvé dans le workflow « Déploiement ». S'il diffère de celui qui tourne : sauvegarde, avance du dépôt,
# reconstruction, contrôle de santé. En cas d'échec : retour au commit précédent et alerte.
# Il n'avance jamais que vers l'avant, et seulement vers un commit de la branche principale.
#
# Installer : copier ce script HORS du dépôt (par exemple /usr/local/bin), pour qu'une mise à jour du dépôt
# ne change pas ce que cron lance, écrire le fichier de réglages, puis une ligne de cron :
#   */5 * * * * /usr/local/bin/deploiement.sh /etc/coach-deploiement.conf
#
# Fichier de réglages (lu comme du shell) :
#   DEPOT=proprietaire/depot            dépôt GitHub public
#   SITE=/chemin/du/depot/site          dossier qui contient compose.yaml
#   SAUVEGARDE="sh scripts/backup.sh"   commande de sauvegarde, lancée dans SITE avant toute mise à jour
#   URL_SANTE=https://exemple.org/sante/   (facultatif) adresse publique à contrôler après la mise à jour
#   NTFY_URL=https://ntfy.exemple.org/sujet  (facultatif) où envoyer le résultat ; NTFY_JETON s'il en faut un
#   JOURNAL=/var/log/coach-deploiement.log   (facultatif)
#
# Il faut : git, docker compose, curl, python3, flock.
set -eu

CONF="${1:-/etc/coach-deploiement.conf}"
[ -r "$CONF" ] || { echo "Réglages illisibles : $CONF" >&2; exit 1; }
. "$CONF"
: "${DEPOT:?}" "${SITE:?}" "${SAUVEGARDE:?}"
ENVIRONNEMENT="${ENVIRONNEMENT:-production}"
BRANCHE="${BRANCHE:-main}"
JOURNAL="${JOURNAL:-/var/log/coach-deploiement.log}"
ETAT="${ETAT:-/var/lib/coach-deploiement}"
URL_SANTE="${URL_SANTE:-}"
NTFY_URL="${NTFY_URL:-}"
NTFY_JETON="${NTFY_JETON:-}"

mkdir -p "$ETAT"
exec 9>"$ETAT/verrou"
flock -n 9 || exit 0

dire() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" >> "$JOURNAL"; }
prevenir() { # prevenir <titre> <message> <priorité>
  dire "$1 : $2"
  [ -n "$NTFY_URL" ] || return 0
  if [ -n "$NTFY_JETON" ]; then
    curl -fsS -m 15 -H "Authorization: Bearer $NTFY_JETON" -H "Title: $1" -H "Priority: $3" -d "$2" "$NTFY_URL" >/dev/null 2>&1 || dire "ntfy injoignable"
  else
    curl -fsS -m 15 -H "Title: $1" -H "Priority: $3" -d "$2" "$NTFY_URL" >/dev/null 2>&1 || dire "ntfy injoignable"
  fi
}
api() { curl -fsS -m 20 -H "Accept: application/vnd.github+json" "https://api.github.com/repos/$DEPOT/$1"; }
champ() { python3 -c 'import json,sys
d=json.load(sys.stdin)
print(d[0].get(sys.argv[1],"") if isinstance(d,list) and d else "")' "$1"; }

# 1. Le dernier déploiement de l'environnement, et son dernier état.
rep=$(api "deployments?environment=$ENVIRONNEMENT&per_page=1") || exit 0
id=$(printf %s "$rep" | champ id)
cible=$(printf %s "$rep" | champ sha)
[ -n "$id" ] || exit 0
case "$id" in *[!0-9]*) exit 0;; esac
printf %s "$cible" | grep -Eq '^[0-9a-f]{40}$' || exit 0
etat=$(api "deployments/$id/statuses?per_page=1" | champ state) || exit 0
[ "$etat" = success ] || exit 0

# 2. Rien à faire si ce commit tourne déjà, ou s'il a déjà été écarté.
cd "$SITE"
actuel=$(git rev-parse HEAD)
[ "$cible" = "$actuel" ] && exit 0
[ -f "$ETAT/ecarte" ] && [ "$(cat "$ETAT/ecarte")" = "$cible" ] && exit 0
court=$(printf %s "$cible" | cut -c1-7)
ecarter() { echo "$cible" > "$ETAT/ecarte"; prevenir "Mise en ligne refusée ($court)" "$1" high; exit 0; }

# 3. Garde-fous : dépôt propre, commit de la branche principale, vers l'avant seulement.
git fetch -q origin "$BRANCHE" || { dire "git fetch a échoué"; exit 0; }
[ -z "$(git status --porcelain)" ] || ecarter "Le dépôt du serveur a des modifications locales."
git merge-base --is-ancestor "$cible" "origin/$BRANCHE" || ecarter "Ce commit n'est pas sur la branche $BRANCHE."
git merge-base --is-ancestor "$actuel" "$cible" || ecarter "Ce commit est plus ancien que celui en ligne : le retour arrière se fait à la main."

# 4. Sauvegarde, puis mise à jour.
dire "Mise en ligne de $court (en ligne : $(printf %s "$actuel" | cut -c1-7))"
sh -c "$SAUVEGARDE" >> "$JOURNAL" 2>&1 || ecarter "La sauvegarde a échoué : rien n'a été changé."

sain() {
  i=0
  while [ $i -lt 36 ]; do
    c=$(docker compose ps -q web 2>/dev/null | head -n 1)
    [ -n "$c" ] && [ "$(docker inspect -f '{{.State.Health.Status}}' "$c" 2>/dev/null)" = healthy ] && break
    i=$((i+1)); sleep 5
  done
  [ $i -lt 36 ] || return 1
  [ -z "$URL_SANTE" ] && return 0
  i=0
  while [ $i -lt 12 ]; do
    curl -fsS -m 10 -o /dev/null "$URL_SANTE" && return 0
    i=$((i+1)); sleep 5
  done
  return 1
}

if git merge -q --ff-only "$cible" >> "$JOURNAL" 2>&1 \
   && docker compose up -d --build >> "$JOURNAL" 2>&1 && sain; then
  rm -f "$ETAT/ecarte"
  prevenir "Mise en ligne faite ($court)" "$(git log -1 --format=%s "$cible")" default
  exit 0
fi

# 5. Échec : retour au commit précédent. Les migrations de base déjà appliquées ne sont pas défaites :
# la sauvegarde de l'étape 4 est là pour ça.
echo "$cible" > "$ETAT/ecarte"
git reset -q --hard "$actuel" >> "$JOURNAL" 2>&1 || true
if docker compose up -d --build >> "$JOURNAL" 2>&1 && sain; then
  prevenir "Mise en ligne ÉCHOUÉE ($court)" "Retour au commit précédent : le site répond. Voir $JOURNAL." urgent
else
  prevenir "Mise en ligne ÉCHOUÉE ($court)" "Le retour au commit précédent ne répond pas non plus : à voir tout de suite. Journal : $JOURNAL." urgent
fi
exit 1
