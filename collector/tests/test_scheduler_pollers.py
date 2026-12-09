"""Which pollers the scheduler starts."""

from collector import main
from collector.config import settings


def _names(monkeypatch, reddit: bool) -> set[str]:
    # The scheduler's state file and API client touch /app and the network; neither
    # matters to which pollers it builds.
    monkeypatch.setattr(main, "StateManager", lambda: None)
    monkeypatch.setattr(main, "NewsClient", lambda: None)
    monkeypatch.setattr(settings, "reddit_enabled", reddit)
    return {p.name for p, _ in main.Scheduler()._pollers}


def test_dlnr_is_scheduled(monkeypatch):
    assert "dlnr" in _names(monkeypatch, reddit=False)


def test_reddit_is_off_unless_enabled(monkeypatch):
    assert "reddit" not in _names(monkeypatch, reddit=False)
    assert "reddit" in _names(monkeypatch, reddit=True)
