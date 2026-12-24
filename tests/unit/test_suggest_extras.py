"""Tests for the text around a title that isn't part of it."""

import pytest

from scmp3.core.models import Settings, SourceInfo
from scmp3.core.suggest import suggest


def title_of(title: str) -> str:
    """The title and version of an upload from Kaia."""
    source = SourceInfo(kind="soundcloud", id="", url="", title=title, uploader="Kaia")
    suggestion = suggest(source, Settings())
    return suggestion.base_title + (suggestion.version or "")


@pytest.mark.parametrize(
    "title",
    [
        "paper moon *hosted by dj lantern NEW 2026*",
        "paper moon **NEW**",
        "paper moon.mp3",
        "paper moon-1.wav",
        "01. paper moon",
        "02 paper moon",
        "paper moon #1c",
        "paper moon (prod. hazy) #34",
        "paper moon unreleased",
        "paper moon (snippet)",
        "paper moon (2026 leak)",
        "paper moon (prod hazy) mv in desc",
        "paper moon (prod hazy) video link in description",
        "paper moon dj lantern exclusive",
        "paper moon @lamp_fm",
        "paper moon (prod. hazy) @lampfm",
        "paper moon (@lampfm)",
        "paper moon [ig: @lampfm]",
        "paper moon [LanternCutter.com]",
        "paper moon (lanterns.net)",
        "paper moon tysm for 7,000 followers",
    ],
)
def test_text_around_the_title_goes(title: str) -> None:
    assert title_of(title) == "paper moon"


@pytest.mark.parametrize(
    "title",
    [
        "STRANDED *",
        "f*** the lanterns",
        "7 rings",
        "50 lanterns",
        "1.5 degrees",
        "Symphony #9",
        "Mutually Exclusive",
        "new 2",
        "Live @ Lantern Hall",
        "*paper moon*",
        "paper moon *\uff9f+.*",
    ],
)
def test_text_that_is_the_title_stays(title: str) -> None:
    assert title_of(title) == title


def test_a_handle_after_by_stays_with_its_credit() -> None:
    assert title_of("lantern set mixed by @lampfm") == "lantern set mixed by @lampfm"
