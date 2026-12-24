"""Tests for what an uploader's name says: labels, channels and fan accounts."""

import pytest

from scmp3.core.models import Settings, SourceInfo
from scmp3.core.suggest import suggest
from scmp3.core.suggest.draft import Context
from scmp3.core.suggest.uploaders import is_label
from scmp3.core.suggest.words import load_wordlists


def context_for(uploader: str, publisher: tuple[str, ...] = ()) -> Context:
    """A context for a source uploaded by `uploader`."""
    source = SourceInfo(kind="soundcloud", id="x", url="u", title="t", uploader=uploader)
    return Context(source, Settings(), load_wordlists(), publisher, uploader)


def test_an_uploader_with_a_label_word_is_a_label() -> None:
    assert is_label(context_for("Monstercat Records"))
    assert is_label(context_for("Kaia Music"))


def test_label_words_match_whole_words_only() -> None:
    assert not is_label(context_for("Musicology"))


def test_a_known_channel_is_a_label_ignoring_case_spaces_and_punctuation() -> None:
    assert is_label(context_for("Lyrical Lemonade"))
    assert is_label(context_for("MR SUICIDE SHEEP"))
    assert is_label(context_for("trap-nation"))
    assert not is_label(context_for("Lyrical Lemonade Fan"))


def test_an_uploader_that_isnt_a_publisher_artist_is_a_channel() -> None:
    assert is_label(context_for("Lyrical Lemonade", ("Juice WRLD",)))
    assert not is_label(context_for("juicewrld", ("Juice WRLD",)))


def test_an_uploader_that_is_the_publisher_artist_but_a_lost_letter_isnt_a_channel() -> None:
    assert not is_label(context_for("Michael Bubl\u00e9", ("Michael Bubl?",)))
    assert not is_label(context_for("Zoe", ("Zo\u00eb",)))


def test_an_uploader_named_like_a_website_is_a_channel() -> None:
    for uploader in ["Thissongissick.com", "deepdance.FM", "kaia.co", "Kaia.tv "]:
        assert is_label(context_for(uploader)), uploader


def test_a_dot_in_an_uploader_name_needs_a_whole_top_level_domain_at_the_end() -> None:
    for uploader in ["Lou.Cosmo", "kaia.community", ".com", "Kaia.com Fan"]:
        assert not is_label(context_for(uploader)), uploader


@pytest.mark.parametrize(
    ("uploader", "artist"),
    [
        ("kaia archive", "kaia"),
        ("kaia leaks", "kaia"),
        ("kaia archive 2", "kaia"),
        ("nettspend 2", "Nettspend"),
        ("Kaia (@kaiamusic)", "Kaia"),
        # A band's number, an unknown account's, and an archive named after nobody.
        ("Lantern 5", "Lantern 5"),
        ("kaia 2", "kaia 2"),
        ("Archive", "Archive"),
    ],
)
def test_a_fan_accounts_name_gives_its_artist(uploader: str, artist: str) -> None:
    source = SourceInfo(kind="soundcloud", id="", url="", title="paper moon", uploader=uploader)
    assert suggest(source, Settings()).main_artists == [artist]
