#!/bin/bash
# Copy the server Pi's nightly backup to this machine, then try restoring it (stage 17).
#   server/tools/pull-backup.sh [pi@apple-pi-server] [~/sentinel-backup-pi]
# The Pi makes the backup itself (sentinel-backup.timer, 03:30); this machine pulls it over Tailscale, so the
# Pi needs no way into this machine. Nothing is deleted here, so a mistake on the Pi can't empty this copy.
# Run nightly by launchd with tools/tech.applepie.pull-backup.plist (it catches up after the Mac was asleep).
set -euo pipefail
host=${1:-pi@apple-pi-server}
dest=${2:-$HOME/sentinel-backup-pi}
here=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$dest"
echo "$(date '+%F %T') pulling $host:sentinel-backup/ to $dest"
rsync -a --timeout=120 "$host:sentinel-backup/" "$dest/"
# Keep the 30 newest snapshots here (the Pi keeps 14); photos are kept.
ls -1 "$dest"/sentinel-*.db | sort -r | tail -n +31 | while read -r old; do rm -f "$old"; done
newest=$(ls -1 "$dest"/sentinel-*.db | sort | tail -1)
age_h=$(( ($(date +%s) - $(stat -f %m "$newest" 2>/dev/null || stat -c %Y "$newest")) / 3600 ))
[ "$age_h" -le 36 ] || echo "warning: the newest snapshot, $(basename "$newest"), is ${age_h} h old: is the Pi's timer running?"
cd "$here" && .venv/bin/sentinel-server try-restore "$dest"
