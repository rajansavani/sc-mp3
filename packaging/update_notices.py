"""Put the versions that a new uv.lock changed into THIRD_PARTY_NOTICES.md.

Usage: python packaging/update_notices.py <old uv.lock> <new uv.lock> [--notices <file>]
It prints each changed package as a Markdown list item, which engine-bump.yml puts in its pull
request. It uses only the standard library, since it runs before anything is installed.
"""

import argparse
import re
import sys
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

NOTICES_PATH = Path(__file__).resolve().parents[1] / "THIRD_PARTY_NOTICES.md"
# A row of the Python packages table: the name, the version, then the license.
ROW = re.compile(r"^\| (?P<name>[^|\r\n]+) \| (?P<version>[^|\r\n]+) \| ", re.MULTILINE)


@dataclass(frozen=True)
class Change:
    """A package whose locked versions changed. A package that isn't locked has none."""

    name: str
    before: tuple[str, ...]
    after: tuple[str, ...]


def normalized(name: str) -> str:
    """The name as uv.lock spells it, so clr_loader and clr-loader are the same package."""
    return re.sub(r"[-_.]+", "-", name).lower()


def locked_versions(lock: Path) -> dict[str, tuple[str, ...]]:
    """Every package in a uv.lock with its versions. One can have several, for different systems."""
    found: dict[str, set[str]] = {}
    for package in tomllib.loads(lock.read_text(encoding="utf-8"))["package"]:
        found.setdefault(package["name"], set()).add(package.get("version", "?"))
    return {name: tuple(sorted(versions)) for name, versions in found.items()}


def changed_packages(old_lock: Path, new_lock: Path) -> list[Change]:
    """The packages whose versions differ between two lock files, by name."""
    before, after = locked_versions(old_lock), locked_versions(new_lock)
    return [
        Change(name, before.get(name, ()), after.get(name, ()))
        for name in sorted(before.keys() | after.keys())
        if before.get(name) != after.get(name)
    ]


def update_rows(notices: str, changes: Sequence[Change]) -> str:
    """The notices with the new version in the row of each changed package."""
    # A removed package, or one with several versions, needs a person to decide on its row.
    versions = {change.name: change.after[0] for change in changes if len(change.after) == 1}

    def new_row(row: re.Match[str]) -> str:
        version = versions.get(normalized(row["name"]), row["version"])
        return f"| {row['name']} | {version} | "

    return ROW.sub(new_row, notices)


def describe(change: Change, notices: str) -> str:
    """One change as a list item, saying what its notice still needs from a person."""
    before, after = (", ".join(versions) or "none" for versions in (change.before, change.after))
    line = f"- {change.name}: {before} to {after}"
    if change.name not in {normalized(row["name"]) for row in ROW.finditer(notices)}:
        return f"{line}. It has no row in THIRD_PARTY_NOTICES.md, so add one if the app bundles it."
    if len(change.after) != 1:
        return f"{line}. Update its row in THIRD_PARTY_NOTICES.md by hand."
    return line


def main(argv: Sequence[str] | None = None) -> int:
    """Update the notices file and print the changes, returning the exit code."""
    parser = argparse.ArgumentParser(description="Update THIRD_PARTY_NOTICES.md from a new lock.")
    parser.add_argument("old_lock", type=Path)
    parser.add_argument("new_lock", type=Path)
    parser.add_argument("--notices", type=Path, default=NOTICES_PATH)
    args = parser.parse_args(argv)
    changes = changed_packages(args.old_lock, args.new_lock)
    # newline="" keeps the file's own line endings.
    with args.notices.open(encoding="utf-8", newline="") as file:
        notices = file.read()
    with args.notices.open("w", encoding="utf-8", newline="") as file:
        file.write(update_rows(notices, changes))
    for change in changes:
        print(describe(change, notices))
    return 0


if __name__ == "__main__":
    sys.exit(main())
