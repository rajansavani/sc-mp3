"""Tests for packaging/update_notices.py, which the engine bump runs on its new uv.lock."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "packaging" / "update_notices.py"
NOTICES = (
    "# Third-party notices\n\n"
    "| Package | Version | License |\n"
    "|---|---|---|\n"
    "| clr_loader | 0.3.1 | MIT |\n"
    "| yt-dlp | 2026.11.23 | Unlicense |\n"
    "| yt-dlp-ejs | 0.8.0 | Unlicense, MIT and ISC |\n\n"
    "yt-dlp 2026.11.23 is named here too.\n"
)


def load_script() -> ModuleType:
    """Import the script by its path, since packaging/ isn't a package."""
    spec = importlib.util.spec_from_file_location("scmp3_packaging_update_notices", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


update_notices = load_script()


def write_lock(path: Path, *packages: tuple[str, str]) -> Path:
    """A uv.lock with these names and versions."""
    entries = [
        f'[[package]]\nname = "{name}"\nversion = "{version}"\n' for name, version in packages
    ]
    # An empty list still needs the key that every lock has.
    path.write_text("\n".join(entries) or "package = []\n", encoding="utf-8")
    return path


@pytest.fixture
def notices(tmp_path: Path) -> Path:
    path = tmp_path / "NOTICES.md"
    path.write_bytes(NOTICES.encode())
    return path


def run(notices: Path, before: list[tuple[str, str]], after: list[tuple[str, str]]) -> None:
    old = write_lock(notices.with_name("old.lock"), *before)
    new = write_lock(notices.with_name("new.lock"), *after)
    assert update_notices.main([str(old), str(new), "--notices", str(notices)]) == 0


def test_only_the_rows_of_changed_packages_get_the_new_version(
    notices: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run(
        notices,
        [("clr-loader", "0.3.1"), ("yt-dlp", "2026.11.23"), ("yt-dlp-ejs", "0.8.0")],
        [("clr-loader", "0.3.1"), ("yt-dlp", "2026.12.12"), ("yt-dlp-ejs", "0.9.0")],
    )
    expected = NOTICES.replace("| yt-dlp | 2026.11.23 |", "| yt-dlp | 2026.12.12 |")
    expected = expected.replace("| yt-dlp-ejs | 0.8.0 |", "| yt-dlp-ejs | 0.9.0 |")
    assert notices.read_bytes().decode() == expected
    assert capsys.readouterr().out == (
        "- yt-dlp: 2026.11.23 to 2026.12.12\n- yt-dlp-ejs: 0.8.0 to 0.9.0\n"
    )


def test_a_name_spelled_differently_in_the_lock_still_finds_its_row(notices: Path) -> None:
    run(notices, [("clr-loader", "0.3.1")], [("clr-loader", "0.4.0")])
    assert "| clr_loader | 0.4.0 | MIT |" in notices.read_text(encoding="utf-8")


def test_the_same_lock_changes_nothing(notices: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(notices, [("yt-dlp", "2026.12.12")], [("yt-dlp", "2026.12.12")])
    assert notices.read_bytes() == NOTICES.encode()
    assert capsys.readouterr().out == ""


def test_the_files_line_endings_are_kept(notices: Path) -> None:
    notices.write_bytes(NOTICES.replace("\n", "\r\n").encode())
    run(notices, [("yt-dlp", "2026.11.23")], [("yt-dlp", "2026.12.12")])
    expected = NOTICES.replace("| yt-dlp | 2026.11.23 |", "| yt-dlp | 2026.12.12 |")
    assert notices.read_bytes() == expected.replace("\n", "\r\n").encode()


@pytest.mark.parametrize(
    ("before", "after", "line"),
    [
        (
            [],
            [("new-package", "1.0")],
            "- new-package: none to 1.0. It has no row in THIRD_PARTY_NOTICES.md, "
            "so add one if the app bundles it.",
        ),
        (
            [("yt-dlp-ejs", "0.8.0")],
            [],
            "- yt-dlp-ejs: 0.8.0 to none. Update its row in THIRD_PARTY_NOTICES.md by hand.",
        ),
        (
            [("yt-dlp-ejs", "0.8.0")],
            [("yt-dlp-ejs", "0.8.0"), ("yt-dlp-ejs", "0.9.0")],
            "- yt-dlp-ejs: 0.8.0 to 0.8.0, 0.9.0. "
            "Update its row in THIRD_PARTY_NOTICES.md by hand.",
        ),
    ],
    ids=["a new package", "a removed package", "several versions"],
)
def test_a_change_that_needs_a_person_is_named_and_left_alone(
    notices: Path,
    capsys: pytest.CaptureFixture[str],
    before: list[tuple[str, str]],
    after: list[tuple[str, str]],
    line: str,
) -> None:
    run(notices, before, after)
    assert notices.read_bytes() == NOTICES.encode()
    assert capsys.readouterr().out == f"{line}\n"


@pytest.mark.parametrize("package", ["yt-dlp", "yt-dlp-ejs"])
def test_the_repos_notices_have_a_row_the_engine_bump_can_update(package: str) -> None:
    text = update_notices.NOTICES_PATH.read_text(encoding="utf-8")
    change = update_notices.Change(package, ("1.0",), ("9999.1",))
    updated = update_notices.update_rows(text, [change])
    changed = [line for line in updated.splitlines() if line not in text.splitlines()]
    assert len(changed) == 1
    assert changed[0].startswith(f"| {package} | 9999.1 | ")
