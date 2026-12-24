"""Tests for finding where a title divides, and which side its artist is on."""

import pytest

from scmp3.core.models import Settings, SourceInfo
from scmp3.core.suggest import suggest
from scmp3.core.suggest.draft import Context
from scmp3.core.suggest.title_order import only_describes, reads_as_artists, title_dashes
from scmp3.core.suggest.words import load_wordlists


def source(title: str, uploader: str = "Kaia") -> SourceInfo:
    """A SoundCloud upload with no publisher artists."""
    return SourceInfo(kind="soundcloud", id="", url="", title=title, uploader=uploader)


def context_for(uploader: str = "Kaia") -> Context:
    """What the rules know about a track from `uploader`."""
    return Context(source("", uploader), Settings(), load_wordlists(), (), uploader)


@pytest.mark.parametrize(
    ("title", "count"),
    [
        ("Lou Vee - Paper Moon", 1),
        ("Lou Vee - Paper Moon - Live", 2),
        ("Kaia- Paper Moon", 1),
        ("Kaia -Paper Moon", 1),
        ("Lou Vee- Paper Moon", 0),
        ("Kaia-Paper Moon", 1),
        ("Kaia Lou-Paper Moon", 0),
        # With a spaced dash, the others are part of the names.
        ("Kaia- Lou - Paper Moon", 1),
    ],
)
def test_a_dash_without_both_spaces_divides_only_beside_a_known_name(
    title: str, count: int
) -> None:
    assert len(title_dashes(title, context_for())) == count


@pytest.mark.parametrize("text", ["Lou Vee", "The Long Lost Lantern Boys", "Little Mix x Kaia"])
def test_a_short_name_or_a_known_one_reads_as_an_artist(text: str) -> None:
    assert reads_as_artists(text, context_for())


@pytest.mark.parametrize(
    "text",
    ["Summer Mix 2026", "Lou Vee type beat", "one two three four five six seven", "Episode 12"],
)
def test_a_compilation_or_a_sentence_doesnt_read_as_an_artist(text: str) -> None:
    assert not reads_as_artists(text, context_for())


@pytest.mark.parametrize("text", ["ambient", "Hardstyle Remix", "cloud rap type beat", "R&B Ver."])
def test_genres_and_version_words_only_describe_the_track(text: str) -> None:
    assert only_describes(text, context_for())


def test_a_song_named_with_a_genre_word_is_more_than_a_description() -> None:
    assert not only_describes("House Every Weekend", context_for())


@pytest.mark.parametrize(
    ("title", "artist"),
    [
        ("Paper Moon - Nettspend", "Nettspend"),
        ("Paper Moon (Lofi Ver.) - Lou Vee", "Lou Vee"),
        ("Paper Moon ( Lofi ) - Lou Vee", "Lou Vee"),
        ("Nettspend - Paper Moon x Lantern", "Nettspend"),
        ("Lou Vee vs Mara and Nilo - Paper Moon x Lantern", "Lou Vee vs Mara and Nilo"),
    ],
)
def test_the_artist_is_taken_from_the_side_the_evidence_names(title: str, artist: str) -> None:
    assert suggest(source(title, "Hazy"), Settings()).main_artists == [artist]
