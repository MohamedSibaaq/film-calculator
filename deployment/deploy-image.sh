#!/usr/bin/env bash
# Root-owned forced-command target. Never execute client-supplied shell text.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
[[ $EUID -eq 0 && $# -eq 1 ]] || exit 1
cd /etc/film-calculator
# Both config and compose.yaml MUST be owned by root and not deploy-user writable.
# shellcheck disable=SC1091
source ./deploy.env
: "${IMAGE_REPOSITORY:?}" "${DOMAIN:?}" "${PORT:?}"
[[ "$IMAGE_REPOSITORY" =~ ^ghcr.io/[a-z0-9._-]+/[a-z0-9._-]+$ ]] || exit 1
[[ "$PORT" =~ ^[0-9]{1,5}$ ]] && (( PORT >= 1 && PORT <= 65535 )) || exit 1
[[ "$1" == "$IMAGE_REPOSITORY"@sha256:* ]] || exit 1
digest="${1#"$IMAGE_REPOSITORY"@sha256:}"
[[ "$digest" =~ ^[a-f0-9]{64}$ ]] || exit 1
export DOMAIN PORT IMAGE="$1"
exec 9>/run/lock/film-calculator-deploy.lock
flock -w 180 9 || exit 1
state=/var/lib/film-calculator
install -d -m 700 "$state"
# Detailed logs remain on the server, never in public Actions output.
exec 3>&1
exec >> /var/log/film-calculator-deploy.log 2>&1
compose() { docker compose --project-name film-calculator --file compose.yaml "$@"; }
previous=''
if [[ -s "$state/current-image" ]]; then
    read -r previous < "$state/current-image"
    [[ "$previous" == "$IMAGE_REPOSITORY"@sha256:* ]] || exit 1
    [[ "${previous#"$IMAGE_REPOSITORY"@sha256:}" =~ ^[a-f0-9]{64}$ ]] || exit 1
fi
if ! compose pull --quiet; then
    echo 'Image pull failed; running deployment was not changed.' >&3
    exit 1
fi
if compose up -d --wait --wait-timeout 120 --pull never; then
    if [[ -n "$previous" && "$previous" != "$IMAGE" ]]; then
        printf '%s\n' "$previous" > "$state/previous-image"
    fi
    printf '%s\n' "$IMAGE" > "$state/current-image.tmp"
    mv "$state/current-image.tmp" "$state/current-image"
    echo 'Deployment healthy.' >&3
else
    if [[ -n "$previous" ]]; then
        export IMAGE="$previous"
        if compose up -d --wait --wait-timeout 120 --pull never; then
            echo 'Deployment failed; previous image restored.' >&3
        else
            echo 'Deployment and rollback failed; inspect server logs.' >&3
        fi
    else
        echo 'Initial deployment failed; no previous image is recorded.' >&3
    fi
    exit 1
fi
