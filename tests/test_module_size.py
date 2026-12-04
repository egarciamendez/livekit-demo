"""House rule: a Python module stays under roughly 300 lines. Beyond that the code is babbling and needs structure:
split it into smaller, stand-alone modules. Counts every line, comments and docstrings included."""

from pathlib import Path

import pytest

MAX_LINES = 300
ROOT = Path(__file__).parents[1]
MODULES = sorted((ROOT / "src").rglob("*.py")) + sorted((ROOT / "tests").rglob("*.py"))
# Modules still over the limit, to be split; this list may only shrink
KNOWN_OVER: set[str] = {"src/agent.py"}


@pytest.mark.parametrize("path", MODULES, ids=lambda p: str(p.relative_to(ROOT)))
def test_module_is_small(path: Path) -> None:
    name = str(path.relative_to(ROOT))
    lines = len(path.read_text(encoding="utf-8").splitlines())
    if name in KNOWN_OVER:
        pytest.xfail(f"{name}: {lines} lines, to be split")
    assert lines <= MAX_LINES, f"{name} has {lines} lines; split it into smaller stand-alone modules"
