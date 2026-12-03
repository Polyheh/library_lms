#!/usr/bin/env bash
set -Eeuo pipefail

script_directory="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
deploy_directory="${DEPLOY_DIR:-/opt/library-lms-staging}"
previous_release="$deploy_directory/previous-release.env"

test -f "$previous_release" || {
    echo "Предыдущий принятый релиз не найден: $previous_release" >&2
    exit 2
}

previous_tag="$(sed -n 's/^IMAGE_TAG=//p' "$previous_release")"
test -n "$previous_tag" || {
    echo "IMAGE_TAG отсутствует в $previous_release" >&2
    exit 2
}

echo "Ручной rollback на $previous_tag"
exec bash "$script_directory/deploy.sh" "$previous_tag"
