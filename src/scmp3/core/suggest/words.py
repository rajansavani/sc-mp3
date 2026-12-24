"""The word lists in `wordlists.toml`, loaded once and turned into regular expressions."""

import functools
import re
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from importlib import resources

from scmp3.core.suggest.names import accent_key, channel_key

# A pattern that never matches, for an empty list.
NEVER = r"(?!)"


@dataclass(frozen=True)
class Wordlists:
    """Each list as a regex alternation of whole words, ready to go in a bigger pattern."""

    promo: str
    promo_tail: str
    promo_bracket_only: str
    promo_bracket_endings: str
    promo_alone: str  # sure promo at the end, even one word alone
    promo_after_credit: str  # promo at the end only after a credit
    file_endings: str  # dot included
    producer: str
    producer_remix: str  # words that make a producer credit a remix
    producer_bracketed: str  # keywords only right after a bracket opens
    producer_endings: str  # what a producer's own name often ends in
    not_producers: frozenset[str]  # casefolded words that fill a bracket and name nobody
    feature: str
    feature_bracketed: str
    feature_short: str  # "w" and "w/", outside brackets
    not_names: frozenset[str]  # casefolded
    not_names_after_short: frozenset[str]  # casefolded, with `not_names` in it
    joke_starts: tuple[str, ...]  # casefolded
    uncertain_after: str
    part_words: str
    keep: str  # every keep word, for brackets
    keep_strong: str  # the keep words that protect a bracket from promo removal
    keep_dash: str  # the keep words that also mark a " - " ending as a version
    keep_leads: str
    after_names: str  # version words that end a list of names outside brackets
    genres: str
    song_genres: str  # the genres people type after a song's name
    made_by: str  # the keep words after the name of whoever made the version
    label_words: str
    channels: frozenset[str]  # channel keys
    channels_exact: frozenset[str]  # names matched exactly as written
    domains: str  # top-level domains, dot included
    fan_endings: str  # what a fan account adds to the artist's name
    together: str
    whole_names: tuple[str, ...]  # matched ignoring case
    numbered_parts: str  # words before the number of a track, a part or a movement
    song_parts: str  # the parts of a song that a dash can follow, as in "Intro - Song"
    not_artists: str  # words that make the text before a dash a compilation
    known_artists: frozenset[str]  # accent keys
    known_names: frozenset[str]  # accent keys of the artists and the producers
    known_producers: frozenset[str]  # accent keys
    spellings: Mapping[str, str]  # by accent key, how each known name is written
    ordinary_at_start: frozenset[str]  # accent keys of names that start ordinary titles
    about_the_artist: frozenset[str]  # casefolded words that make a title about an artist
    ordinary_names: frozenset[str]  # accent keys of the known names that are ordinary words
    caps_keep: frozenset[str]  # uppercase
    video_labels: str  # YouTube's, marking another artist's song


@functools.cache
def load_wordlists() -> Wordlists:
    """Read `wordlists.toml` from the package. Cached, so the file is read once per process."""
    source = resources.files(__package__).joinpath("wordlists.toml")
    data = tomllib.loads(source.read_text(encoding="utf-8"))
    keep, promo, features = data["keep"], data["promo"], data["features"]
    producer, artists = data["producer"], data["artists"]
    spellings = {accent_key(name): name for name in [*artists["producers"], *artists["known"]]}
    spellings |= {accent_key(form): name for form, name in artists["other_forms"].items()}
    return Wordlists(
        promo=alternation(promo["phrases"]),
        promo_tail=alternation(promo["with_tail"]),
        promo_bracket_only=alternation(promo["bracket_only"]),
        promo_bracket_endings=alternation(promo["bracket_endings"]),
        promo_alone=alternation(promo["sure_alone"]),
        promo_after_credit=alternation(promo["after_credit"]),
        file_endings=alternation(promo["file_endings"]),
        producer=alternation(producer["keywords"]),
        producer_remix=alternation(producer["remixes"]),
        producer_bracketed=alternation(producer["bracket_keywords"]),
        # A part of a word, so without the boundaries `alternation` puts around whole words.
        producer_endings="(?:" + "|".join(map(re.escape, producer["name_endings"])) + ")",
        not_producers=_casefolded(producer["not_names"]),
        feature=alternation(features["keywords"]),
        feature_bracketed=alternation(features["bracket_keywords"]),
        feature_short=alternation(features["short_keywords"]),
        not_names=_casefolded(features["not_names"]),
        not_names_after_short=_casefolded(
            [*features["not_names"], *features["not_names_after_short"]]
        ),
        joke_starts=tuple(word.casefold() for word in features["joke_starts"]),
        uncertain_after=alternation(features["uncertain_after"]),
        part_words=alternation(features["part_words"]),
        keep=alternation([*keep["words"], *keep["bracket_only"]]),
        keep_strong=alternation(
            word for word in [*keep["words"], *keep["bracket_only"]] if word not in keep["weak"]
        ),
        keep_dash=alternation(keep["words"]),
        keep_leads=alternation(keep["leads"]),
        after_names=alternation(keep["after_names"]),
        genres=alternation(keep["genres"]),
        song_genres=alternation(keep["song_genres"]),
        made_by=alternation(keep["made_by"]),
        label_words=alternation(data["labels"]["words"]),
        channels=frozenset(channel_key(name) for name in data["labels"]["channels"]),
        channels_exact=frozenset(data["labels"]["channels_exact"]),
        domains=alternation(data["labels"]["domains"]),
        fan_endings=alternation(data["labels"]["fan_endings"]),
        together=alternation(artists["together"]),
        whole_names=tuple(artists["whole_names"]),
        numbered_parts=alternation(artists["numbered_parts"]),
        song_parts=alternation(artists["song_parts"]),
        not_artists=alternation(artists["not_artists"]),
        known_artists=_accent_keys(artists["known"]),
        known_names=frozenset(spellings),
        spellings=spellings,
        known_producers=frozenset(
            key for key, name in spellings.items() if name in artists["producers"]
        ),
        ordinary_at_start=_accent_keys(artists["ordinary_at_start"]),
        about_the_artist=_casefolded(artists["about_the_artist"]),
        ordinary_names=_accent_keys(artists["ordinary"]),
        caps_keep=frozenset(word.upper() for word in data["caps"]["keep"]),
        video_labels=alternation(data["youtube"]["video_labels"]),
    )


def _casefolded(words: Iterable[str]) -> frozenset[str]:
    """The words in a form that compares ignoring case."""
    return frozenset(word.casefold() for word in words)


def _accent_keys(names: Iterable[str]) -> frozenset[str]:
    """The names in a form that compares ignoring case, spacing and accents."""
    return frozenset(accent_key(name) for name in names)


def alternation(phrases: Iterable[str]) -> str:
    """One group matching any of `phrases` as whole words, longest first so "feat." beats "feat"."""
    unique = sorted({phrase.strip() for phrase in phrases if phrase.strip()}, key=len, reverse=True)
    if not unique:
        return NEVER
    return "(?:" + "|".join(phrase_pattern(phrase) for phrase in unique) + ")"


def phrase_pattern(phrase: str) -> str:
    """A regex for `phrase` as whole words, allowing any run of spaces between its words."""
    words = phrase.split()
    pattern = ""
    for index, word in enumerate(words):
        if index:
            # "buy = free dl" also matches "BUY=FREE DL", but "free dl" never matches "freedl".
            both_wordy = _is_wordy(words[index - 1][-1]) and _is_wordy(word[0])
            pattern += r"\s+" if both_wordy else r"\s*"
        pattern += re.escape(word)
    # Only edges that are letters or digits need a boundary; "prod." already ends at its dot.
    if _is_wordy(phrase[0]):
        pattern = r"(?<!\w)" + pattern
    if _is_wordy(phrase[-1]):
        pattern += r"(?!\w)"
    return pattern


def _is_wordy(char: str) -> bool:
    """Whether `char` counts as part of a word in regex terms."""
    return char.isalnum() or char == "_"


@functools.cache
def pattern(source: str) -> re.Pattern[str]:
    """Compile a case-insensitive pattern once, since the rules build them from the word lists."""
    return re.compile(source, re.IGNORECASE)
