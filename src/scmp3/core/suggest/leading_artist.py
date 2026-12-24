"""Step 4 without a dash: a known artist a title starts with, as in "kaia lou bag it" from another
account. Only names the word lists know for sure count, since any title starts with a word."""

import re

from scmp3.core.suggest import title_order
from scmp3.core.suggest.credit_names import title_artist_names
from scmp3.core.suggest.draft import ARTIST_KINDS, Context, Draft, has_words
from scmp3.core.suggest.known_names import in_lists, is_listed
from scmp3.core.suggest.names import accent_key
from scmp3.core.suggest.words import pattern

# The most words looked at, enough for "juice wrld & trippie redd".
_MOST_WORDS = 6
_WORD = re.compile(r"\S+")
# A joiner after the name means the credit goes on, and an "'s" that it's about the artist.
_GOES_ON = re.compile(r"\s*(?:[,&+/'\u2019-]|(?:x|and|n|vs\.?)\s)", re.IGNORECASE)
_SEPARATORS = re.compile(r"\s*[~:|]?\s*")


def claim_leading_artist(draft: Draft, context: Context) -> None:
    """Claim the artist at the start of a title no other rule found an artist in."""
    if context.source.kind != "soundcloud" or _has_artist(draft):
        return
    masked = draft.masked()
    end = _known_end(masked, context)
    if end is None:
        return
    rest_at = _SEPARATORS.match(masked, end).end()
    rest = masked[rest_at:]
    if _GOES_ON.match(masked, end) or not has_words(rest) or not _is_a_title(rest, context):
        return
    start = len(masked) - len(masked.lstrip())
    names = tuple(title_artist_names(masked[start:end], context))
    # "Travis Scott Flow" may be anybody's song about him.
    sure = rest.strip().casefold() not in context.words.about_the_artist
    draft.claim("artist_from_title", start, rest_at, enabled=sure, names=names, part_end=rest_at)


def _has_artist(draft: Draft) -> bool:
    """Whether a rule already took, dropped or offered an artist in the title."""
    return any(claim.kind in ARTIST_KINDS for claim in draft.claims)


def _known_end(text: str, context: Context) -> int | None:
    """Where the longest run of known artists at the start of `text` ends."""
    ends = [match.end() for match in _WORD.finditer(text)][:_MOST_WORDS]
    for end in reversed(ends):
        typed = text[:end].strip()
        names = title_artist_names(typed, context)
        # Typed in full, since "nett worth" doesn't start with Nettspend.
        in_full = all(accent_key(name) in accent_key(typed) for name in names)
        if names and in_full and all(_is_sure(name, context) for name in names):
            return end
    return None


def _is_sure(name: str, context: Context) -> bool:
    """Whether a name is a known artist's, and neither an ordinary word nor the uploader's own."""
    words = context.words
    ordinary = words.ordinary_names | words.ordinary_at_start
    known = in_lists(name, words.known_artists) and not in_lists(name, ordinary)
    return known and not is_listed(name, context)


def _is_a_title(rest: str, context: Context) -> bool:
    """Whether what follows the name can be the song's title, unlike "type beat" or "remix"."""
    if title_order.only_describes(rest, context):
        return False
    return not pattern(rf"^\W*(?:{context.words.feature}|type|typebeat|unreleased)(?!\w)").search(
        rest
    )
