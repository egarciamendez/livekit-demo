"""Unit tests never reach a model: no signal classifier from the environment."""

import pytest


@pytest.fixture(autouse=True)
def _no_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SIGNAL_MODEL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
