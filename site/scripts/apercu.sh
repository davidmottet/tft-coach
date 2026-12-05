#!/bin/sh
# Aperçu local avec les données d'une installation en service.
#
# Copie la base d'un serveur par SSH dans une base locale à part, puis lance le code de ce dossier dessus.
# Rien n'est modifié sur le serveur : la copie est une simple lecture (pg_dump).
#
#   sh scripts/apercu.sh           copie les données, construit et démarre l'aperçu
#   sh scripts/apercu.sh stop      arrête l'aperçu et efface sa copie des données
#
# Réglages, dans l'environnement ou dans le fichier .apercu.env (qui ne part jamais dans le dépôt) :
#   COACH_REMOTE         la cible SSH du serveur, par exemple moi@mon-serveur
#   COACH_REMOTE_DIR     le dossier « site » de l'installation sur ce serveur
#   COACH_PREVIEW_USER   le compte sous lequel ouvrir l'aperçu, sans mot de passe (sur cette machine seulement)
#   COACH_PREVIEW_PORT   le port local (8012 par défaut)
#
# L'aperçu est un projet Compose séparé, « coach-tft-apercu » : il ne touche ni à la base de développement
# ni au site du port 8010. Sa base est effacée et recopiée à chaque lancement.
# La copie contient les données de tous les comptes du serveur : elle reste sur cette machine.
set -eu
cd "$(dirname "$0")/.."
if [ -f .apercu.env ]; then . ./.apercu.env; fi
PORT="${COACH_PREVIEW_PORT:-8012}"

compose() {
  COMPOSE_FILE=compose.yaml COACH_ENV=local COACH_BIND="127.0.0.1:$PORT" COACH_SOLO_USER="${COACH_PREVIEW_USER:-}" \
    COACH_SIGNUP=0 docker compose -p coach-tft-apercu "$@"
}

if [ "${1:-}" = "stop" ]; then
  compose down -v
  echo "Aperçu arrêté, copie des données effacée."
  exit 0
fi

: "${COACH_REMOTE:?Indique COACH_REMOTE, la cible SSH du serveur, dans .apercu.env}"
: "${COACH_REMOTE_DIR:?Indique COACH_REMOTE_DIR, le dossier site sur le serveur, dans .apercu.env}"
: "${COACH_PREVIEW_USER:?Indique COACH_PREVIEW_USER, le compte à ouvrir, dans .apercu.env}"

dump="$(mktemp)"
trap 'rm -f "$dump"' EXIT

echo "1/4 Copie de la base depuis $COACH_REMOTE"
ssh "$COACH_REMOTE" "cd '$COACH_REMOTE_DIR' && docker compose exec -T db pg_dump -U coach coach" > "$dump"
grep -q "PostgreSQL database dump complete" "$dump" || { echo "La copie est incomplète : arrêt, rien n'a changé ici."; exit 1; }

echo "2/4 Base de l'aperçu vidée et recréée"
compose down -v > /dev/null 2>&1 || true
compose up -d --wait db > /dev/null 2>&1

echo "3/4 Import des données"
compose exec -T db psql -q -v ON_ERROR_STOP=1 -U coach coach < "$dump" > /dev/null

echo "4/4 Construction et démarrage du site (les migrations de cette version s'appliquent à la copie)"
compose up -d --build --wait web > /dev/null 2>&1

echo "Prêt : http://localhost:$PORT, ouvert sous le compte « $COACH_PREVIEW_USER » avec les données copiées à l'instant."
echo "Pour arrêter et effacer la copie : sh scripts/apercu.sh stop"
