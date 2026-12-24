"""Where a title's parts divide, and which side of the dash its artist is on, from what's known
about the names in it. "Artist - Title" is the usual order, and "Title - Artist" happens too."""

import re

from scmp3.core.suggest import rules, uploaders
from scmp3.core.suggest.brackets import OPENERS
from scmp3.core.suggest.credit_names import title_artist_names
from scmp3.core.suggest.draft import (
    VERSION,
    Context,
    Draft,
    has_words,
    outside_brackets,
    spaced_dashes,
    trim_separators,
)
from scmp3.core.suggest.known_names import is_known, is_known_anywhere
from scmp3.core.suggest.words import pattern, phrase_pattern

# A dash with a space on one side only, as in "Kaia- Song" or "Kaia -Song".
_LOOSE_DASH = re.compile(r"(?<=[^\s-])-(?=\s)|(?<=\s)-(?=[^\s-])")
# A hyphen with no spaces, as in "Lou V-Song". It counts only when one whole side is known.
_TIGHT_DASH = re.compile(r"(?<=[^\s-])-(?=[^\s-])")
# "Kaia type beat" is in the style of Kaia, and credits nobody.
_TYPE_BEAT = re.compile(r"\btype\s*beat\b", re.IGNORECASE)
_LAST_BRACKETS = re.compile(r"(?:\s*[(\[{][^()\[\]{}]*[)\]}])+\s*$")
# More words than this before the dash read as a title, unless they list several names.
_MOST_NAME_WORDS = 6
# This many words before the dash read as a title when the part after it lists names.
_LONG_TITLE_WORDS = 4
_SPACED_X = re.compile(r"\s[x\u00d7]\s", re.IGNORECASE)


def title_dashes(text: str, context: Context) -> list[int]:
    """Where the dashes that divide a title are.

    One with a single space or none counts when it's the only one, and the name beside it is known.
    """
    spaced = spaced_dashes(text)
    if spaced:
        return spaced
    loose = outside_brackets(text, _LOOSE_DASH)
    if len(loose) == 1:
        sides = _sides(text, loose[0], context)
        beside = [name for side in sides for name in _names(side, context)]
        return loose if any(is_known_anywhere(name, context) for name in beside) else []
    tight = outside_brackets(text, _TIGHT_DASH)
    if loose or len(tight) != 1:
        return []
    sides = [side.strip() for side in _sides(text, tight[0], context)]
    return tight if any(is_known_anywhere(side, context) for side in sides) else []


def _sides(text: str, dash: int, context: Context) -> tuple[str, str]:
    """The text before a dash, and after it up to a feature."""
    return text[:dash], credit_before_keywords(text[dash + 1 :], context)


def credit_before_keywords(text: str, context: Context) -> str:
    """The start of `text`, up to a feature keyword, as "Kaia " is of "Kaia ft. Lou V"."""
    feature = pattern(context.words.feature).search(text)
    return text[: feature.start()] if feature else text


def last_credit(draft: Draft, context: Context, dashes: list[int]) -> tuple[int, int, int]:
    """The dash before the last part of a title that may name its artist, and where that part's
    credit starts and ends.

    A last part such as "- Slowed" is passed over. The credit ends at a feature, a bracket, a
    version or other claimed text, as in "obvious - oklou (tikkoii edit) ✧" or "Song - Kaia +
    slowed".
    """
    masked = draft.masked()
    dash, limit = dashes[-1], len(masked)
    if len(dashes) > 1 and only_describes(masked[dash + 1 :], context):
        dash, limit = dashes[-2], dash
    credit = credit_before_keywords(masked[dash + 1 : limit], context)
    ending = pattern(rf"\s+[{re.escape(OPENERS)}]|\W*\s{context.words.after_names}").search(credit)
    if ending:
        name = credit[: ending.start()]
        known = any(is_known_anywhere(one, context) for one in _names(name, context))
        # "Song - Ultra Slowed" names nobody.
        if has_words(name) and (known or not rules.is_dash_version(credit, context.words)):
            credit = name
    start, end = trim_separators(masked, dash + 1, dash + 1 + len(credit))
    return dash, start, min(end, draft.next_claim_start(start))


def artist_ends_title(draft: Draft, context: Context, dashes: list[int], end: str) -> bool:
    """Whether a title is in "Title - Artist" order, given its dashes and the credit at its end."""
    first = draft.masked()[: dashes[0]]
    if not has_words(end) or rules.is_dash_version(end, context.words):
        return False
    first_names = _names(credit_before_keywords(first, context), context)
    end_names = _names(end, context)
    if any(is_known(name, context) for name in first_names):
        return False
    if any(is_known_anywhere(name, context) for name in end_names):
        return True
    # The rest is about a title with one dash, and the shape of the text on each side of it. A
    # label's "Kaia (VIP Mix) - Song" has the version beside the artist.
    if len(dashes) > 1 or uploaders.is_label(context) or any(char in OPENERS for char in end):
        return False
    if only_describes(end, context) or not reads_as_artists(end, context):
        return False
    # "The Song That Has a Long Name - Kaia x Lou V" lists its artists.
    long_title = len(first_names) == 1 and len(first.split()) >= _LONG_TITLE_WORDS
    lists_names = bool(_SPACED_X.search(end)) and not pattern(context.words.together).search(first)
    return (
        (long_title and lists_names)
        or _ends_in_version(draft, first)
        or _ends_in_genre(first, context)
    )


def _ends_in_version(draft: Draft, first: str) -> bool:
    """Whether the first part ends in a version, as titles do in "Song (Lofi Ver.) - Kaia"."""
    # The claimed version is blank in the masked text, so the part's own words end before it.
    end = len(first.rstrip())
    return any(claim.kind == VERSION and end <= claim.start < len(first) for claim in draft.claims)


def _ends_in_genre(first: str, context: Context) -> bool:
    """Whether the first part ends in its genre, as in "Song ( Lofi ) - Kaia" or "Song hardstyle -
    Kaia". A part that's only a genre says nothing."""
    words = context.words
    genre = rf"[{re.escape(OPENERS)}]\s*{words.genres}\W*$|\s{words.song_genres}\W*$"
    return bool(pattern(rf"\w.*(?:{genre})").search(first)) and not only_describes(first, context)


def reads_as_artists(text: str, context: Context) -> bool:
    """Whether a part of the title is short enough for a name, or lists names.

    A compilation's name, as in "Deep House Mix 2026 - ...", isn't an artist.
    """
    if _TYPE_BEAT.search(text):
        return False
    names = title_artist_names(text, context)
    if any(is_known(name, context) for name in names):
        return True
    # "CNCO ft. Little Mix" has the "mix" in the feature.
    credit = credit_before_keywords(text, context)
    if pattern(context.words.not_artists).search(credit):
        return False
    if is_numbered(credit, context) or only_describes(credit, context):
        return False
    return all(len(name.split()) <= _MOST_NAME_WORDS for name in names)


def is_numbered(text: str, context: Context) -> bool:
    """Whether a part of the title is a number, a part of a song or ends in a numbered part, as in
    "12 - Song", "Intro - Song", "Chapter 3 - Song" or "Symphony No. 5 - Song"."""
    number = r"(?:\d+|[ivx]+)"
    part = rf"{context.words.numbered_parts}\s*{number}"
    alone = rf"(?:\d+|{context.words.song_parts})"
    return bool(pattern(rf"^\W*{alone}\W*$|(?<!\w){part}\W*$").search(text))


def is_a_version(ending: str, context: Context) -> bool:
    """Whether a " - " ending is a version once its genre words and last brackets are left out, as
    in "Reggaeton Version (Lou V)", or the uploader's own take, as in "Kaia Hardstyle"."""
    words = context.words
    bare = _LAST_BRACKETS.sub("", ending)
    rest = " ".join(pattern(words.genres).sub(" ", bare).split())
    if rest != ending.strip() and rules.is_dash_version(rest, words):
        return True
    uploader = context.uploader.strip()
    if not has_words(uploader):
        return False
    own = pattern(phrase_pattern(uploader)).search(bare)
    return bool(own and pattern(rf"{words.genres}|{words.made_by}").search(bare[own.end() :]))


def only_describes(ending: str, context: Context) -> bool:
    """Whether a " - " ending has only genres and version words, as in "Song - ambient"."""
    if _TYPE_BEAT.search(ending):
        return True
    words = context.words
    word = rf"(?:{words.genres}|{words.keep_dash}|[+&/x])"
    return bool(pattern(rf"^\W*{word}(?:\s+{word})*\W*$").search(ending))


def _names(text: str, context: Context) -> list[str]:
    """The names a part of the title would credit."""
    start, end = trim_separators(text, 0, len(text))
    return title_artist_names(text[start:end], context)
