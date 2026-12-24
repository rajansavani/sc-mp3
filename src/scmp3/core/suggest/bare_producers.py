"""Step 3 for brackets with only names in them, as in "Song (clay10)" or "Song (me n cranes)".
Underground uploads credit producers this way. The same shape can be part of the title, so each
bracket is weighed: sure ones are removed, likely ones are offered, and the rest stay."""

import re
import unicodedata
from typing import Literal

from scmp3.core.suggest.draft import Context, Draft, Group, has_words
from scmp3.core.suggest.known_names import in_lists, is_known_artist_only, is_known_producer
from scmp3.core.suggest.names import any_same_artist, name_key, same_artist
from scmp3.core.suggest.words import pattern

Verdict = Literal["sure", "likely", "no"]

_JOINER = re.compile(r"\s*,\s*(?:n|and|&)\s+|\s*[,&+/]\s*|\s+(?:n|x|and|w)\s+", re.IGNORECASE)
_NAME = re.compile(r"[\w$'\u2019.!@-]+(?:\s+[\w$'\u2019.!@-]+){0,2}")
# Digits inside a name, as in "clay10" or "st47ic", but not a number with a unit, as in "432hz".
# One in capitals, as in "[TG31]", is a label's catalog number.
_DIGIT_NAME = re.compile(r"(?=.*\d)(?=(?:.*[^\W\d_A-Z]){2})(?:[^\WA-Z]{4,}|[A-Z][^\WA-Z]{5,})")
_NUMBER_WORD = re.compile(
    r"(?:v|ver|vol|pt|part|ep|no|take|mix|day|side|ch|act|op|remix)\.?\d+\w?"
    r"|\d+\.?\d*(?:hz|bpm|kbps|kbs|k|d|s|sec|secs|min|mins|hr|hrs|hour|hours|am|pm|th|st|nd|rd|x|p|fps|ft|bit)"
    r"|(?:19|20)\d\d\w*|\w*(?:19|20)\d\d",
    re.IGNORECASE,
)


def claim_bare_producers(draft: Draft, context: Context) -> None:
    """Claim each bracket that names producers without saying "prod"."""
    # A tagged file may have its artists in brackets, as the "all in title" style writes them.
    if context.source.kind == "file":
        return
    for group in draft.groups():
        # A bracket the title starts with, as in "(xavier) song", isn't where credits go.
        if not has_words(draft.text[: group.start]):
            continue
        names = _names_in(group, context)
        if not names:
            continue
        verdict = _weigh(names, context, in_scene=_in_scene(draft, names, context))
        # "hate (being) stuck" has its title on both sides.
        if verdict == "likely" and has_words(draft.masked()[group.end :]):
            continue
        if verdict != "no":
            producers = tuple(name for name in names if name_key(name) != "me")
            draft.claim(
                "remove_producer",
                group.start,
                group.end,
                enabled=verdict == "sure",
                names=producers,
            )


def _names_in(group: Group, context: Context) -> list[str]:
    """The names a bracket holds, or none when it reads as something else."""
    names = [name.strip() for name in _JOINER.split(group.inner) if name.strip()]
    if not names or not all(_NAME.fullmatch(name) for name in names):
        return []
    # Folded, since "slowed" may be typed in bold letters.
    plain = unicodedata.normalize("NFKD", group.inner)
    if pattern(rf"{context.words.keep}|{context.words.genres}").search(plain):
        return []
    words = {word for name in names for word in name_key(name).split()}
    if words & context.words.not_producers or not any(char.isalpha() for char in group.inner):
        return []
    return names


def _in_scene(draft: Draft, names: list[str], context: Context) -> bool:
    """Whether a known artist is on the song or in the bracket, so names like "cranes" or "hazy10"
    in it are producers'. On anybody else's song they may be ordinary words."""
    credited = [context.uploader, *context.publisher, *names]
    words = draft.text.split()
    # The names of up to three words anywhere in the title.
    credited += [
        " ".join(words[start : start + size]) for size in (1, 2, 3) for start in range(len(words))
    ]
    known, ordinary = context.words.known_names, context.words.ordinary_names
    return any(in_lists(name, known) and not in_lists(name, ordinary) for name in credited)


def _weigh(names: list[str], context: Context, *, in_scene: bool) -> Verdict:
    """How sure it is that a bracket's names are its producers.

    `in_scene` says whether a known artist is on the song.
    """
    keys = [name_key(name) for name in names]
    spoken = context.words.not_names_after_short - {"me"}
    # "(her & me)" and "(me and my friends)" name nobody.
    others = [key for key in keys if not same_artist(key, context.uploader)]
    if not names or any(word in spoken for key in others for word in key.split()):
        return "no"
    if len(names) > 1 and "me" in keys:
        return "sure"
    if _names_a_listed_artist(names, context):
        return "no"
    # A known artist's name isn't a producer's, unless a known producer is beside it.
    if any(is_known_artist_only(name, context) for name in names) and not any(
        is_known_producer(name, context) for name in names
    ):
        return "no"
    if len(names) == 1:
        return _weigh_one(names[0], context, in_scene=in_scene)
    if any(_is_producers_name(name, context, in_scene=in_scene) for name in names):
        return "sure"
    return "likely" if all(len(name.split()) == 1 for name in names) else "no"


def _weigh_one(name: str, context: Context, *, in_scene: bool) -> Verdict:
    """How sure it is that one name, or a row of names, is a producer."""
    if _is_producers_name(name, context, in_scene=in_scene):
        return "sure"
    words = name.split()
    if len(words) > 1:
        known = [word for word in words if _is_producers_name(word, context, in_scene=in_scene)]
        if len(known) == len(words):
            return "sure"
        return "likely" if known and name == name.lower() else "no"
    plain_word = name.isalpha() and name.isascii() and name.islower() and len(name) > 2
    offered = is_known_producer(name, context) or _looks_like_a_producers(name, context)
    return "likely" if plain_word or offered else "no"


def _is_producers_name(name: str, context: Context, *, in_scene: bool) -> bool:
    """Whether a name in a bracket is surely a producer's: the uploader's or a known one, or on a
    known artist's song, an ordinary word that's a known name or one that looks like a producer's.
    """
    if same_artist(name, context.uploader):
        return True
    if is_known_producer(name, context) and not in_lists(name, context.words.ordinary_names):
        return True
    return in_scene and (is_known_producer(name, context) or _looks_like_a_producers(name, context))


def _looks_like_a_producers(name: str, context: Context) -> bool:
    """Whether a name has the digits or the ending producers' names often have. So do "4ever" and
    "heartbeats"."""
    if _DIGIT_NAME.fullmatch(name) and not _NUMBER_WORD.fullmatch(name):
        return True
    return bool(pattern(rf"\w{context.words.producer_endings}$").search(name))


def _names_a_listed_artist(names: list[str], context: Context) -> bool:
    """Whether the publisher lists one of `names` beside the uploader, so it's an artist's."""
    others = [name for name in context.publisher if not same_artist(name, context.uploader)]
    return len(context.publisher) > 1 and any_same_artist(names, others)
