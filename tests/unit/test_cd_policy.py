from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = PROJECT_ROOT / ".github" / "workflows" / "deploy-staging.yml"
COMPOSE = PROJECT_ROOT / "deploy" / "compose.staging.yml"
DEPLOY = PROJECT_ROOT / "deploy" / "deploy.sh"
SMOKE = PROJECT_ROOT / "deploy" / "smoke_test.sh"
SETUP = PROJECT_ROOT / "deploy" / "setup_staging.sh"


@pytest.mark.requirement("CD-01")
def test_staging_uses_published_image_without_building():
    compose = COMPOSE.read_text(encoding="utf-8")

    assert "image: ${IMAGE_REPOSITORY" in compose
    assert "${IMAGE_TAG" in compose
    assert "pull_policy: always" in compose
    assert "build:" not in compose


@pytest.mark.requirement("CD-02")
def test_automatic_deployment_accepts_only_successful_main_ci():
    workflow = WORKFLOW.read_text(encoding="utf-8")

    assert "workflow_run:" in workflow
    assert "github.event.workflow_run.conclusion == 'success'" in workflow
    assert "github.event.workflow_run.head_branch == 'main'" in workflow
    assert "github.event.workflow_run.head_sha" in workflow


@pytest.mark.requirement("CD-03")
def test_deployments_are_serialized_and_use_dedicated_runner():
    workflow = WORKFLOW.read_text(encoding="utf-8")

    assert "group: library-lms-staging-deployment" in workflow
    assert "cancel-in-progress: false" in workflow
    assert "library-lms-staging" in workflow
    assert "environment: staging" in workflow


@pytest.mark.requirement("CD-04")
def test_release_is_accepted_only_after_version_and_scenario_checks():
    deploy = DEPLOY.read_text(encoding="utf-8")
    smoke = SMOKE.read_text(encoding="utf-8")

    assert "--no-build" in deploy
    assert 'docker pull "$image_repository:$image_tag"' in deploy
    assert '"$base_url/health"' in smoke
    assert '"$base_url/version"' in smoke
    assert '"$base_url/api/v1/books?limit=1"' in smoke
    assert "expected_version" in smoke


@pytest.mark.requirement("CD-05")
def test_failed_release_restores_current_and_manual_rollback_exists():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    deploy = DEPLOY.read_text(encoding="utf-8")

    assert "restore_current_release" in deploy
    assert "выпуск отклонён" in deploy
    assert "inputs.action == 'rollback'" in workflow
    assert "bash deploy/rollback.sh" in workflow


@pytest.mark.requirement("CD-07")
def test_staging_runner_uses_dedicated_deployment_account():
    setup = SETUP.read_text(encoding="utf-8")

    assert 'deploy_user="${DEPLOY_USER:-lmsdeploy}"' in setup
    assert "useradd --create-home" in setup
    assert 'usermod --append --groups docker "$deploy_user"' in setup


@pytest.mark.requirement("CD-08")
def test_release_state_changes_only_after_smoke_check():
    deploy = DEPLOY.read_text(encoding="utf-8")

    smoke_position = deploy.rindex('bash "$script_directory/smoke_test.sh"')
    accept_position = deploy.index('mv -- "$candidate_release" "$current_release"')
    assert smoke_position < accept_position
