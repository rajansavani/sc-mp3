"""A single's album name: the song's title and version, without its artists and features.

The title is read with the engine's own rules, so a version or a feature means the same here as in
the suggestion. Promo and producer credits that are still in the title stay in the album.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import replace

from scmp3.core.models import Settings, SourceInfo
from scmp3.core.suggest import artist_end, artists, features, rules
from scmp3.core.suggest.draft import VERSION, Claim, Context, Draft, has_words, trim_separators
from scmp3.core.suggest.name_splits import comma_parts, credit_parts, split_names
from scmp3.core.suggest.names import any_same_artist, bare_name, name_key
from scmp3.core.suggest.title_text import title_and_version
from scmp3.core.suggest.words import Wordlists, pattern, phrase_pattern

# "Kaia's Song" is about Kaia, and doesn't credit her.
_NOT_POSSESSIVE = r"(?!['\u2019]\w)"
# A word of four or more letters, which is enough to tie "KAIA LOU VEE" to "Kaia Trilogy".
_LONG_WORD = re.compile(rf"(?<![\w'\u2019])[^\W\d_]{{4,}}(?!\w){_NOT_POSSESSIVE}")
# The comma in a number like "10,000", which doesn't make a list.
_THOUSANDS_COMMA = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
# What stores put after a single's name, as in "Paper Moon - Single" or "Paper Moon (Single)".
_SINGLE_SUFFIX = re.compile(r"(?<=\S)(?:\s+-\s+single|\s*\(single\)|\s*\[single\])$", re.IGNORECASE)


def song_title(
    title: str, credited: Sequence[str], uploader: str, settings: Settings, words: Wordlists
) -> str:
    """`title` without artists or features, or as it is when nothing else would be left.

    `credited` has the artists the track credits, main and featured.
    """
    source = SourceInfo(kind="soundcloud", id="", url="", title=title, uploader=uploader)
    context = Context(source, settings, words, publisher=tuple(credited), uploader=uploader)
    draft = Draft(rules.normalize(title))
    for step in _STEPS:
        step(draft, context)
    draft.claims = [
        claim
        if claim.kind == VERSION
        else replace(claim, enabled=_is_credit(draft, claim, context))
        for claim in draft.claims
    ]
    if not any(claim.enabled for claim in draft.claims if claim.kind != VERSION):
        return title.strip()
    base_title, version = title_and_version(draft, words, caps_on=False)
    return rules.tidy(base_title + (version or "")) or title.strip()


def without_single_suffix(album: str) -> str:
    """An album's name without the " - Single" or "(Single)" stores put after it."""
    return _SINGLE_SUFFIX.sub("", rules.normalize(album))


def same_title(title: str, other: str) -> bool:
    """Whether two titles match, ignoring case, spacing and the kind of dash."""
    return name_key(rules.normalize(title)) == name_key(rules.normalize(other))


def _claim_artist_brackets(draft: Draft, context: Context) -> None:
    """Claim brackets that list artists, like "(kaia, lou v)", as "all in title" writes them."""
    groups = [*draft.groups(), *draft.nested_groups()]
    # Outer brackets first, so "(kaia (UK), lou v)" goes whole.
    for group in sorted(groups, key=lambda group: group.start):
        if _is_comma_list(group.inner) or _lists_artists(group.inner, context):
            draft.claim_credit("extract_feature", group)


# The engine's title rules that find versions, features and artists, in the engine's order.
_STEPS = (
    rules.claim_bracket_versions,
    rules.claim_bracket_promo,
    features.claim_bracket_features,
    rules.claim_bracket_producers,
    features.claim_nested_features,
    _claim_artist_brackets,
    artists.claim_pipe_artist,
    rules.claim_inline_producers,
    artist_end.claim_artist_at_end,
    artists.claim_title_artist,
    features.claim_inline_features,
)


def _is_credit(draft: Draft, claim: Claim, context: Context) -> bool:
    """Whether a claim is on an artist or a feature, so its text leaves the album."""
    if claim.kind != "artist_from_title":
        return claim.enabled and claim.kind in ("extract_feature", "strip_redundant_artist")
    # The whole part, since "(hazy)" in "kaia lou mara (hazy) - Paper Moon" has its own claim.
    start, end = trim_separators(draft.text, claim.start, claim.part_end or claim.end)
    part = draft.text[start:end]
    return _mentions_an_artist(part, context) or _shares_a_long_word(part, context.uploader)


def _lists_artists(text: str, context: Context) -> bool:
    """Whether `text` credits an artist of the track: as one of the names it joins, or with
    nothing but their names in it, as in "kaia lou". "Kaia Sessions" is a subtitle."""
    credited = context.publisher
    if any_same_artist([text, *credit_parts(text, context.words, credited)], credited):
        return True
    # Without a "b2b" left at the start, as in "b2b Kaia".
    rest = pattern(context.words.together).sub(" ", text)
    # Longest first, so "Lou V" goes before "Lou" can leave its "V" behind.
    for name in sorted(_bare_names(credited), key=len, reverse=True):
        rest = pattern(phrase_pattern(name)).sub(" ", rest)
    return has_words(text) and not has_words(rest)


def _mentions_an_artist(text: str, context: Context) -> bool:
    """Whether `text` has an artist of the track or the uploader in it as whole words, as "kaia lou
    mara" has Kaia."""
    names = [*context.publisher, context.uploader]
    if any_same_artist([text, *credit_parts(text, context.words, names)], names):
        return True
    return any(
        pattern(phrase_pattern(name) + _NOT_POSSESSIVE).search(text) for name in _bare_names(names)
    )


def _bare_names(names: Iterable[str]) -> list[str]:
    """The names without the symbols at their edges, so "kaia" in a title matches "Kaia ✧"."""
    return [bare for bare in map(bare_name, names) if bare]


def _is_comma_list(text: str) -> bool:
    """Whether `text` lists names with commas. A comma inside brackets of its own doesn't count."""
    text = _THOUSANDS_COMMA.sub("", text)
    return len(comma_parts(text)) > 1 and len(split_names(text)) > 1


def _shares_a_long_word(text: str, other: str) -> bool:
    """Whether two texts share a word of four or more letters, ignoring case."""
    words, other_words = (set(_LONG_WORD.findall(name_key(value))) for value in (text, other))
    return bool(words & other_words)
