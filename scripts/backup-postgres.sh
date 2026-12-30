#!/bin/sh
set -eu

destination=${1:-"backups/careerpilot-$(date -u +%Y%m%dT%H%M%SZ).dump"}
destination_directory=$(dirname "$destination")
umask 077
mkdir -p "$destination_directory"
if [ -e "$destination" ]; then
  echo "Backup destination already exists." >&2
  exit 1
fi

temporary="${destination}.tmp.$$"
trap 'rm -f "$temporary"' EXIT HUP INT TERM
docker compose exec -T postgres pg_dump -U careerpilot -Fc careerpilot > "$temporary"
test -s "$temporary"
mv "$temporary" "$destination"
trap - EXIT HUP INT TERM
printf 'Database backup written to %s\n' "$destination"
