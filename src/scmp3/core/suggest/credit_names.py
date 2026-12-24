"""The names a credit in the title gives, split with what's known about them: "kaia n lou" and
"Kaia and Lou V" are two names once one of them is known, and "kaia zayok" is two when both are."""

import re
from collections.abc import Callable

from scmp3.core.suggest.draft import Context
from scmp3.core.suggest.known_names import in_lists, is_known, is_known_anywhere, short_for, spelled
from scmp3.core.suggest.name_splits import (
    split_around,
    split_artist_list,
    split_credit,
    split_names,
)
from scmp3.core.suggest.names import dedupe, same_artist
from scmp3.core.suggest.words import pattern

# These join two names, or are part of one, as in "Guns N' Roses" and "Chase & Status".
_SPACED_N = re.compile(r"\s+['\u2019]?n['\u2019]?\s+", re.IGNORECASE)
_MAYBE_JOINER = re.compile(r"\s*&\s*|\s+and\s+", re.IGNORECASE)
_SLASH = re.compile(r"\s*/\s*")
# The most words of one name looked for in a row of names, as in "duwap kaine osamason".
_LONGEST_NAME = 3

Known = Callable[[str], bool]


def title_artist_names(text: str, context: Context) -> list[str]:
    """The names in a title's artist part, as in "Kaia x Lou V", "a, b & c" or "nett x kaia"."""
    names = [
        name
        for joined in split_credit(text)
        for listed in split_artist_list(joined, _whole_names(context))
        for name in _split_joined(listed, context)
    ]
    return _written_out(names, context)


def feature_names(text: str, context: Context) -> list[str]:
    """The names after a feature keyword. A second "ft" starts another, as in "a ft b ft c"."""
    names = [
        name
        for credit in pattern(rf"\s+{context.words.feature}\s*:?\s+").split(text)
        for joined in split_names(credit, _whole_names(context))
        for name in _split_joined(joined, context)
    ]
    return _written_out(names, context)


def listed_names(text: str, context: Context) -> list[str]:
    """The names a SoundCloud publisher artist lists. It's free text, so "a, b & c" is three.

    An "&", an "and" or a slash splits it only beside a name the lists know.
    """

    def known(name: str) -> bool:
        return same_artist(name, context.uploader) or in_lists(name, context.words.known_names)

    return dedupe(
        spelled(name, context.words)
        for listed in split_artist_list(text, context.words.whole_names)
        for slashed in _split_if_known(listed, _SLASH, known)
        for name in _split_if_known(slashed, _MAYBE_JOINER, known)
    )


def _written_out(names: list[str], context: Context) -> list[str]:
    """Each name once, in full: a short form as the listed name, and a known name as its artist
    writes it."""
    return dedupe(spelled(short_for(name, context) or name, context.words) for name in names)


def _whole_names(context: Context) -> list[str]:
    """The names with a joiner of their own, like a listed "Chase & Status"."""
    return [*context.words.whole_names, *context.publisher]


def _split_joined(name: str, context: Context) -> list[str]:
    """One name, or the several an "n", an "&", an "and" or spaces join."""

    def known(part: str) -> bool:
        return is_known(part, context)

    # Around the names with a joiner of their own first, so "Chase & Status & Kaia" is two.
    joined = _MAYBE_JOINER.search(name) or _SPACED_N.search(name)
    pieces = split_around(name, _whole_names(context), context.words) if joined else [(name, False)]
    names: list[str] = []
    for piece, is_whole in pieces:
        names += [piece] if is_whole else _split_open(piece, known, context)
    return names


def _split_open(name: str, known: Known, context: Context) -> list[str]:
    """Split a credit with no whole name in it."""

    def holds_known(part: str) -> bool:
        # "space lou n mara" is two names when "lou" is known.
        return known(part) or any(is_known_anywhere(word, context) for word in part.split())

    return [
        single
        for part in _split_if_known(name, _MAYBE_JOINER, known)
        for one in _split_if_known(part, _SPACED_N, known, holds_known)
        for single in _split_row(one, context)
    ]


def _split_if_known(
    name: str, joiner: re.Pattern[str], known: Known, beside: Known | None = None
) -> list[str]:
    """Split on a joiner when a name beside one is known. "Simon and Garfunkel" is one act.

    `beside` tells whether the text beside a joiner counts, when that's more than a known name.
    """
    parts = [part.strip() for part in joiner.split(name)]
    if len(parts) < 2 or not all(parts) or known(name):
        return [name]
    return parts if any((beside or known)(part) for part in parts) else [name]


def _split_row(name: str, context: Context) -> list[str]:
    """Split names with only spaces between them, when every one of them is known."""
    words = name.split()
    if len(words) < 2 or is_known(name, context):
        return [name]
    names: list[str] = []
    while words:
        sizes = range(min(_LONGEST_NAME, len(words)), 0, -1)
        size = next((n for n in sizes if is_known(" ".join(words[:n]), context)), 0)
        if not size:
            return [name]
        names.append(" ".join(words[:size]))
        words = words[size:]
    return names
