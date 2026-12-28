import pytest


@pytest.fixture(autouse=True)
def private_history(tmp_path, monkeypatch):
    """Tests must never touch the real progress file."""
    monkeypatch.setenv("FORMCOACH_HOME", str(tmp_path / "home"))
