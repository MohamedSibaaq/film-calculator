#!/usr/bin/env bash
# Preview by default. Run only after the image-based deployment is healthy.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
apply=false
legacy=''
purge=''
usage() {
    echo 'Usage: cleanup-legacy.sh --legacy-dir /opt/film-calculator [--apply]'
    echo '       cleanup-legacy.sh --purge-backup legacy-YYYYMMDDTHHMMSSZ [--apply]'
}
while (( $# )); do
    case "$1" in
        --apply) apply=true; shift ;;
        --legacy-dir) legacy="${2:?Missing legacy directory}"; shift 2 ;;
        --purge-backup) purge="${2:?Missing backup name}"; shift 2 ;;
        --help) usage; exit 0 ;;
        *) usage >&2; exit 1 ;;
    esac
done
[[ $EUID -eq 0 ]] || { echo 'Run with sudo, including for preview.' >&2; exit 1; }
[[ -n "$legacy" && -z "$purge" || -z "$legacy" && -n "$purge" ]] || { usage; exit 1; }
exec 9>/run/lock/film-calculator-deploy.lock
flock -w 180 9 || exit 1
backup_root=/var/backups/film-calculator
if [[ -n "$purge" ]]; then
    [[ "$purge" =~ ^legacy-[0-9]{8}T[0-9]{6}Z$ ]] || exit 1
    target="$backup_root/$purge"
    [[ -d "$target" && ! -L "$target" && ! -L "$backup_root" ]] || exit 1
    [[ "$(stat -c %u "$backup_root")" == 0 ]] || exit 1
    echo "Permanently delete private backup: $target"
    if "$apply"; then
        rm -rf --one-file-system -- "$target"
    else
        echo 'Preview only. Add --apply after checking that credentials/configuration were migrated.'
    fi
    exit 0
fi
[[ ! -L "$legacy" ]] || { echo 'Refusing a symlink.' >&2; exit 1; }
legacy="$(realpath -e -- "$legacy")"
# Only a single application directory under /opt or /srv is eligible.
[[ "$legacy" =~ ^/(opt|srv)/[^/]+$ ]] || exit 1
[[ -d "$legacy/.git" && -f "$legacy/app.py" && -f "$legacy/Dockerfile" ]] || exit 1
grep -q 'app:app' "$legacy/Dockerfile" || exit 1
[[ ! -L "$legacy/Caddyfile" ]] || exit 1
[[ ! -L "$backup_root" ]] || exit 1
cd /etc/film-calculator
# shellcheck disable=SC1091
source ./deploy.env
export DOMAIN PORT
read -r IMAGE < /var/lib/film-calculator/current-image
[[ "$IMAGE" == "$IMAGE_REPOSITORY"@sha256:* ]] || exit 1
[[ "${IMAGE#"$IMAGE_REPOSITORY"@sha256:}" =~ ^[a-f0-9]{64}$ ]] || exit 1
export IMAGE
# Hold the deployment lock to avoid racing a release or rollback.
container="$(docker compose -p film-calculator -f compose.yaml ps -q film-calculator)"
[[ -n "$container" ]] || exit 1
[[ "$(docker inspect --format '{{.Config.Image}}' "$container")" == "$IMAGE" ]] || exit 1
[[ "$(docker inspect --format '{{.State.Health.Status}}' "$container")" == healthy ]] || exit 1
backup="$backup_root/legacy-$(date -u +%Y%m%dT%H%M%SZ)"
[[ ! -e "$backup" ]] || exit 1
echo "Archive the old checkout and its local files to: $backup"
echo "Preserve any Caddyfile at: $legacy/Caddyfile"
echo 'Containers, images, Docker volumes and other applications will not be removed.'
if ! "$apply"; then
    echo 'Preview only. Add --apply after reviewing the paths.'
    exit 0
fi
install -d -m 700 "$backup_root"
[[ "$(stat -c %u "$backup_root")" == 0 ]] || exit 1
chmod 700 "$backup_root"
# Copy the snippet first; a host Caddy import must survive removal of the checkout.
snippet="$(mktemp /etc/film-calculator/legacy-caddy.XXXXXX)"
trap 'rm -f "$snippet"' EXIT
if [[ -f "$legacy/Caddyfile" ]]; then
    cp -- "$legacy/Caddyfile" "$snippet"
fi
mv -- "$legacy" "$backup"
install -d -m 755 "$legacy"
if [[ -s "$snippet" ]]; then
    install -o root -g root -m 644 "$snippet" "$legacy/Caddyfile"
fi
echo 'Old checkout archived. Verify the public HTTPS site before purging the backup.'
echo 'Archiving does not free disk space; --purge-backup removes a reviewed backup later.'
