#!/usr/bin/env bash
set -Eeuo pipefail

base_url="${1:?Использование: smoke_test.sh BASE_URL EXPECTED_VERSION}"
expected_version="${2:?Использование: smoke_test.sh BASE_URL EXPECTED_VERSION}"

health_response="$(curl --fail --silent --show-error --max-time 10 "$base_url/health")"
version_response="$(curl --fail --silent --show-error --max-time 10 "$base_url/version")"
catalog_response="$(
    curl --fail --silent --show-error --max-time 10 \
        "$base_url/api/v1/books?limit=1"
)"

python3 - "$expected_version" "$health_response" "$version_response" \
    "$catalog_response" <<'PY'
import json
import sys

expected_version, health_raw, version_raw, catalog_raw = sys.argv[1:]
health = json.loads(health_raw)
version = json.loads(version_raw)
catalog = json.loads(catalog_raw)

if health != {"status": "ok", "service": "library-lms", "database": "ok"}:
    raise SystemExit(f"Некорректный /health: {health!r}")
if version.get("service") != "library-lms":
    raise SystemExit(f"Некорректный service в /version: {version!r}")
if version.get("version") != expected_version:
    raise SystemExit(
        f"Работает версия {version.get('version')!r}, ожидалась {expected_version!r}"
    )
if not isinstance(catalog, list):
    raise SystemExit(f"Каталог вернул не список: {type(catalog).__name__}")
PY

echo "Smoke-check пройден: контейнер, БД, версия $expected_version и каталог работают."
