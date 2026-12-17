# ЛР7: управление конфигурацией с Ansible

Ansible приводит чистую Ubuntu-машину к заданному состоянию: устанавливает пакеты и Docker,
создаёт непривилегированного пользователя, настраивает UFW, формирует конфигурацию из шаблонов,
скачивает опубликованный SHA-образ и проверяет `/health` и `/version`.

## Параметры и окружения

- inventory хранит адрес и SSH-пользователя узла;
- `group_vars/all.yml` хранит общие для окружения несекретные параметры;
- host variables добавляются в `host_vars/<host>.yml`, только когда значение уникально для узла;
- `vault.yml` хранит секреты и исключён из Git;
- staging и production имеют отдельные inventory и параметры.

Создание секретов staging:

```bash
cd ansible
cp inventories/staging/group_vars/all/vault.yml.example /tmp/lms-vault.yml
ansible-vault encrypt /tmp/lms-vault.yml \
  --output inventories/staging/group_vars/all/vault.yml
rm /tmp/lms-vault.yml
```

## Запуск

```bash
make setup
make infra-install
make infra-lint
make infra-check ENV=staging
make infra-apply ENV=staging
make infra-idempotence ENV=staging
```

Первый запуск имеет `changed > 0`. Повторный запуск с теми же входными данными должен завершиться
с `changed=0`. Для демонстрации восстановления drift вручную измените, например, порт в
`/opt/library-lms-staging/compose.yml`, затем повторите `make infra-apply ENV=staging`: шаблон
будет восстановлен, а сервис снова проверен.

## Политика инфраструктурного кода

- PostgreSQL не публикуется на хосте;
- открываются только SSH и порт приложения из заданных сетей;
- приложение запускается непривилегированным пользователем с минимальными capabilities;
- root/password SSH отключены, административный ключ управляется через Vault;
- произвольные `shell`/`command` задачи запрещены без документированного обоснования;
- секреты допускаются только в Ansible Vault или защищённых переменных CI;
- изменения `ansible/`, шаблонов и workflow требуют Code Owner review;
- каждый playbook обязан быть повторяемым и завершаться проверкой работающего приложения.
