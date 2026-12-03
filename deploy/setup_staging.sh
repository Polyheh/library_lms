#!/usr/bin/env bash
set -Eeuo pipefail

if [[ "${EUID}" -ne 0 ]]; then
    echo "Запустите через sudo: sudo bash deploy/setup_staging.sh" >&2
    exit 2
fi

deploy_user="${DEPLOY_USER:-lmsdeploy}"
deploy_directory="${DEPLOY_DIR:-/opt/library-lms-staging}"

if ! id "$deploy_user" >/dev/null 2>&1; then
    useradd --create-home --shell /bin/bash "$deploy_user"
fi

getent group docker >/dev/null || groupadd docker
usermod --append --groups docker "$deploy_user"
install --directory --owner "$deploy_user" --group "$deploy_user" --mode 0750 \
    "$deploy_directory"

echo "Подготовлен пользователь $deploy_user и каталог $deploy_directory."
echo "Далее создайте $deploy_directory/.env с правами 0600 и установите runner."
