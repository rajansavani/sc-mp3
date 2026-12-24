"""Splitting artist credits into names: featured names, a publisher's list, a credit from the
title, and the parts a credit joins, for matching only."""

import functools
import re
from collections.abc import Iterable, Sequence

from scmp3.core.suggest.brackets import CLOSERS, OPENERS
from scmp3.core.suggest.names import any_same_artist, dedupe, dedupe_artists, strip_invisible
from scmp3.core.suggest.words import Wordlists, pattern, phrase_pattern

# Symbols that join artists in one credit, as in "Kaia & Lou V" or "Kaia x Lou V".
JOINERS = "\\s*[,&+]\\s*|\\s+[xX\u00d7]\\s+"
# Featured names split on these. Never on " and ", because of bands like "Simon and Garfunkel".
_LIST_SEPARATORS = re.compile(r"\s*(?:,|&|\+)\s*")
# A credit taken from the title splits only on "+" and a spaced x, so "Chase & Status" stays whole.
_CREDIT_SEPARATORS = re.compile(r"\s*\+\s*")
_SPACED_X = re.compile("\\s+[x\u00d7]\\s+")
_SPACED_CAPITAL_X = re.compile(r"\s+X\s+")
_COMMA = re.compile(r"\s*,\s*")
# The "&" or "and" that ends a comma list, as in "a, b & c" or "a, b, and c".
_LIST_END = re.compile(r"(?:^|\s+)(?:&|and)\s+", re.IGNORECASE)
# Stray characters trimmed off each name. Brackets go only when they're unmatched.
_NAME_TRIM = " ,;:-|"
# A bracketed group with no brackets inside, held whole while featured names are split.
_INNER_GROUP = re.compile(
    "|".join(
        f"{re.escape(o)}[^{re.escape(OPENERS + CLOSERS)}]*{re.escape(c)}"
        for o, c in zip(OPENERS, CLOSERS, strict=True)
    )
)
# The character hold markers are made of. It's taken out of a text before any hold.
_MARK = "\x00"
# Stands in for a part held whole while a text is split: "\x000\x00" for the first one held.
_HELD = re.compile(f"{_MARK}([0-9]+){_MARK}")


def holdable(text: str) -> str:
    """`text` without the marker character, so nothing in it can pass for a hold marker."""
    return text.replace(_MARK, "")


def hold(text: str, regex: re.Pattern[str], held: list[str]) -> str:
    """`text` with each match of `regex` moved into `held`, behind a marker a split leaves alone.

    `text` comes from `holdable`, or from an earlier hold on the same `held`.
    """

    def set_aside(match: re.Match[str]) -> str:
        held.append(match.group())
        return f"{_MARK}{len(held) - 1}{_MARK}"

    return regex.sub(set_aside, text)


def release(text: str, held: list[str]) -> str:
    """`text` with each part in `held` put back, parts held inside other parts too."""
    # A held part only has markers for parts held before it, so this ends.
    while _HELD.search(text):
        text = _HELD.sub(lambda match: held[int(match[1])], text)
    return text


def hold_names(text: str, names: Iterable[str], joiners: str, held: list[str]) -> str:
    """`text` with each of `names` that `joiners` would split held whole, longest first.

    So a listed "Chase & Status" stays one name while "Chase & Status vs. Kaia" is split.
    """
    # Without the marker character, so a held name can't match part of a marker.
    holdable_names = [holdable(name) for name in names]
    joined = [name for name in holdable_names if len(_parts(name, joiners)) > 1]
    for name in sorted(joined, key=len, reverse=True):
        text = hold(text, pattern(phrase_pattern(name)), held)
    return text


def has_joiner(name: str) -> bool:
    """Whether a name joins names with a symbol of its own, like "Chase & Status" or "Tyler, The
    Creator". A "vs." or "b2b" doesn't count."""
    return len(_parts(name, JOINERS)) > 1


def credit_parts(text: str, words: Wordlists, whole: Iterable[str] = ()) -> list[str]:
    """The names a credit joins, for matching only: "Kaia vs. Lou V" gives Kaia and Lou V.

    The credit itself is never split this way, so "Chase & Status" stays one artist. Each name in
    `whole` stays one part, like a listed "Chase & Status" in "Chase & Status vs. Kaia".
    """
    held: list[str] = []
    credit_joiners = _credit_joiners(words)
    text = hold_names(holdable(text), whole, credit_joiners, held)
    return [release(part, held) for part in _parts(text, credit_joiners)]


def _parts(text: str, joiners: str) -> list[str]:
    """`text` split on `joiners`, without the empty parts."""
    return [part for part in pattern(joiners).split(text) if part.strip()]


def split_around(credit: str, listed: Sequence[str], words: Wordlists) -> list[tuple[str, bool]]:
    """A credit split around the names in `listed`, each piece with whether it's one of them.

    "Obito & Lou V x Mara" around Obito gives Obito, then "Lou V x Mara". A credit that names none
    of them stays one piece, and one that names only them, like "Kaia vs. Lou V", gives each. A
    listed name with a joiner of its own, like "Chase & Status", is one name here too.
    """
    held: list[str] = []
    credit_joiners = _credit_joiners(words)
    text = hold_names(holdable(credit), listed, credit_joiners, held)
    tokens = [release(token, held) for token in pattern(f"({credit_joiners})").split(text)]
    parts, joiners = tokens[0::2], tokens[1::2]
    pieces: list[tuple[str, bool]] = []
    run = ""
    # Parts that aren't listed stay joined to each other, with the joiners typed between them.
    for index, part in enumerate(parts):
        if any_same_artist([part], listed):
            pieces += [(run, False), (part, True)]
            run = ""
        elif run:
            run += joiners[index - 1] + part
        else:
            run = part
    pieces.append((run, False))
    return [(piece.strip(), is_listed) for piece, is_listed in pieces if piece.strip()]


def _credit_joiners(words: Wordlists) -> str:
    """A regex for what joins the names in one credit: `JOINERS`, or a spaced "vs." or "b2b"."""
    return rf"{JOINERS}|\s+{words.together}\s+"


def comma_parts(name: str) -> list[str]:
    """The names a string lists with commas, for matching only: "Rival, Cadmium" gives two.

    The string itself is never split, so "Tyler, The Creator" stays one artist.
    """
    parts = [part.strip() for part in name.split(",")]
    if len(parts) < 2:
        return []
    return [part for part in parts if part]


def split_names(text: str, whole: Iterable[str] = ()) -> list[str]:
    """Split featured names like "A, B & C x D". "Lil Nas X" stays whole: its X isn't spaced.

    Brackets stay whole, so "Lou V (London, UK)" is one name, and so does each name in `whole`,
    like a publisher's "Chase & Status".
    """
    held: list[str] = []
    text = hold_names(holdable(text), whole, JOINERS, held)
    # Innermost first, again and again, so a bracket inside a bracket is held too.
    while _INNER_GROUP.search(text):
        text = hold(text, _INNER_GROUP, held)
    return dedupe(release(name, held) for name in _split(text, _LIST_SEPARATORS))


def split_artist_list(text: str, whole_names: Iterable[str] = ()) -> list[str]:
    """The names a publisher's free-text artist field lists, as in "gunk, zayok, edyn".

    It splits on commas and a spaced x, and on "&" or "and" only where they end a comma list, so
    a lone "Chase & Status" stays whole. `whole_names`, like "Tyler, The Creator", never split.
    """
    held: list[str] = []
    text = holdable(text)
    for name in sorted(whole_names, key=len, reverse=True):
        text = hold(text, pattern(_whole_name_pattern(name)), held)
    parts = _COMMA.split(text)
    if len(parts) > 1:
        parts[-1:] = _split_list_end(parts[-1])
    names = [name for part in parts for name in _split(part, _COMMA, capital_x=False)]
    return dedupe_artists(release(name, held) for name in names)


@functools.lru_cache(maxsize=1024)
def _whole_name_pattern(name: str) -> str:
    """A pattern for a name never split, with "&" and "and" alike and any space after a comma."""
    words = [
        "(?:&|and)" if word.casefold() in ("&", "and") else re.escape(word) for word in name.split()
    ]
    body = r"\s+".join(words).replace(r",\s+", r",\s*")
    return rf"(?<!\w){body}(?!\w)"


def _split_list_end(last: str) -> list[str]:
    """The last part of a comma list, split at the "&" or "and" before its final name."""
    ends = list(_LIST_END.finditer(last))
    if not ends:
        return [last]
    end = ends[-1]
    return [last[: end.start()], last[end.end() :]]


def split_credit(text: str) -> list[str]:
    """Split a credit from the title on "x" and "+" only, so "Chase & Status" stays whole."""
    return _split(text, _CREDIT_SEPARATORS)


def _split(text: str, separators: re.Pattern[str], *, capital_x: bool = True) -> list[str]:
    """Split on `separators`, then on a spaced x inside each part.

    Without `capital_x`, a spaced capital X splits only names in capitals, so "Brand X Music" stays.
    """
    names: list[str] = []
    for part in separators.split(text):
        splitter = _x_splitter(part, capital_x=capital_x)
        names.extend(splitter.split(part) if splitter else [part])
    return dedupe(_trim(name) for name in names)


def _x_splitter(part: str, *, capital_x: bool) -> re.Pattern[str] | None:
    """The spaced x that splits `part`, or None when nothing does."""
    # A name spelled out letter by letter, like "j x s t z e n", has its x as a letter.
    if all(len(word) == 1 for word in part.split()):
        return None
    # Prefer a lowercase " x ", so "Lil Nas X x Kaia" splits in the right place.
    if _SPACED_X.search(part):
        return _SPACED_X
    return _SPACED_CAPITAL_X if capital_x or part.isupper() else None


def _trim(name: str) -> str:
    """A name without stray separators, invisible edges or unmatched brackets.

    "Drake (feat. Rihanna)" keeps its brackets.
    """
    # "@kaia" in a credit is Kaia's handle.
    name = _trim_edges(_trim_edges(name).removeprefix("@"))
    while name and name[-1] in CLOSERS and _count(name, CLOSERS) > _count(name, OPENERS):
        name = _trim_edges(name[:-1])
    while name and name[0] in OPENERS and _count(name, OPENERS) > _count(name, CLOSERS):
        name = _trim_edges(name[1:])
    return name


def _trim_edges(name: str) -> str:
    """`name` without separators, spaces or invisible characters at its edges."""
    while True:
        trimmed = strip_invisible(name.strip(_NAME_TRIM))
        if trimmed == name:
            return name
        name = trimmed


def _count(text: str, chars: str) -> int:
    """How many of `chars` appear in `text`."""
    return sum(text.count(char) for char in chars)
