"""The rules that read a title, in the order they claim its text. An earlier claim wins where two
rules overlap."""

from collections.abc import Callable

from scmp3.core.suggest import (
    artist_end,
    artists,
    bare_producers,
    emoji,
    extras,
    features,
    leading_artist,
    rules,
    uploaders,
)
from scmp3.core.suggest.draft import Context, Draft

Step = Callable[[Draft, Context], None]

# The credits in brackets, and the text around a title that would get in their way.
BRACKET_STEPS: tuple[Step, ...] = (
    extras.claim_track_number,
    extras.claim_file_ending,
    rules.claim_bracket_versions,  # before the other brackets, since keep words are never removed
    extras.claim_bracket_handle,
    rules.claim_bracket_promo,  # before features, so "(With Lyrics)" isn't a feature
    features.claim_bracket_features,
    rules.claim_bracket_producers,
    # After producers, so "(feat. Lou V (prod. Hazy))" leaves the producer credit its own change.
    features.claim_nested_features,
)
# The rest of the title, once its brackets are read.
OPEN_STEPS: tuple[Step, ...] = (
    bare_producers.claim_bare_producers,  # what's left in brackets
    extras.claim_side_comments,
    rules.claim_leading_promo,
    artists.claim_pipe_artist,
    rules.claim_pipe_segment,
    extras.claim_after_credits,
    rules.claim_trailing_promo,
    emoji.claim_emoji,
    rules.claim_inline_producers,
    artist_end.claim_artist_at_end,  # before the dash split, so "Numb - Linkin Park" isn't one
    artists.claim_title_artist,
    features.claim_inline_features,
    features.claim_short_features,
    leading_artist.claim_leading_artist,
    extras.claim_handle,
    rules.claim_custom_words,
    # Again, for promo that only ends the title once a feature is claimed: "Song FREE DL ft. X".
    rules.claim_trailing_promo,
    extras.claim_after_credits,
    emoji.claim_remaining_emoji,  # last, once everything around each emoji is claimed
)
TITLE_STEPS = (*BRACKET_STEPS, *OPEN_STEPS)
# The rules for a publisher artist name such as "Kaia feat. Lou V".
ARTIST_FIELD_STEPS: tuple[Step, ...] = (
    features.claim_bracket_features,
    features.claim_nested_features,
    features.claim_inline_features,
    extras.claim_bracket_handle,
)
# The rules for the uploader's name, which becomes the artist when nothing else names one.
UPLOADER_STEPS: tuple[Step, ...] = (
    uploaders.claim_fan_ending,
    extras.claim_bracket_handle,
    emoji.claim_emoji,
    emoji.settle_emoji,
)
