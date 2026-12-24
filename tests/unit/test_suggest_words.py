"""Tests for the word lists and the whole-word patterns built from them."""

import tomllib
from importlib import resources

import pytest

from scmp3.core.suggest.names import accent_key
from scmp3.core.suggest.words import NEVER, alternation, load_wordlists, pattern, phrase_pattern

# Lists matched exactly as written, so their case and punctuation matter.
EXACT_LISTS = {"channels_exact"}


def all_entries() -> list[str]:
    """Every entry in wordlists.toml that's matched ignoring case."""
    source = resources.files("scmp3.core.suggest").joinpath("wordlists.toml")
    data = tomllib.loads(source.read_text(encoding="utf-8"))
    return [
        entry
        for table in data.values()
        for name, entries in table.items()
        if name not in EXACT_LISTS
        for entry in entries
    ]


def test_the_word_lists_are_loaded_once() -> None:
    assert load_wordlists() is load_wordlists()


def test_word_list_entries_are_lowercase_and_trimmed() -> None:
    # The names of known artists are written as the artists write them.
    names = set(load_wordlists().spellings.values())
    entries = [entry for entry in all_entries() if entry not in names]

    assert [entry for entry in entries if entry != entry.strip().lower()] == []


def test_every_other_form_and_ordinary_name_belongs_to_a_known_artist() -> None:
    words = load_wordlists()

    assert words.ordinary_names <= words.known_names
    assert words.ordinary_at_start <= words.known_names
    listed = words.known_artists | words.known_producers
    assert {accent_key(name) for name in words.spellings.values()} <= listed


@pytest.mark.parametrize(
    ("phrase", "text", "matches"),
    [
        ("ft", "Left Behind", False),
        ("feat", "Defeat Me", False),
        ("ft", "Gift Of Gab", False),
        ("feat", "Featherweight", False),
        ("ft", "Song ft Drake", True),
        ("free dl", "FREE  DL", True),
        ("free dl", "freedl", False),
        ("buy = free dl", "BUY=FREE DL", True),
        ("prod.", "prod.Hazy", True),
        ("prod", "Prodigy", False),
        ("w/", "(w/Lou V)", True),
    ],
)
def test_phrases_match_whole_words_only(phrase: str, text: str, matches: bool) -> None:
    assert bool(pattern(phrase_pattern(phrase)).search(text)) is matches


def test_alternation_tries_longer_phrases_first() -> None:
    match = pattern(alternation(["feat", "feat."])).search("Song feat. Drake")

    assert match is not None
    assert match.group() == "feat."


def test_an_empty_alternation_never_matches() -> None:
    assert alternation([" ", ""]) == NEVER
    assert pattern(NEVER).search("anything") is None
