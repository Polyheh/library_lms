# ЛР6. Continuous Delivery в staging

## Архитектура

GitHub-hosted runners выполняют CI, собирают один Docker-образ, проверяют его и
публикуют в Docker Hub с тегом полного commit SHA. Отдельный self-hosted runner
работает непосредственно на staging VM под учетной записью `lmsdeploy`. Он не
собирает приложение, а получает уже принятый образ из registry.

```text
main → CI → Docker Hub:<SHA> → self-hosted runner → staging → smoke checks
```

Self-hosted runner устанавливает исходящее HTTPS-соединение с GitHub. Поэтому
staging VM не требуется публичный SSH или входящее соединение из интернета.

## 1. Подготовка staging VM

На Ubuntu VM должны быть установлены Docker Engine и Compose plugin. Из клона
репозитория выполните:

```bash
sudo bash deploy/setup_staging.sh
```

Скрипт создает отдельного пользователя `lmsdeploy`, добавляет его в группу
`docker` и готовит каталог `/opt/library-lms-staging`. Членство в группе
`docker` фактически предоставляет административные возможности, поэтому эта
учетная запись используется только для deployment и не предназначена для
интерактивной работы пользователей приложения.

Создайте настройки отдельно от Git и Docker-образа:

```bash
sudo -u lmsdeploy cp deploy/staging.env.example /opt/library-lms-staging/.env
sudo -u lmsdeploy chmod 600 /opt/library-lms-staging/.env
sudo -u lmsdeploy nano /opt/library-lms-staging/.env
```

Обязательно замените `IMAGE_REPOSITORY`, `SECRET_KEY` и пароль PostgreSQL.
Файл `/opt/library-lms-staging/.env` не копируется в образ и не сохраняется как
GitHub artifact.

## 2. Установка self-hosted runner

В GitHub откройте:

```text
Settings → Actions → Runners → New self-hosted runner → Linux → x64
```

Команды загрузки runner берите с этой страницы: GitHub выдает актуальную
версию, checksum и одноразовый registration token. Выполняйте их в отдельном
каталоге от пользователя `lmsdeploy`:

```bash
sudo -iu lmsdeploy
mkdir -p ~/actions-runner
cd ~/actions-runner
# Выполнить показанные GitHub команды download и tar.
./config.sh \
  --url https://github.com/Tovpeko-Nina/library_lms \
  --token ONE_TIME_TOKEN \
  --name lms-staging \
  --labels library-lms-staging \
  --unattended
exit
```

Установите runner как systemd-службу именно от deployment-пользователя:

```bash
cd /home/lmsdeploy/actions-runner
sudo ./svc.sh install lmsdeploy
sudo ./svc.sh start
sudo ./svc.sh status
```

В GitHub runner должен отображаться как `Idle` и иметь labels:

```text
self-hosted, Linux, X64, library-lms-staging
```

Не запускайте на этом runner workflows из недоверенных fork Pull Request:
self-hosted runner имеет доступ к Docker и staging-настройкам.

## 3. GitHub Environment

Создайте environment:

```text
Settings → Environments → New environment → staging
```

Deployment уже ограничен успешным workflow `CI` для ветки `main`. При
необходимости можно добавить required reviewer: тогда автоматический workflow
остановится перед deployment и продолжится после ручного подтверждения.

## 4. Автоматический выпуск

После успешного завершения `CI` в `main` workflow `Deploy staging` получает
`workflow_run.head_sha`. Это тот же тег, который job `Publish SHA image`
отправил в Docker Hub.

Deployment выполняет:

1. `docker pull` конкретного SHA-тега;
2. проверку Compose-конфигурации и обязательных переменных;
3. запуск `docker compose up --no-build`;
4. миграции в startup-команде приложения;
5. ожидание healthcheck обоих контейнеров;
6. `/health`, `/version` и запрос каталога;
7. фиксацию тега в `current-release.env` только после успешных проверок.

## 5. Ручной deployment конкретного тега

```text
Actions → Deploy staging → Run workflow
action: deploy
image_tag: полный SHA-тег из Docker Hub
```

Эквивалентная команда непосредственно на staging VM:

```bash
sudo -u lmsdeploy \
  DEPLOY_DIR=/opt/library-lms-staging \
  bash deploy/deploy.sh FULL_SHA_TAG
```

## 6. Rollback

Через GitHub:

```text
Actions → Deploy staging → Run workflow → action: rollback
```

Локально на staging VM:

```bash
sudo -u lmsdeploy \
  DEPLOY_DIR=/opt/library-lms-staging \
  bash deploy/rollback.sh
```

`previous-release.env` содержит предыдущий принятый тег. Rollback повторно
выполняет pull, запуск без сборки и полный smoke-check.

## 7. Проверки отказов для защиты

- **Неверный тег:** ручной deployment с несуществующим SHA завершается на
  `docker pull`; работающий release не изменяется.
- **Отсутствующая переменная:** временно убрать обязательную строку из
  серверного `.env`; deployment остановится до изменения контейнеров.
- **Неуспешный healthcheck:** развернуть тестовый образ с ошибкой startup;
  `compose up --wait` завершится ошибкой, затем восстановится текущий release.
- **Приложение запущено, но сценарий сломан:** `/health` может вернуть 200, но
  запрос `/api/v1/books?limit=1` остановит приемку и вызовет возврат.
- **Registry недоступен:** блокировка сети или неверный `IMAGE_REPOSITORY`
  приводит к ошибке pull до переключения release.
- **Ручной возврат:** выбрать `rollback` и сверить `/version` с предыдущим SHA.

Deployment считается успешным только после строки:

```text
Staging-релиз принят: <repository>:<tag>
```
