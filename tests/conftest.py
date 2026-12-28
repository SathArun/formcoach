import pytest

from formcoach import tracking

real_glimpse = tracking.glimpse


@pytest.fixture(autouse=True)
def private_history(tmp_path, monkeypatch):
    """Tests must never touch the real progress file."""
    monkeypatch.setenv("FORMCOACH_HOME", str(tmp_path / "home"))


@pytest.fixture(autouse=True)
def no_glimpse(monkeypatch):
    """The generated clips show no person, so skip the quick look at the video unless a test provides one."""
    import numpy as np

    monkeypatch.setattr(tracking, "glimpse", lambda path, first, last, count=24: np.full((count, 33, 4), np.nan))
