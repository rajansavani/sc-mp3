"""Tests for splitting artist credits into names."""

import re

import pytest

from scmp3.core.suggest.name_splits import (
    comma_parts,
    credit_parts,
    has_joiner,
    hold,
    holdable,
    release,
    split_around,
    split_artist_list,
    split_credit,
    split_names,
)
from scmp3.core.suggest.words import load_wordlists

WORDS = load_wordlists()


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Lou V", ["Lou V"]),
        ("Lou V, Mara & Juno", ["Lou V", "Mara", "Juno"]),
        ("Lou V + Mara", ["Lou V", "Mara"]),
        ("Lou V x Mara", ["Lou V", "Mara"]),
        ("LOU V X MARA", ["LOU V", "MARA"]),
        ("Lou V \u00d7 Mara", ["Lou V", "Mara"]),
        ("Simon and Garfunkel", ["Simon and Garfunkel"]),
        ("Lil Nas X & Mara", ["Lil Nas X", "Mara"]),
        ("Lil Nas X x Mara", ["Lil Nas X", "Mara"]),
        ("Lou V, lou v", ["Lou V"]),
        ("Lou V, , ", ["Lou V"]),
        ("Kaia\uff09", ["Kaia"]),
    ],
)
def test_split_names_splits_featured_names_on_comma_ampersand_plus_and_spaced_x(
    text: str, names: list[str]
) -> None:
    assert split_names(text) == names


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Chase & Status", ["Chase & Status"]),
        ("Tyler, The Creator", ["Tyler, The Creator"]),
        ("Kaia vs. Lou V", ["Kaia vs. Lou V"]),
        ("Kaia x Lou V", ["Kaia", "Lou V"]),
        ("Kaia + Lou V", ["Kaia", "Lou V"]),
        ("Chase & Status x Kaia", ["Chase & Status", "Kaia"]),
    ],
)
def test_split_credit_keeps_ampersands_and_commas_whole(text: str, names: list[str]) -> None:
    assert split_credit(text) == names


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Lou V (London, UK)", ["Lou V (London, UK)"]),
        ("Lou V (UK & Ireland), Mara", ["Lou V (UK & Ireland)", "Mara"]),
        ("Okoye (Lagos) & Lou V [UK + IE]", ["Okoye (Lagos)", "Lou V [UK + IE]"]),
        ("A (B (C, D)) & E", ["A (B (C, D))", "E"]),
        ("Lou V (UK), Lou V (UK)", ["Lou V (UK)"]),
    ],
)
def test_split_names_keeps_each_bracket_whole(text: str, names: list[str]) -> None:
    assert split_names(text) == names


def test_names_lose_only_unmatched_brackets() -> None:
    assert split_credit("Drake (feat. Rihanna)") == ["Drake (feat. Rihanna)"]
    assert split_names("(Lou V") == ["Lou V"]
    assert split_names("Lou V]") == ["Lou V"]


def test_credit_parts_splits_a_credit_on_every_joiner_for_matching() -> None:
    assert credit_parts("Tyler, The Creator & Kaia", WORDS) == ["Tyler", "The Creator", "Kaia"]
    assert credit_parts("Kaia x Lou V + Mara", WORDS) == ["Kaia", "Lou V", "Mara"]
    assert credit_parts("Kaia &", WORDS) == ["Kaia"]


@pytest.mark.parametrize("joiner", ["vs.", "vs", "VS", "b2b", "B2B"])
def test_credit_parts_splits_on_the_words_that_join_artists_together(joiner: str) -> None:
    assert credit_parts(f"Kaia {joiner} Lou V", WORDS) == ["Kaia", "Lou V"]


def test_credit_parts_needs_vs_and_b2b_spaced_as_whole_words() -> None:
    assert credit_parts("Kaiavs. Lou V", WORDS) == ["Kaiavs. Lou V"]
    assert credit_parts("Kaia vsLou V", WORDS) == ["Kaia vsLou V"]
    assert credit_parts("Sb2b Lou", WORDS) == ["Sb2b Lou"]


def test_split_around_sets_each_listed_name_apart_and_keeps_the_rest_joined() -> None:
    listed = ["Obito", "Kaia", "Lou V"]

    assert split_around("Obito & Mara x Juno", listed, WORDS) == [
        ("Obito", True),
        ("Mara x Juno", False),
    ]
    assert split_around("Kaia vs. Lou V", listed, WORDS) == [("Kaia", True), ("Lou V", True)]
    assert split_around("Mara b2b Juno", listed, WORDS) == [("Mara b2b Juno", False)]


def test_split_around_keeps_a_listed_name_with_a_joiner_of_its_own_whole() -> None:
    listed = ["Chase & Status", "Mara"]

    assert split_around("Chase & Status", listed, WORDS) == [("Chase & Status", True)]
    assert split_around("Chase & Status vs. Kaia", listed, WORDS) == [
        ("Chase & Status", True),
        ("Kaia", False),
    ]
    assert split_around("Kaia & Lou V x chase & status", listed, WORDS) == [
        ("Kaia & Lou V", False),
        ("chase & status", True),
    ]


def test_credit_parts_keeps_each_whole_name_with_a_joiner_as_one_part() -> None:
    whole = ["Dimitri Vegas & Like Mike", "Tyler, The Creator", "Kaia"]

    assert credit_parts("Dimitri Vegas & Like Mike vs. David Guetta", WORDS, whole) == [
        "Dimitri Vegas & Like Mike",
        "David Guetta",
    ]
    assert credit_parts("Tyler,The Creator & Kaia", WORDS, whole) == ["Tyler,The Creator", "Kaia"]
    assert credit_parts("Dimitri Vegas x Lou V", WORDS, whole) == ["Dimitri Vegas", "Lou V"]


def test_credit_parts_holds_a_longer_whole_name_before_a_shorter_one_inside_it() -> None:
    whole = ["Kaia & Lou V", "Kaia & Lou V & Mara"]

    assert credit_parts("Kaia & Lou V & Mara vs. Juno", WORDS, whole) == [
        "Kaia & Lou V & Mara",
        "Juno",
    ]


def test_a_whole_name_that_no_joiner_splits_holds_nothing() -> None:
    assert credit_parts("Kaia & Lou V", WORDS, ["&", "Kaia &", "Kaia"]) == ["Kaia", "Lou V"]


def test_a_whole_name_with_a_nul_in_it_cant_match_part_of_a_hold_marker() -> None:
    whole = ["Chase & Status", "\x00 vs. Kaia"]

    assert credit_parts("Chase & Status vs. Kaia", WORDS, whole) == ["Chase & Status", "Kaia"]
    assert split_names("Chase & Status, \x00 & Kaia", whole) == ["Chase & Status", "Kaia"]


@pytest.mark.parametrize(
    ("name", "joined"),
    [
        ("Chase & Status", True),
        ("Tyler, The Creator", True),
        ("Kaia x Lou V", True),
        ("Kaia vs. Lou V", False),
        ("Kaia b2b Lou V", False),
        ("Lil Nas X", False),
        ("&", False),
    ],
)
def test_has_joiner_counts_a_joiner_symbol_between_two_names(name: str, joined: bool) -> None:
    assert has_joiner(name) is joined


def test_comma_parts_lists_the_names_between_commas_for_matching_only() -> None:
    assert comma_parts("Rival, Cadmium, Harley Bird") == ["Rival", "Cadmium", "Harley Bird"]
    assert comma_parts("Tyler, The Creator") == ["Tyler", "The Creator"]
    assert comma_parts("Chase & Status") == []


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("gunk, zayok, edyn ", ["gunk", "zayok", "edyn"]),
        ("Kaia, Lou V & Mara", ["Kaia", "Lou V", "Mara"]),
        ("Kaia, Lou V, and Mara", ["Kaia", "Lou V", "Mara"]),
        ("Kaia x Lou V", ["Kaia", "Lou V"]),
        ("Lil Nas X x Kaia", ["Lil Nas X", "Kaia"]),
        ("Kaia, , kaia, Lou V", ["Kaia", "Lou V"]),
    ],
)
def test_split_artist_list_splits_a_publisher_list_into_its_names(
    text: str, names: list[str]
) -> None:
    assert split_artist_list(text) == names


@pytest.mark.parametrize(
    "text",
    [
        "Chase & Status",
        "Simon and Garfunkel",
        "Kaia feat. Lou V",
        # Small capitals spelled out letter by letter, with an x among them.
        "\u1d0a x \ua731 \u1d1b \u1d22 \u1d07 \u0274",
    ],
)
def test_split_artist_list_keeps_a_name_without_a_comma_or_x_whole(text: str) -> None:
    assert split_artist_list(text) == [text]


def test_split_artist_list_never_splits_the_names_it_is_told_to_keep_whole() -> None:
    whole = ["tyler, the creator", "chase & status"]

    assert split_artist_list("Tyler, The Creator", whole) == ["Tyler, The Creator"]
    assert split_artist_list("Okoye, Chase & Status", whole) == ["Okoye", "Chase & Status"]
    assert split_artist_list("Okoye, Tyler, The Creator & Kaia", whole) == [
        "Okoye",
        "Tyler, The Creator",
        "Kaia",
    ]


def test_a_name_spelled_out_letter_by_letter_keeps_its_x() -> None:
    assert split_credit("j x s t z e n") == ["j x s t z e n"]
    assert split_names("j x s t z e n & Kaia") == ["j x s t z e n", "Kaia"]


def test_split_artist_list_keeps_whole_names_spelled_with_and_or_without_a_space() -> None:
    whole = ["tyler, the creator", "simon & garfunkel"]

    assert split_artist_list("Okoye, Simon and Garfunkel", whole) == [
        "Okoye",
        "Simon and Garfunkel",
    ]
    assert split_artist_list("Tyler,The Creator, Kaia", whole) == ["Tyler,The Creator", "Kaia"]


def test_split_artist_list_splits_on_a_capital_x_only_between_names_in_capitals() -> None:
    assert split_artist_list("Kaia, Brand X Music") == ["Kaia", "Brand X Music"]
    assert split_artist_list("KAIA X LOU V") == ["KAIA", "LOU V"]


def test_split_names_drop_invisible_characters_at_their_edges() -> None:
    assert split_artist_list("Lou V, \u200bKaia\u200e") == ["Lou V", "Kaia"]
    assert split_names("\u200eLou V\u200e & Mara") == ["Lou V", "Mara"]


def test_split_names_keeps_each_whole_name_whole() -> None:
    whole = ["Chase & Status"]

    assert split_names("Kaia, chase & status & Lou V", whole) == ["Kaia", "chase & status", "Lou V"]
    assert split_names("Lou V (Chase & Status remix), Kaia", whole) == [
        "Lou V (Chase & Status remix)",
        "Kaia",
    ]


def test_a_split_leaves_held_parts_whole_and_release_puts_back_holds_inside_holds() -> None:
    group = re.compile(r"\([^()]*\)")
    held: list[str] = []
    text = hold(hold("Kaia (UK, North) & Lou V (A & B (C))", group, held), group, held)

    assert [release(part, held) for part in text.split(" & ")] == [
        "Kaia (UK, North)",
        "Lou V (A & B (C))",
    ]


def test_holdable_takes_out_the_character_hold_markers_are_made_of() -> None:
    assert holdable("Kaia \x000\x00 & Lou V\x00") == "Kaia 0 & Lou V"
    assert holdable("Kaia \x01 Lou V") == "Kaia \x01 Lou V"


# A NUL alone, markers like the ones a hold makes, and the "\x01" and "\x02" markers of old.
MARKER_TEXTS = ["\x00", "\x000\x00", "\x001\x00", "\x01", "\x010\x01", "\x020\x02"]


@pytest.mark.parametrize("marker", MARKER_TEXTS)
def test_no_text_can_pass_for_a_hold_marker(marker: str) -> None:
    text = f"({marker}) Kaia & Chase & Status vs. Lou V (UK {marker}), {marker}Mara"
    clean = text.replace("\x00", "")
    listed = ["Chase & Status"]
    whole_names = ["chase & status"]

    assert split_names(text, listed) == split_names(clean, listed)
    assert credit_parts(text, WORDS, listed) == credit_parts(clean, WORDS, listed)
    assert split_around(text, listed, WORDS) == split_around(clean, listed, WORDS)
    assert split_artist_list(text, whole_names) == split_artist_list(clean, whole_names)
    assert "\x00" not in "".join(split_names(text, listed))
