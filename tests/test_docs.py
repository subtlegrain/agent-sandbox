"""Every code file must have a page in docs/ that explains it."""

from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_every_code_file_is_explained() -> None:
    missing = [
        path.name
        for path in (ROOT / "src").rglob("*.py")
        if path.name != "__init__.py" and not (ROOT / "docs" / f"{path.stem}.md").exists()
    ]
    assert not missing, f"write a page in docs/ for: {missing}"
