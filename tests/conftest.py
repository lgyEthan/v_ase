import pytest


@pytest.fixture(autouse=True)
def clear_editor_sessions():
    from v_ase.session import sessions

    sessions.clear()
    yield
    sessions.clear()


@pytest.fixture
def public_desktop_version():
    """Require every platform to link to the newest *published* desktop assets."""
    from pathlib import Path
    import re
    from v_ase._version import __version__

    root = Path(__file__).resolve().parents[1]
    log = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    if not log.startswith(f"# Changelog\n\n## {__version__} (local preview)\n"):
        return __version__
    published = re.search(r"^## (\d+\.\d+\.\d+)$", log, re.MULTILINE)
    assert published and published[1] != __version__
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert f"{__version__} is a local test build for Windows x64 and Python" in readme
    assert f"Public downloads below are for {published[1]}" in readme
    assert f"/releases/download/v{__version__}/" not in readme
    assert "repository-artifact:" not in (root / "CITATION.cff").read_text(encoding="utf-8")
    return published[1]
