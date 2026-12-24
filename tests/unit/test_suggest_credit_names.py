"""Tests for splitting a credit with what's known about its names."""

import pytest

from scmp3.core.models import Settings, SourceInfo
from scmp3.core.suggest.credit_names import feature_names, listed_names, title_artist_names
from scmp3.core.suggest.draft import Context
from scmp3.core.suggest.words import load_wordlists


def context_for(uploader: str = "Kaia", publisher: tuple[str, ...] = ()) -> Context:
    """What the rules know about a track from `uploader`."""
    source = SourceInfo(kind="soundcloud", id="", url="", title="", uploader=uploader)
    return Context(source, Settings(), load_wordlists(), publisher, uploader)


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Lou Vee x Mara", ["Lou Vee", "Mara"]),
        ("lou vee n kaia", ["lou vee", "kaia"]),
        ("Lou Vee, Mara & Nilo", ["Lou Vee", "Mara", "Nilo"]),
        ("Salt & Lantern", ["Salt & Lantern"]),
        ("Kaia & Lou Vee", ["Kaia", "Lou Vee"]),
        ("Nettspend and Lou Vee", ["Nettspend", "Lou Vee"]),
        ("Guns N' Roses", ["Guns N' Roses"]),
        ("Lantern Boys N Harmony", ["Lantern Boys N Harmony"]),
        ("Tyler, The Creator", ["Tyler, The Creator"]),
        ("Chase & Status & Nettspend", ["Chase & Status", "Nettspend"]),
        ("@louvee", ["louvee"]),
    ],
)
def test_a_titles_artist_part_splits_into_its_names(text: str, names: list[str]) -> None:
    assert title_artist_names(text, context_for()) == names


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("lou vee ft mara", ["lou vee", "mara"]),
        ("osamason nettspend", ["OsamaSon", "Nettspend"]),
        ("osamason lantern", ["osamason lantern"]),
        ("Simon and Garfunkel", ["Simon and Garfunkel"]),
        ("lou vee + mara", ["lou vee", "mara"]),
    ],
)
def test_a_feature_splits_into_its_names(text: str, names: list[str]) -> None:
    assert feature_names(text, context_for()) == names


def test_a_short_form_is_spelled_out_as_the_listed_name() -> None:
    context = context_for(publisher=("Kaia", "Lanternboy"))
    assert title_artist_names("lantern x kaia", context) == ["Lanternboy", "kaia"]


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("kaia & lou vee", ["kaia", "lou vee"]),
        ("nettspend/lou vee", ["Nettspend", "lou vee"]),
        ("Salt/Lantern", ["Salt/Lantern"]),
        ("Salt & Lantern", ["Salt & Lantern"]),
    ],
)
def test_a_publishers_list_splits_beside_a_known_name(text: str, names: list[str]) -> None:
    assert listed_names(text, context_for()) == names
