"""Tests for the bracket scanner every rule shares."""

from scmp3.core.suggest.brackets import BracketScan, is_emoticon, scan_brackets


def test_scan_brackets_pairs_each_closer_with_its_opener_innermost_first() -> None:
    assert scan_brackets("Song (feat. A (UK)) [VIP]") == BracketScan(
        pairs=((14, 17), (5, 18), (20, 24)), open_at=(), unmatched=()
    )


def test_scan_brackets_reports_brackets_left_open_and_closers_with_no_opener() -> None:
    assert scan_brackets("Song (VIP [Edit") == BracketScan((), (5, 10), ())
    assert scan_brackets("Kaia ) Song (UK]") == BracketScan((), (12,), (5, 15))


def test_scan_brackets_knows_full_width_brackets() -> None:
    assert scan_brackets("\u66f2\u3010MV\u3011\uff08Live\uff09").pairs == ((1, 4), (5, 10))


def test_scan_brackets_skips_the_brackets_of_emoticons() -> None:
    assert scan_brackets("i miss u :( (VIP) ;-)") == BracketScan(((12, 16),), (), ())


def test_is_emoticon_spots_a_bracket_after_a_colon_or_semicolon() -> None:
    assert is_emoticon("i miss u :(", 10)
    assert is_emoticon("hi ;-)", 5)
    assert not is_emoticon("Song (VIP)", 5)
    assert not is_emoticon("(VIP)", 0)
