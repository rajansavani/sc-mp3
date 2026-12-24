"""Tests for producers credited by a bracket with only their names in it."""

import pytest

from scmp3.core.models import Settings, SourceInfo
from scmp3.core.suggest import suggest


def removed_and_offered(title: str, **source: object) -> tuple[list[str], list[str]]:
    """The producer credits removed from a title from Kaia, and those only offered."""
    fields = {"kind": "soundcloud", "uploader": "Kaia", **source}
    suggestion = suggest(SourceInfo(id="", url="", title=title, **fields), Settings())
    changes = [change for change in suggestion.changes if change.kind == "remove_producer"]
    return (
        [change.span for change in changes if change.enabled],
        [change.span for change in changes if not change.enabled],
    )


@pytest.mark.parametrize("bracket", ["(me n hazy)", "(hazy x me)", "(kaia)", "[nyli]"])
def test_a_sure_producer_bracket_is_removed(bracket: str) -> None:
    assert removed_and_offered(f"paper moon {bracket}") == ([bracket], [])


@pytest.mark.parametrize("bracket", ["(hazy808)", "(hazybeatz)", "(cranes)"])
def test_a_likely_producer_is_sure_only_on_a_known_artists_song(bracket: str) -> None:
    title = f"paper moon {bracket}"
    assert removed_and_offered(title) == ([], [bracket])
    assert removed_and_offered(title, uploader="Nettspend") == ([bracket], [])
    assert removed_and_offered(f"nettspend - {title}") == ([bracket], [])


@pytest.mark.parametrize("bracket", ["(hazy)", "(hazy n mara)", "(hazy nyli)"])
def test_a_bracket_that_may_be_a_producers_is_offered(bracket: str) -> None:
    assert removed_and_offered(f"paper moon {bracket}") == ([], [bracket])


@pytest.mark.parametrize(
    "bracket",
    [
        "(you n me)",
        "(her & me)",
        "(p. 2)",
        "(P.S.)",
        "(1nonly)",
        "(Hazy)",
        "(bonus)",
        "(interlude)",
        "(2026)",
        "(v2)",
        "(140bpm)",
        "(8D)",
        "[HAZE12]",
        "(chopped & screwed)",
        "(techno x house)",
        "(all of the lanterns)",
        "(1, 2, 3)",
    ],
)
def test_other_brackets_stay(bracket: str) -> None:
    assert removed_and_offered(f"paper moon {bracket}") == ([], [])


def test_a_bracket_that_starts_the_title_stays() -> None:
    assert removed_and_offered("(me n hazy) paper moon") == ([], [])


def test_a_tagged_files_artists_in_brackets_stay() -> None:
    assert removed_and_offered("Paper Moon (kaia, lou vee)", kind="file") == ([], [])


def test_the_setting_that_keeps_producer_credits_keeps_bare_ones() -> None:
    source = SourceInfo(
        kind="soundcloud", id="", url="", title="paper moon (me n hazy)", uploader="Kaia"
    )
    kept = suggest(source, Settings(remove_producer_credits=False))

    assert kept.base_title == "paper moon (me n hazy)"
