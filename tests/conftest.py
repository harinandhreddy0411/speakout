import pytest

from app.db import LedgerRepository
from app.state_machine import VoiceStateMachine


@pytest.fixture()
def logic_env(tmp_path):
    """A private ledger plus the voice state machine on top of it (no web server needed)."""
    repo = LedgerRepository(str(tmp_path / "ledger.db"))
    return repo, VoiceStateMachine(repo)


@pytest.fixture()
def registry(tmp_path):
    from app.sessions import SessionRegistry

    return SessionRegistry(str(tmp_path / "data"), ttl_seconds=1800, max_visitors=50, new_per_ip_per_minute=10_000)


@pytest.fixture()
def api_env(registry, monkeypatch):
    """A real HTTP test client. Returns (repo, fsm, client) for the client's own private session."""
    from fastapi.testclient import TestClient

    import app.main as main_module
    from app.limits import SlidingWindowLimiter

    monkeypatch.setattr(main_module, "registry", registry)
    monkeypatch.setattr(
        main_module, "LIMITERS", {name: SlidingWindowLimiter(10_000, 60) for name in main_module.LIMITERS}
    )
    client = TestClient(main_module.app)
    client.get("/health")  # the very first response hands out the private session cookie
    visitor = registry.get_or_create(client.cookies.get("speakout_sid"), "testclient")
    return visitor.repo, visitor.fsm, client
