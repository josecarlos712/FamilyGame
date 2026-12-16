"""Shared fixtures: make ``src`` importable and load the real question types."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from familygame.questions.base import Environment  # noqa: E402
from familygame.questions.registry import TypeRegistry, load_question_types  # noqa: E402


@pytest.fixture(scope="session")
def registry() -> TypeRegistry:
    reg = load_question_types(ROOT / "question_types")
    assert not reg.errors, reg.errors
    return reg


@pytest.fixture
def env() -> Environment:
    return Environment(internet=True, google_maps_api_key="test-key")


@pytest.fixture
def root() -> Path:
    return ROOT


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "picks: keep the star/worst/specialist picking phase on")


@pytest.fixture(autouse=True)
def _no_picks(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Older tests start straight into the first turn: switch the picking phase off unless marked."""
    if request.node.get_closest_marker("picks"):
        return
    from familygame.game import engine

    original = engine.Game.__init__

    def init(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
        original(self, *args, **kwargs)
        self.settings.picks = False

    monkeypatch.setattr(engine.Game, "__init__", init)
