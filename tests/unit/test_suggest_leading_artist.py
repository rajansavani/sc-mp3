"""Tests for a known artist at the start of a title without a dash."""

import pytest

from scmp3.core.models import Settings, SourceInfo
from scmp3.core.suggest import suggest


def split(title: str, uploader: str = "Hazy") -> tuple[str, list[str]]:
    """The title and main artists of an upload."""
    source = SourceInfo(kind="soundcloud", id="", url="", title=title, uploader=uploader)
    suggestion = suggest(source, Settings())
    return suggestion.base_title, suggestion.main_artists


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("nettspend paper moon", ("paper moon", ["Nettspend"])),
        ("Juice WRLD ~ Paper Moon", ("Paper Moon", ["Juice WRLD"])),
        ("nettspend x osamason paper moon", ("paper moon", ["Nettspend", "OsamaSon"])),
        ("nettspend osamason paper moon", ("paper moon", ["Nettspend", "OsamaSon"])),
    ],
)
def test_a_known_artist_that_starts_a_title_is_taken(
    title: str, expected: tuple[str, list[str]]
) -> None:
    assert split(title) == expected


@pytest.mark.parametrize(
    "title",
    [
        "nettspend",
        "nettspend's paper moon",
        "nettspend x lantern",
        "nettspend type beat",
        "nettspend instrumental",
        # An ordinary word, a producer, and a name nobody lists.
        "future lanterns",
        "clay10 paper moon",
        "lou vee paper moon",
    ],
)
def test_other_titles_stay_whole(title: str) -> None:
    assert split(title) == (title, ["Hazy"])


def test_the_artists_own_title_stays_whole() -> None:
    assert split("nettspend goes hard", "Nettspend") == ("nettspend goes hard", ["Nettspend"])
