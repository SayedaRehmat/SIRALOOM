import importlib

import pytest


@pytest.mark.needs_source
def test_release_build_stamps_platform_and_module_version(monkeypatch):
    import backend.app.platform as platform
    import backend.app.platform.modules as modules

    monkeypatch.setenv("SIRALOOM_RELEASE", "1.0.0-rc2")
    try:
        importlib.reload(platform)
        importlib.reload(modules)
        assert platform.PLATFORM_VERSION == "1.0.0-rc2"
        assert modules.GERMLINE_VARIANT_INTERPRETATION.version == "1.0.0-rc2"
    finally:
        monkeypatch.delenv("SIRALOOM_RELEASE")
        importlib.reload(platform)
        importlib.reload(modules)


def test_source_checkout_reports_development_version(monkeypatch):
    import backend.app.platform as platform

    monkeypatch.delenv("SIRALOOM_RELEASE", raising=False)
    importlib.reload(platform)
    assert platform.PLATFORM_VERSION == "1.0.0-dev"
