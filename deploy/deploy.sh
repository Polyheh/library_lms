#!/usr/bin/env bash
set -Eeuo pipefail

image_tag="${1:?Использование: deploy.sh IMAGE_TAG}"
if [[ ! "$image_tag" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ ]]; then
    echo "Недопустимый Docker tag: $image_tag" >&2
    exit 2
fi

script_directory="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
compose_file="$script_directory/compose.staging.yml"
deploy_directory="${DEPLOY_DIR:-/opt/library-lms-staging}"
settings_file="$deploy_directory/.env"
current_release="$deploy_directory/current-release.env"
previous_release="$deploy_directory/previous-release.env"
project_name="${DEPLOY_PROJECT_NAME:-library-lms-staging}"

test -d "$deploy_directory" || {
    echo "Каталог deployment не найден: $deploy_directory" >&2
    exit 2
}
test -f "$settings_file" || {
    echo "Настройки staging не найдены: $settings_file" >&2
    exit 2
}

for variable in IMAGE_REPOSITORY SECRET_KEY POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD; do
    grep -Eq "^${variable}=.+" "$settings_file" || {
        echo "Обязательная переменная $variable отсутствует в $settings_file" >&2
        exit 2
    }
done

read_setting() {
    sed -n "s/^$1=//p" "$settings_file" | tail -n 1
}

image_repository="$(read_setting IMAGE_REPOSITORY)"
app_port="$(read_setting APP_PORT)"
app_port="${app_port:-18000}"
base_url="${STAGING_URL:-http://127.0.0.1:$app_port}"
candidate_release="$(mktemp "$deploy_directory/.candidate-release.XXXXXX")"
printf 'IMAGE_TAG=%s\n' "$image_tag" > "$candidate_release"
chmod 600 "$candidate_release"

compose_with_release() {
    local release_file="$1"
    shift
    docker compose \
        --project-name "$project_name" \
        --env-file "$settings_file" \
        --env-file "$release_file" \
        --file "$compose_file" \
        "$@"
}

cleanup() {
    rm -f -- "$candidate_release"
}
trap cleanup EXIT

echo "Получение готового образа $image_repository:$image_tag"
docker pull "$image_repository:$image_tag"
compose_with_release "$candidate_release" config --quiet

deploy_candidate() {
    compose_with_release "$candidate_release" pull &&
        compose_with_release "$candidate_release" up \
            --detach --no-build --remove-orphans --wait --wait-timeout 180 &&
        compose_with_release "$candidate_release" ps --status running --services |
            grep -qx 'library-lms' &&
        compose_with_release "$candidate_release" ps --status running --services |
            grep -qx 'postgres' &&
        bash "$script_directory/smoke_test.sh" "$base_url" "$image_tag"
}

restore_current_release() {
    if [[ ! -f "$current_release" ]]; then
        echo "Предыдущего принятого релиза нет; останавливаем неуспешный кандидат." >&2
        compose_with_release "$candidate_release" down --remove-orphans || true
        return 0
    fi

    local previous_tag
    previous_tag="$(sed -n 's/^IMAGE_TAG=//p' "$current_release")"
    echo "Возврат работающего релиза $previous_tag" >&2
    compose_with_release "$current_release" pull &&
        compose_with_release "$current_release" up \
            --detach --no-build --remove-orphans --wait --wait-timeout 180 &&
        bash "$script_directory/smoke_test.sh" "$base_url" "$previous_tag"
}

if ! deploy_candidate; then
    echo "Проверка релиза $image_tag не прошла; выпуск отклонён." >&2
    if ! restore_current_release; then
        echo "КРИТИЧНО: не удалось восстановить предыдущий релиз." >&2
    fi
    exit 1
fi

if [[ -f "$current_release" ]]; then
    cp -- "$current_release" "$previous_release"
    chmod 600 "$previous_release"
fi
mv -- "$candidate_release" "$current_release"
chmod 600 "$current_release"
trap - EXIT

echo "Staging-релиз принят: $image_repository:$image_tag"
