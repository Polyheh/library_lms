# Лабораторная работа №8: Elastic observability и SIEM

## Схема

- `lms-app` (`192.168.56.10`) запускает Library LMS, PostgreSQL и Filebeat.
- `lms-monitoring` (`192.168.56.30`) запускает Elasticsearch, Kibana, Metricbeat и Filebeat.
- Metricbeat на обеих машинах собирает CPU, память, диски, файловые системы, сеть, процессы и uptime. Metricbeat на `lms-monitoring` также забирает метрики приложения с `http://192.168.56.10:18000/metrics`.
- Filebeat отправляет JSON-журналы Docker-контейнеров и системные журналы аутентификации обеих машин в Elasticsearch.
- Kibana используется для просмотра журналов, метрик, создания dashboard и правила обнаружения.

Elasticsearch доступен только на host-only IP машины мониторинга. Kibana также привязана к host-only интерфейсу. Elasticsearch требует парольную аутентификацию; Beats используют отдельную учётную запись `lms_ingest` с правами записи в свои индексы. `elastic` нужен только для первоначальной настройки Elasticsearch и входа администратора в Kibana.

## Настройка секретов

Секреты в репозиторий не добавляются. В Ansible Vault должны быть заданы:

- `inventories/monitoring/group_vars/all/vault.yml`: `vault_become_password`, `elasticsearch_password`, `kibana_password`, `monitoring_ingest_password`, `vault_admin_ssh_public_key`.
- `inventories/staging/group_vars/all/vault.yml`: `vault_become_password`, `vault_secret_key`, `vault_postgres_password`, `vault_monitoring_ingest_password`, `vault_admin_ssh_public_key`.

`monitoring_ingest_password` в двух Vault-файлах должен совпадать. Используйте случайный уникальный пароль. Убедитесь, что оба `vault.yml` зашифрованы Ansible Vault и игнорируются Git.

## Применение

Из корня репозитория после слияния ветки, содержащей CI/CD изменения:

```bash
make infra-lint
make infra-check ENV=monitoring
make infra-apply ENV=monitoring
make infra-idempotence ENV=monitoring
make infra-check ENV=staging
make infra-apply ENV=staging
make infra-idempotence ENV=staging
```

Мониторинг применяйте первым: приложение отправляет данные на Elasticsearch машины `lms-monitoring`. После настройки staging проверьте, что `/metrics` отвечает и в Kibana появились документы обоих типов — `metricbeat-*` и `filebeat-library-lms-*`.

## Приложение: метрики и структурированные журналы

`GET /metrics` отдаёт формат Prometheus. В нём есть:

- число запросов по HTTP-методу, шаблону маршрута и статусу;
- гистограмма времени ответа;
- `library_lms_app_up` — состояние процесса приложения;
- число книг, активных броней и ожидающих читателей;
- `library_lms_business_data_available` — удалось ли получить предметные показатели из PostgreSQL.

Счётчики и гистограмма исключают `/metrics`, чтобы опрос агента не менял показатели пользовательского трафика. Путь берётся из шаблона FastAPI-маршрута, а не из URL с параметрами.

Журнал каждого запроса — отдельный JSON-объект со временем UTC, уровнем, событием, request ID, методом, маршрутом, кодом ответа, результатом и временем выполнения. Поля `event`, `http`, `url` представлены ECS-совместимыми объектами (`event.action`, `http.request.id`, `http.response.status_code`, `url.path`), чтобы Filebeat не конфликтовал с зарезервированной ECS-схемой. В лог не попадают query string, заголовки, тело запроса, пароль или токен. Uvicorn access log выключен, чтобы он не записывал полный URL.

## Dashboard в Kibana

1. Откройте `http://192.168.56.30:5601` из host-only сети и войдите пользователем `elastic`.
2. В **Stack Management → Data Views** создайте data view `metricbeat-*`, выберите `@timestamp`.
3. Создайте второй data view `filebeat-library-lms-*`, также с `@timestamp`.
4. Создайте dashboard `Library LMS` и добавьте Lens-панели CPU, памяти, диска и uptime из `metricbeat-*`, группируя по `host.name`, чтобы сравнить обе VM.
5. В **Analytics → Discover** проверьте метрики приложения по `prometheus.*` и JSON-поля журналов `event.action`, `http.request.id`, `http.request.method`, `http.response.status_code`, `url.path`, `event.duration`, `duration_ms`.
6. В dashboard добавьте Lens график `library_lms_http_requests_total`, показатель `library_lms_catalog_books`, число активных броней и ожидающих читателей; добавьте таблицу последних событий из `filebeat-library-lms-*`, отфильтрованную по `event.action:http_request`.
7. Сохраните dashboard. Экспортируйте его из **Stack Management → Saved Objects** в NDJSON и положите экспорт в `observability/kibana/` — так конфигурация панели будет версионироваться в репозитории.

## SIEM-правило

В **Security → Rules → Detection rules → Create new rule → Custom query** создайте правило:

- название: `Повторные неудачные SSH-аутентификации LMS hosts`;
- индекс: `filebeat-library-lms-*`;
- KQL: `event.dataset: "system.auth" and message: "Failed password"`;
- окно выполнения: 5 минут; интервал: 1 минута;
- severity: Medium; risk score: 40;
- группировка: `host.name`.

Оно обнаруживает повторные неудачные SSH-попытки по журналу `auth.log`/`secure`. Для демонстрации выполните несколько неуспешных входов на одну из машин, убедитесь в появлении событий в Discover и срабатывании правила в **Security → Alerts**. Не используйте настоящий пароль в демонстрационной команде.

## Диагностика и восстановление

На машине мониторинга:

```bash
sudo docker compose --env-file /opt/library-lms-monitoring/.env \
  --file /opt/library-lms-monitoring/compose.yml ps
sudo docker compose --env-file /opt/library-lms-monitoring/.env \
  --file /opt/library-lms-monitoring/compose.yml logs --tail=100 elasticsearch kibana metricbeat filebeat
curl -fsS http://127.0.0.1:9200/
curl -fsS http://127.0.0.1:5601/api/status
df -h
free -h
```

Команды `curl` к Elasticsearch без credentials должны получить отказ аутентификации; для защищённой проверки используйте пароль из Vault, не помещая его в историю shell. На машине приложения проверьте `docker compose ps`, `docker compose logs --tail=100 library-lms filebeat`, `curl -fsS http://127.0.0.1:18000/health`, `/version` и `/metrics`.

Для сбоя приложения сначала проверьте healthcheck и PostgreSQL, затем журналы приложения и статусы HTTP в Kibana. Для отсутствующих метрик проверьте доступность `/metrics` с машины мониторинга, затем журнал Metricbeat. Для отсутствующих журналов проверьте Filebeat и свободное место. Перезапуск сервиса выполняйте после фиксации причины и текущих журналов; данные Elasticsearch хранятся в named volume `library_lms_elasticsearch_data`.

Не удаляйте этот volume при обычном перезапуске или пересоздании контейнера. Восстановление из snapshot следует сначала отработать на отдельном тестовом volume: удаление volume Elasticsearch удалит индексированные журналы и метрики.
