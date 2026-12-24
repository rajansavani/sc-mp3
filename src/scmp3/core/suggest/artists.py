"""Step 4 of the suggestion engine: the artist in the title. Step 5 is in `features.py`."""

from dataclasses import dataclass
from typing import Literal

from scmp3.core.suggest import decorations, file_names, rules, title_order, uploaders, youtube
from scmp3.core.suggest.credit_names import title_artist_names
from scmp3.core.suggest.draft import (
    VERSION,
    Claim,
    Context,
    Draft,
    has_words,
    outside_brackets,
    spaced_dashes,
    trim_separators,
)
from scmp3.core.suggest.known_names import is_known
from scmp3.core.suggest.name_splits import JOINERS, credit_parts
from scmp3.core.suggest.names import any_same_artist, channel_key, same_artist, strip_invisible
from scmp3.core.suggest.words import Wordlists, pattern, phrase_pattern

Ending = Literal["version", "title", "unclear"]


@dataclass(frozen=True)
class Segment:
    """A part of the title between spaced dashes."""

    start: int
    end: int
    dash: int  # where the dash before it is; the first part has none, so its own start


@dataclass(frozen=True)
class ArtistPart:
    """The text before a title's artist separator, read as a possible artist credit."""

    start: int
    end: int  # where the credit ends, before any feature keyword
    part_end: int  # where the separator after it is
    text: str
    redundant: bool  # it's the uploader
    from_publisher: bool  # it's a publisher artist, or names one
    is_list: bool  # it joins several artists, or has a feature
    has_feature: bool
    wrapped: tuple[Claim, ...] = ()  # emoji claims around it that go with it


def claim_title_artist(draft: Draft, context: Context) -> None:
    """Step 4: read "Artist - Title", after setting aside a " - VIP Mix" style version."""
    masked = draft.masked()
    segments = dash_segments(masked, title_order.title_dashes(masked, context))
    if len(segments) < 2:
        return
    part = read_artist_part(draft, context, segments[0].start, segments[1].dash)
    if part is None:
        return
    last = segments[-1]
    # "Song - feat. Lou V" has nothing but the feature after its dash.
    if len(segments) == 2 and _is_only_a_feature(masked[last.start : last.end], context):
        return
    ending = _read_ending(len(segments), part, masked[last.start : last.end], context)
    if ending == "version":
        draft.claim(VERSION, last.dash, last.end)
        if len(segments) == 2:
            return
    _claim_artist_part(draft, context, part, unclear=ending == "unclear")


def _is_only_a_feature(text: str, context: Context) -> bool:
    """Whether a part of the title starts with a feature keyword, so it's all credit."""
    return bool(pattern(rf"^{context.words.feature}\s").search(text))


def claim_pipe_artist(draft: Draft, context: Context) -> None:
    """Step 4 with a pipe: in "Kaia | Midnight Drive" from Kaia, the pipe works like the dash."""
    masked = draft.masked()
    pipe = rules.PIPES.search(masked)
    if pipe is None or not has_words(masked[pipe.end() :]):
        return
    # The pipe in "Kaia - Song (Album | Mixer)" divides what's in the bracket.
    if pipe.start() not in outside_brackets(masked, rules.PIPES):
        return
    part = read_artist_part(draft, context, 0, pipe.start())
    if part is None:
        return
    # A channel's "Okoye | Boiler Room London" names the artist first and the event after.
    from_channel = (
        uploaders.is_label(context)
        and not any(dash < pipe.start() for dash in spaced_dashes(masked))
        and not _names_promo_or_label(masked[pipe.end() :], context)
    )
    from_channel = from_channel and not title_order.only_describes(masked[pipe.end() :], context)
    if part.redundant or part.from_publisher or from_channel:
        _claim_artist_part(draft, context, part, unclear=False)


def _names_promo_or_label(text: str, context: Context) -> bool:
    """Whether text after a pipe is promo or a label tag, like "Monstercat Release".

    The channel's own event, like "Boiler Room London: Beeyou Records", is neither.
    """
    words = context.words
    promo = pattern(f"{words.promo}|{words.promo_tail}")
    if promo.search(text) or pattern(rf"{words.promo_bracket_endings}\W*$").search(text):
        return True
    key, uploader = channel_key(text), channel_key(context.uploader)
    if key == uploader or key in words.channels:
        return True
    # The label words in an event's name, like "Records" in a host's, don't make it a label tag.
    if uploader and key.startswith(uploader):
        return False
    return bool(pattern(words.label_words).search(text))


def read_artist_part(
    draft: Draft, context: Context, start: int, part_end: int
) -> ArtistPart | None:
    """Read the text between `start` and the separator at `part_end` as an artist credit."""
    masked = draft.masked()
    start, end = trim_separators(masked, start, part_end)
    feature = pattern(context.words.feature).search(masked, start, end)
    if feature:
        start, end = trim_separators(masked, start, feature.start())
    # A closing bracket left by a credit cut short, as in "Kaia (feat. Lou V (prod. Hazy))".
    while end > start and rules.ends_with_stray_closer(masked[start:end]):
        start, end = trim_separators(masked, start, end - 1)
    bounds = decorations.artist_bounds(draft, context, start, end, part_end)
    start, end = bounds.start, bounds.end
    text = strip_invisible(decorations.part_text(draft, bounds))
    # A name of only symbols, like "✝✝✝", counts only as the uploader or a listed artist spells it.
    if not text or (not has_words(text) and not decorations.spelled_with_symbols(text, context)):
        return None
    has_feature = feature is not None or any(
        claim.kind == "extract_feature" and start <= claim.start < part_end
        for claim in draft.claims
    )
    return ArtistPart(
        start=start,
        end=end,
        part_end=part_end,
        text=text,
        redundant=same_artist(text, context.uploader),
        from_publisher=_names_publisher(text, context),
        is_list=has_feature or _is_collaboration(text, context.words),
        has_feature=has_feature,
        wrapped=bounds.wrapped,
    )


def _read_ending(parts: int, part: ArtistPart, ending: str, context: Context) -> Ending:
    """Whether the last " - " part is the version, the title, or too unclear to decide."""
    words = context.words
    if parts > 2:
        return "version" if rules.is_dash_version(ending, words) else "title"
    if part.redundant or part.from_publisher:
        return "title"
    if any(is_known(name, context) for name in title_artist_names(part.text, context)):
        return "title"
    if not rules.is_dash_version(ending, words):
        # "Song - ambient" is a title and what it sounds like.
        describes = title_order.only_describes(ending, context)
        version = parts == 2 and title_order.is_a_version(ending, context)
        return "unclear" if describes or version else "title"
    # The publisher names the artist, so "Midnight Drive - Lou V Remix" is title and version.
    if context.publisher:
        return "version"
    # From a label, "Kaia - Live" may be artist and title, the same shape as "Song - VIP".
    one_word_from_label = uploaders.is_label(context) and len(ending.split()) == 1
    if rules.is_bare_version(ending, words) and not one_word_from_label:
        return "version"
    return "unclear"


def _claim_artist_part(draft: Draft, context: Context, part: ArtistPart, *, unclear: bool) -> None:
    """Claim the artist part: dropped when it's the uploader, else taken as the artist."""
    # Emoji that wrap the part, as in "⚡ Kaia ⚡", go with it rather than staying behind.
    draft.claims = [claim for claim in draft.claims if claim not in part.wrapped]
    if part.redundant:
        draft.claim("strip_redundant_artist", part.start, part.end, part_end=part.part_end)
        return
    draft.claim(
        "artist_from_title",
        part.start,
        part.end,
        enabled=not unclear and _is_an_artist(draft, context, part),
        names=tuple(title_artist_names(part.text, context)),
        part_end=part.part_end,
    )


def _is_an_artist(draft: Draft, context: Context, part: ArtistPart) -> bool:
    """Whether an artist part is surely one, so the split starts on."""
    if part.from_publisher:
        return True
    if context.source.kind == "soundcloud":
        # Most titles with a dash are "Artist - Title" here, whoever posted them.
        whole = draft.masked()[part.start : part.part_end]
        return title_order.reads_as_artists(whole, context)
    # An uploader who made the version, as in "obvious - oklou (tikkoii edit)", is an artist,
    # though the publisher names someone else. A known channel or label still counts as one.
    differs = uploaders.differs_from_publisher(context) and not _version_by_uploader(draft, context)
    return (
        part.is_list
        or differs
        or uploaders.is_channel(context)
        or youtube.names_another_artist(draft, context)
        or _names_a_tagless_files_artist(context)
    )


def _names_a_tagless_files_artist(context: Context) -> bool:
    """Whether the title is the name of a file with no artist tag, like "Kaia - Song.mp3"."""
    return file_names.is_from_file_name(context.source) and not context.uploader.strip()


def _version_by_uploader(draft: Draft, context: Context) -> bool:
    """Whether a version in the title names the uploader, as "(tikkoii edit)" from tikkoii does."""
    uploader = context.uploader.strip()
    if not has_words(uploader):
        return False
    named = pattern(rf"{phrase_pattern(uploader)}(?:'s)?\s+{context.words.made_by}")
    return any(claim.kind == VERSION and named.search(draft.span(claim)) for claim in draft.claims)


def dash_segments(masked: str, cuts: list[int]) -> list[Segment]:
    """The non-empty parts of the text between the dashes at `cuts`, trimmed of separators."""
    bounds = [-1, *cuts, len(masked)]
    segments: list[Segment] = []
    for index in range(len(bounds) - 1):
        start, end = trim_separators(masked, bounds[index] + 1, bounds[index + 1])
        if start < end:
            segments.append(Segment(start, end, bounds[index] if index else start))
    return segments


def _is_collaboration(text: str, words: Wordlists) -> bool:
    """Whether a credit joins several artists, as in "Kaia & Lou V" or "Kaia vs. Lou V"."""
    return bool(pattern(JOINERS).search(text) or pattern(words.together).search(text))


def _names_publisher(text: str, context: Context) -> bool:
    """Whether a credit is a publisher artist, whole or by one of the names it joins."""
    parts = credit_parts(text, context.words, context.publisher)
    return any_same_artist([text, *parts], context.publisher)
