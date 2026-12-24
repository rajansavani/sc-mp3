"""Comparing and deduplicating artist names. Splitting them is in `name_splits.py`."""

import functools
import unicodedata
from collections.abc import Callable, Iterable

# The selectors that ask for a symbol as text or as emoji, which don't change which symbol it is.
_STYLE_SELECTORS = "\ufe0e\ufe0f"
# Small capitals, a to z without x, which some publisher names are written in. They have no
# compatibility form, while full-width and bold letters do, so NFKD reads those as plain ones.
_SMALL_CAPITALS = str.maketrans(
    "\u1d00\u0299\u1d04\u1d05\u1d07\ua730\u0262\u029c\u026a\u1d0a\u1d0b\u029f"
    "\u1d0d\u0274\u1d0f\u1d18\ua7af\u0280\ua731\u1d1b\u1d1c\u1d20\u1d21\u028f\u1d22",
    "abcdefghijklmnopqrstuvwyz",
)
# What a source puts where it lost a letter it couldn't encode, as in "Michael Bubl?".
_STAND_INS = "?\ufffd"


def name_key(name: str) -> str:
    """A name compared case-insensitively, for removing duplicates."""
    return " ".join(unicodedata.normalize("NFC", name).casefold().split())


def channel_key(name: str) -> str:
    """A name compared ignoring case, spaces and punctuation, so "Mr Suicide Sheep" matches."""
    return "".join(char for char in name_key(name) if char.isalnum())


@functools.lru_cache(maxsize=4096)  # the rules compare the same few names many times a title
def accent_key(name: str) -> str:
    """A name compared ignoring case, spacing, accents and letter styles such as small capitals,
    so "Bublé" matches "Buble"."""
    decomposed = unicodedata.normalize("NFKD", name.casefold().translate(_SMALL_CAPITALS))
    return "".join(
        char
        for char in decomposed
        if not unicodedata.combining(char) and not char.isspace() and char not in _STYLE_SELECTORS
    )


def has_stand_in(name: str) -> bool:
    """Whether a name has a "?" or U+FFFD, which may stand in for a lost letter."""
    return any(char in _STAND_INS for char in name)


def same_artist(name: str, other: str) -> bool:
    """Whether two spellings name one artist, ignoring case, spacing, accents, and symbols at the
    edges, so "Axurya ✧" is "Axurya" and the same person is never listed twice.
    """
    if same_spelling(name, other):
        return True
    bare, other_bare = bare_name(name), bare_name(other)
    if not bare or not other_bare or (bare, other_bare) == (name, other):
        return False
    return same_spelling(bare, other_bare)


def same_spelling(name: str, other: str) -> bool:
    """Whether two spellings match ignoring case, spacing and accents, symbols included.

    A stand-in matches any one letter, so "Bubl?" matches both "Buble" and "Bublé".
    """
    first, second = accent_key(name), accent_key(other)
    if first == second:
        return True
    if len(first) != len(second):
        return False
    pairs = list(zip(first, second, strict=True))
    if not all(a == b or _stands_in(a, b) or _stands_in(b, a) for a, b in pairs):
        return False
    # A name of nothing but stand-ins could be anyone.
    return any(a == b and a not in _STAND_INS for a, b in pairs)


@functools.lru_cache(maxsize=4096)
def bare_name(name: str) -> str:
    """A name without the spaces and symbols at its edges, like the stars in "★ Kaia ★", or the
    "@" of a handle."""
    start, end = inside_decorations(name, 0, len(name))
    return name[start:end].removeprefix("@")


def inside_decorations(text: str, start: int, end: int) -> tuple[int, int]:
    """`start` and `end` moved inward past spaces, decorating symbols and the marks on them."""
    while start < end and (text[start].isspace() or is_decoration(text[start])):
        start += 1
        while start < end and _is_mark(text[start]):
            start += 1
    while end > start:
        before = end - 1
        while before > start and _is_mark(text[before]):
            before -= 1
        if not (text[before].isspace() or is_decoration(text[before])):
            break
        end = before
    return start, end


def is_decoration(char: str) -> bool:
    """Whether a character is a symbol like ✧ or ♡. An ASCII one, like the "$" in "$NOT", isn't."""
    return not char.isascii() and unicodedata.category(char) in ("So", "Sk", "Sm")


def _is_mark(char: str) -> bool:
    """Whether a character is a combining mark, which belongs to the character before it."""
    return unicodedata.category(char) in ("Mn", "Mc", "Me")


def _stands_in(char: str, letter: str) -> bool:
    """Whether `char` is a stand-in where the other spelling has `letter`."""
    return char in _STAND_INS and letter.isalpha()


def any_same_artist(names: Iterable[str], others: Iterable[str]) -> bool:
    """Whether any of `names` is one of `others`, spelled the same or nearly."""
    others = list(others)
    return any(same_artist(name, other) for name in names for other in others)


def preferred_spelling(first: str, second: str) -> str:
    """Of two spellings of one artist, the first, unless it lost a letter the second has."""
    if has_stand_in(first) and not has_stand_in(second):
        return second
    return first


def fullest_spelling(first: str, second: str) -> str:
    """Of two spellings of one artist, the one without a lost letter, then with accents.

    For names no publisher spells, so "Zoe" and "Zoë" keep "Zoë". A tie keeps the first.
    """
    if has_stand_in(first) != has_stand_in(second):
        return second if has_stand_in(first) else first
    if _has_accents(second) and not _has_accents(first):
        return second
    return first


def _has_accents(name: str) -> bool:
    """Whether a name has a letter with an accent, like the "ë" in "Zoë"."""
    return any(unicodedata.combining(char) for char in unicodedata.normalize("NFD", name))


def dedupe_artists(
    names: Iterable[str], prefer: Callable[[str, str], str] = preferred_spelling
) -> list[str]:
    """The names without empty ones, counting near spellings of one artist once.

    `prefer` picks the spelling to keep from the one kept so far and a later one.
    """
    kept: list[str] = []
    for name in (name.strip() for name in names):
        if not name:
            continue
        same = [index for index, other in enumerate(kept) if same_artist(other, name)]
        if same:
            kept[same[0]] = prefer(kept[same[0]], name)
        else:
            kept.append(name)
    return kept


def dedupe(names: Iterable[str]) -> list[str]:
    """The names without empty ones and without repeats, keeping the first spelling."""
    seen: set[str] = set()
    kept: list[str] = []
    for name in names:
        key = name_key(name)
        if key and key not in seen:
            seen.add(key)
            kept.append(name.strip())
    return kept


def strip_invisible(text: str) -> str:
    """`text` without spaces and invisible format characters, like U+200E, at its edges."""
    start, end = 0, len(text)
    while start < end and (text[start].isspace() or _is_invisible(text[start])):
        start += 1
    while end > start and (text[end - 1].isspace() or _is_invisible(text[end - 1])):
        end -= 1
    return text[start:end]


def _is_invisible(char: str) -> bool:
    """Whether a character is an invisible format character. Tag letters, as in flags, aren't."""
    tags = "\U000e0020" <= char <= "\U000e007f"
    return unicodedata.category(char) == "Cf" and not tags
