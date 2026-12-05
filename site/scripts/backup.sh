#!/bin/sh
# Sauvegarde la base dans data/backups/ et garde les 14 dernières copies.
set -e
cd "$(dirname "$0")/.."
mkdir -p data/backups
out="data/backups/coach-tft-$(date +%Y%m%d-%H%M%S).sql.gz"
docker compose exec -T db pg_dump -U coach coach | gzip > "$out"
ls -1t data/backups/coach-tft-*.sql.gz | tail -n +15 | xargs -r rm -f
echo "$out"
