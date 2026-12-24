"""Tests for telling whether a name belongs to a known or listed artist."""

import pytest

from scmp3.core.models import Settings, SourceInfo
from scmp3.core.suggest.draft import Context
from scmp3.core.suggest.known_names import is_known, is_known_anywhere, is_known_producer, short_for
from scmp3.core.suggest.words import load_wordlists


def context_for(uploader: str = "Kaia", publisher: tuple[str, ...] = ()) -> Context:
    """What the rules know about a track from `uploader`."""
    source = SourceInfo(kind="soundcloud", id="", url="", title="", uploader=uploader)
    return Context(source, Settings(), load_wordlists(), publisher, uploader)


@pytest.mark.parametrize("name", ["kaia", "@Kaia", "lou vee", "NETTSPEND", "clay10"])
def test_the_uploader_a_listed_artist_and_the_listed_names_are_known(name: str) -> None:
    assert is_known(name, context_for(publisher=("Lou Vee",)))


def test_a_name_nobody_lists_is_unknown() -> None:
    assert not is_known("Mara", context_for())


def test_a_known_name_that_is_an_ordinary_word_counts_only_in_a_credit() -> None:
    assert is_known("cranes", context_for())
    assert not is_known_anywhere("cranes", context_for())


def test_an_artist_who_only_sings_is_no_known_producer() -> None:
    assert is_known_producer("clay10", context_for())
    assert not is_known_producer("nettspend", context_for())


@pytest.mark.parametrize(
    ("name", "listed", "expected"),
    [
        ("lant", "lanternboy", "lanternboy"),
        ("ternboy", "lanternboy", "lanternboy"),
        # Two letters could be anybody's.
        ("la", "lanternboy", None),
        # The cut is at a space, so it's a name of its own.
        ("Lantern", "Lantern Music", None),
        # The word lists know this one as another artist.
        ("nav", "navarro", None),
    ],
)
def test_a_short_form_is_a_name_cut_inside_a_word(
    name: str, listed: str, expected: str | None
) -> None:
    assert short_for(name, context_for(publisher=(listed,))) == expected
