import pytest

from app import main

pytestmark = pytest.mark.unit


@pytest.mark.requirement("CD-06")
def test_version_endpoint_reports_deployed_image_tag(monkeypatch):
    monkeypatch.setattr(main, "APP_VERSION", "0123456789abcdef")

    assert main.version() == {
        "service": "library-lms",
        "version": "0123456789abcdef",
    }
