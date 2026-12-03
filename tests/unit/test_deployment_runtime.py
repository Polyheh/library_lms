import os
import stat
import subprocess
import textwrap
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEPLOY_SCRIPT = PROJECT_ROOT / "deploy" / "deploy.sh"
ROLLBACK_SCRIPT = PROJECT_ROOT / "deploy" / "rollback.sh"


def _executable(path: Path, content: str) -> None:
    path.write_text(textwrap.dedent(content), encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _fake_runtime(tmp_path: Path, version: str) -> dict[str, str]:
    binary_directory = tmp_path / "bin"
    binary_directory.mkdir(exist_ok=True)
    _executable(
        binary_directory / "docker",
        """
        #!/usr/bin/env bash
        set -eu
        if [[ "$1" == compose && " $* " == *" ps "* ]]; then
            printf 'library-lms\npostgres\n'
        fi
        """,
    )
    _executable(
        binary_directory / "curl",
        """
        #!/usr/bin/env bash
        set -eu
        url="${*: -1}"
        case "$url" in
            */health)
                printf '{"status":"ok","service":"library-lms","database":"ok"}'
                ;;
            */version)
                printf '{"service":"library-lms","version":"%s"}' "$FAKE_VERSION"
                ;;
            */api/v1/books?limit=1)
                printf '[]'
                ;;
            *)
                exit 22
                ;;
        esac
        """,
    )
    environment = os.environ.copy()
    environment.update(
        {
            "DEPLOY_DIR": str(tmp_path / "staging"),
            "FAKE_VERSION": version,
            "PATH": f"{binary_directory}:{environment['PATH']}",
            "STAGING_URL": "http://staging.test:18000",
        }
    )
    return environment


def _prepare_settings(tmp_path: Path) -> Path:
    deploy_directory = tmp_path / "staging"
    deploy_directory.mkdir()
    (deploy_directory / ".env").write_text(
        "\n".join(
            (
                "IMAGE_REPOSITORY=example/library-lms",
                "APP_PORT=18000",
                "SECRET_KEY=test-only-secret-with-at-least-32-characters",
                "POSTGRES_DB=lms_staging",
                "POSTGRES_USER=lms_staging",
                "POSTGRES_PASSWORD=test-password",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    return deploy_directory


@pytest.mark.requirement("CD-09")
def test_deploy_records_current_and_previous_release(tmp_path):
    deploy_directory = _prepare_settings(tmp_path)

    first = subprocess.run(
        ["bash", str(DEPLOY_SCRIPT), "release-one"],
        env=_fake_runtime(tmp_path, "release-one"),
        check=False,
    )
    second = subprocess.run(
        ["bash", str(DEPLOY_SCRIPT), "release-two"],
        env=_fake_runtime(tmp_path, "release-two"),
        check=False,
    )

    assert first.returncode == 0
    assert second.returncode == 0
    assert (deploy_directory / "current-release.env").read_text() == ("IMAGE_TAG=release-two\n")
    assert (deploy_directory / "previous-release.env").read_text() == ("IMAGE_TAG=release-one\n")


@pytest.mark.requirement("CD-10")
def test_failed_smoke_does_not_accept_candidate(tmp_path):
    deploy_directory = _prepare_settings(tmp_path)
    current_release = deploy_directory / "current-release.env"
    current_release.write_text("IMAGE_TAG=stable-release\n", encoding="utf-8")

    result = subprocess.run(
        ["bash", str(DEPLOY_SCRIPT), "broken-release"],
        env=_fake_runtime(tmp_path, "wrong-version"),
        check=False,
    )

    assert result.returncode == 1
    assert current_release.read_text() == "IMAGE_TAG=stable-release\n"


@pytest.mark.requirement("CD-11")
def test_deploy_rejects_missing_settings_and_invalid_tag(tmp_path):
    environment = os.environ.copy()
    environment["DEPLOY_DIR"] = str(tmp_path)

    invalid_tag = subprocess.run(
        ["bash", str(DEPLOY_SCRIPT), "invalid/tag"],
        env=environment,
        check=False,
    )
    missing_settings = subprocess.run(
        ["bash", str(DEPLOY_SCRIPT), "valid-tag"],
        env=environment,
        check=False,
    )
    missing_rollback = subprocess.run(
        ["bash", str(ROLLBACK_SCRIPT)],
        env=environment,
        check=False,
    )

    assert invalid_tag.returncode == 2
    assert missing_settings.returncode == 2
    assert missing_rollback.returncode == 2
