"""What an uploader's name says: whether it's a label or channel rather than the artist, and which
artist a fan account such as "kaia archive" or "kaia leaks" is named after."""

import re

from scmp3.core.suggest.draft import Context, Draft, has_words
from scmp3.core.suggest.names import accent_key, any_same_artist, channel_key, name_key
from scmp3.core.suggest.words import pattern

# A second account, as in "kaia 2". Only one digit counts, and only after a known name or another
# ending, since bands are called "Maroon 5" and "Blink 182".
_ACCOUNT_NUMBER = re.compile(r"(?<=\S)\s+[2-9]\s*$")


def is_label(context: Context) -> bool:
    """Whether the uploader looks like a label or channel rather than the artist."""
    return differs_from_publisher(context) or is_channel(context)


def differs_from_publisher(context: Context) -> bool:
    """Whether the publisher names artists and the uploader isn't one of them."""
    return bool(context.publisher) and not any_same_artist([context.uploader], context.publisher)


def is_channel(context: Context) -> bool:
    """Whether the uploader's name is a known channel's, a website's, or has a label word."""
    uploader = context.uploader
    if channel_key(uploader) in context.words.channels:
        return True
    if uploader.strip() in context.words.channels_exact:
        return True
    # A website's name, like "Thissongissick.com", is a channel's.
    if pattern(rf"\w{context.words.domains}\s*$").search(uploader):
        return True
    return bool(pattern(context.words.label_words).search(uploader))


def claim_fan_ending(draft: Draft, context: Context) -> None:
    """Claim what a fan account adds to the artist's name, so the artist is what's left."""
    end = len(draft.text)
    number = _ACCOUNT_NUMBER.search(draft.text)
    if number:
        end = number.start()
    ending = pattern(rf"(?:\s+{context.words.fan_endings})+\s*$").search(draft.text[:end])
    start = ending.start() if ending else end
    known = accent_key(draft.text[:start]) in context.words.known_names
    if not has_words(draft.text[:start]) or name_key(draft.text[:start]) in ("the", "a"):
        return
    # A publisher artist with the full name is an act called "Hidden Archives", unless the artist
    # is known, since SoundCloud fills in the account's own name.
    is_an_act = any(name_key(name) == name_key(draft.text) for name in context.source.artists)
    if known or (ending and not is_an_act):
        draft.claim("remove_promo", start, len(draft.text))
