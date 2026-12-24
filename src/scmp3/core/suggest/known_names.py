"""Which names in a title belong to an artist somebody knows: the source lists it, or
`wordlists.toml` does. It decides what a credit means when its own words don't."""

from collections.abc import Iterable

from scmp3.core.suggest.draft import Context
from scmp3.core.suggest.names import accent_key, any_same_artist, bare_name
from scmp3.core.suggest.words import Wordlists

# A shorter start of a name, like "ka" for Kaia, could be anything.
_SHORT_FORM_LETTERS = 3


def is_known(name: str, context: Context) -> bool:
    """Whether a name in a credit is the uploader, a listed artist or one the word lists know."""
    return is_listed(name, context) or in_lists(name, context.words.known_names)


def is_known_anywhere(name: str, context: Context) -> bool:
    """Whether a name is known even outside a credit, so "future" and "face" don't count."""
    if in_lists(name, context.words.ordinary_names):
        return False
    return is_known(name, context) or short_for(name, context) is not None


def is_known_producer(name: str, context: Context) -> bool:
    """Whether the word lists know a name as a producer's."""
    return in_lists(name, context.words.known_producers)


def is_known_artist_only(name: str, context: Context) -> bool:
    """Whether the word lists know a name as an artist's, and not as a producer's too."""
    return in_lists(name, context.words.known_artists) and not is_known_producer(name, context)


def in_lists(name: str, known: Iterable[str]) -> bool:
    """Whether a name is one of `known`, which holds accent keys."""
    return accent_key(bare_name(name)) in known


def spelled(name: str, words: Wordlists) -> str:
    """A credited name as its artist writes it, when the word lists have it: "Lil Peep" for
    "☆LiL PEEP☆", and "xaviersobased" for "xav"."""
    return words.spellings.get(accent_key(bare_name(name)), name)


def is_listed(name: str, context: Context) -> bool:
    """Whether a name is the uploader's or a publisher artist's."""
    listed = (*context.publisher, context.uploader)
    return any_same_artist([name], [other for other in listed if other.strip()])


def short_for(name: str, context: Context) -> str | None:
    """The uploader or listed artist a name is short for, as "nett" is for Nettspend.

    It's the start of the name, or a longer end of it, cut inside a word: "Shuba" beside a listed
    "Shuba Music" is a name of its own.
    """
    key = bare_name(name).casefold()
    if len(key) < _SHORT_FORM_LETTERS or not key.isalnum():
        return None
    if in_lists(name, context.words.known_artists):
        return None
    for listed in (*context.publisher, context.uploader):
        other = bare_name(listed).casefold()
        if other.startswith(key) and other[len(key) : len(key) + 1].isalpha():
            return listed
        cut = len(other) - len(key)
        inside = cut > 0 and other[cut - 1].isalpha()
        if len(key) > _SHORT_FORM_LETTERS and inside and other.endswith(key):
            return listed
    return None
