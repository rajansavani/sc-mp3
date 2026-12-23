"""Tests for comparing and deduplicating artist names."""

import pytest

from scmp3.core.suggest.names import (
    any_same_artist,
    bare_name,
    channel_key,
    dedupe,
    dedupe_artists,
    fullest_spelling,
    has_stand_in,
    preferred_spelling,
    same_artist,
    same_spelling,
)


def test_dedupe_ignores_case_and_unicode_composition_and_keeps_the_first_spelling() -> None:
    composed, decomposed = "Zo\u00eb", "Zoe\u0308"

    assert dedupe([composed, "KAIA", decomposed, "kaia", " "]) == [composed, "KAIA"]


def test_channel_key_also_ignores_punctuation() -> None:
    assert channel_key("Mr. Suicide-Sheep") == channel_key("mrsuicidesheep")
    assert channel_key("UKF Drum & Bass") == channel_key("ukfdrumbass")


@pytest.mark.parametrize(
    ("name", "other"),
    [
        ("Juice WRLD", "juicewrld"),
        ("Michael Bubl\u00e9", "Michael Buble"),
        ("Zoe\u0308", "ZO\u00cb"),
        ("Michael Bubl?", "Michael Buble"),
        ("Michael Bubl?", "Michael Bubl\u00e9"),
        ("Michael Bubl\ufffd", "Michael Buble"),
        ("?uestlove", "Questlove"),
    ],
)
def test_same_artist_ignores_case_spacing_accents_and_stand_ins_for_a_letter(
    name: str, other: str
) -> None:
    assert same_artist(name, other)
    assert same_artist(other, name)


@pytest.mark.parametrize(
    ("name", "other"),
    [
        ("Kaia", "Kaio"),
        ("Michael Bubl?", "Michael Bubl"),
        ("Michael Bubl?", "Michael Bublee"),
        ("Who?", "Who!"),
        ("Who?", "Who "),
        ("???", "Lou"),
    ],
)
def test_same_artist_needs_the_same_letters_with_a_stand_in_matching_only_one_letter(
    name: str, other: str
) -> None:
    assert not same_artist(name, other)


def test_has_stand_in_finds_a_question_mark_or_a_replacement_character() -> None:
    assert has_stand_in("Michael Bubl?")
    assert has_stand_in("Michael Bubl\ufffd")
    assert not has_stand_in("Michael Bubl\u00e9")


def test_any_same_artist_matches_any_name_against_any_other() -> None:
    assert any_same_artist(["Kaia", "Zoe"], ["Lou V", "Zo\u00eb"])
    assert not any_same_artist(["Kaia"], ["Lou V"])
    assert not any_same_artist(["Kaia"], [])


def test_preferred_spelling_is_the_first_unless_it_lost_a_letter_the_second_has() -> None:
    assert preferred_spelling("Zo\u00eb", "Zoe") == "Zo\u00eb"
    assert preferred_spelling("Michael Bubl?", "Michael Buble") == "Michael Buble"
    assert preferred_spelling("Michael Buble", "Michael Bubl?") == "Michael Buble"
    assert preferred_spelling("Michael Bubl?", "Michael Bubl\ufffd") == "Michael Bubl?"


def test_fullest_spelling_prefers_no_lost_letter_then_accents_then_the_first() -> None:
    assert fullest_spelling("Zoe", "Zo\u00eb") == "Zo\u00eb"
    assert fullest_spelling("Zo\u00eb", "Zoe") == "Zo\u00eb"
    assert fullest_spelling("Michael Bubl?", "Michael Buble") == "Michael Buble"
    assert fullest_spelling("Michael Bubl\u00e9", "Michael Bubl?") == "Michael Bubl\u00e9"
    assert fullest_spelling("KAIA", "Kaia") == "KAIA"


def test_dedupe_artists_keeps_the_spelling_the_given_rule_prefers() -> None:
    assert dedupe_artists(["Zoe", "Zo\u00eb"], fullest_spelling) == ["Zo\u00eb"]
    assert dedupe_artists(["Zoe", "Zo\u00eb"]) == ["Zoe"]


def test_dedupe_artists_counts_near_spellings_once_and_fills_in_a_lost_letter() -> None:
    names = ["Michael Bubl?", "Kaia", " ", "kaia", "Michael Bubl\u00e9", "Zoe", "Zo\u00eb"]

    assert dedupe_artists(names) == ["Michael Bubl\u00e9", "Kaia", "Zoe"]


def test_same_artist_ignores_symbols_at_the_edges_so_one_person_is_never_listed_twice() -> None:
    assert same_artist("Axurya \u2727", "Axurya")
    assert same_artist("\u2605 Kaia \u2605", "kaia")
    assert same_artist("Kaia\u2122", "Kaia")
    assert not same_spelling("Kaia\u2122", "Kaia")
    assert not same_artist("\U0001f525", "\U0001f319")


def test_bare_name_drops_symbols_and_their_marks_at_the_edges_only() -> None:
    assert bare_name("\u2661\u0303 Kaia \u2727") == "Kaia"
    assert bare_name("Kaia \u2716 Lou V") == "Kaia \u2716 Lou V"
    assert bare_name("$uicideboy$") == "$uicideboy$"


def test_bare_name_drops_a_symbol_and_its_mark_at_the_end() -> None:
    assert bare_name("Kaia \u2661\u0303") == "Kaia"


def test_same_spelling_ignores_variation_selectors() -> None:
    assert same_spelling("Kaia \u2661\ufe0e", "Kaia \u2661")
    assert same_spelling("Kaia \u2764\ufe0f", "Kaia \u2764")
