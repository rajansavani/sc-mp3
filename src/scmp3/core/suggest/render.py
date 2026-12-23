"""Rendering a suggestion in a title style: the presets, custom templates, the artist separator
and the feat. wording. Filenames are rendered by the library rules, not here."""

import re
from collections.abc import Mapping

from scmp3.core.models import Settings, SourceInfo, Tags, TagSuggestion, TitleStyle
from scmp3.core.suggest.album_title import same_title, song_title, without_single_suffix
from scmp3.core.suggest.brackets import CLOSERS, OPENERS
from scmp3.core.suggest.name_splits import comma_parts
from scmp3.core.suggest.names import same_artist
from scmp3.core.suggest.rules import tidy
from scmp3.core.suggest.words import Wordlists, load_wordlists
from scmp3.core.suggest.youtube import uploader_name

# The tokens a template may use. Anything else in braces is left as it is.
_TOKEN = re.compile(r"\{(title|version|main|featured|artists)\}")
# A bracketed part of a template, innermost first, with the space before it.
_GROUP = re.compile(r"\s*(?:\([^()\[\]]*\)|\[[^()\[\]]*\])")
_BRACKET = re.compile(r"[()\[\]]")
_WHOLE_NUMBER = re.compile("[0-9]+")
# A hand-typed track number, optionally with the total: "3", "3/12" or "3 / 12".
_TRACK = re.compile(r"([0-9]+)(?:\s*/\s*([0-9]+))?")
# What credits the name right after it in a title besides the feature words in `wordlists.toml`:
# "w", "x", "+", "&", ";", "," or "@", as in "w edyn", "+Nosgov" or "@zjay".
_OTHER_CREDIT_MARKERS = r"(?<!\w)(?:w|x)\s+|[+&;,]\s*|@"
# A bracketed group with no brackets inside, like "[edyn]" or "(edyn gabby)".
_BRACKETED = re.compile(
    rf"[{re.escape(OPENERS)}]([^{re.escape(OPENERS + CLOSERS)}]*)[{re.escape(CLOSERS)}]"
)

# Title and artist templates for each preset. {feat} becomes the feat. wording setting.
PRESETS: dict[str, tuple[str, str]] = {
    "artist_field": ("{title}{version}", "{artists}"),
    "feat_in_title": ("{title} ({feat} {featured}){version}", "{main}"),
    "all_in_title": ("{title} ({artists}){version}", "{main}"),
}


class InvalidOverride(ValueError):
    """A hand-typed number field holds something that isn't a number."""

    def __init__(self, field: str, value: str) -> None:
        super().__init__(f"unusable {field}: {value!r}")
        self.field = field
        self.value = value


def render(
    suggestion: TagSuggestion,
    style: TitleStyle | None,
    overrides: Mapping[str, str],
    settings: Settings,
    *,
    words: Wordlists | None = None,
    source: SourceInfo | None = None,
) -> Tags:
    """The tags to write, in `style` or else the style setting. Hand-typed overrides always win.

    `words` decide which names the title already credits, as in "Song featuring Kaia", and what a
    single's album leaves out. The shipped word lists are the default. `source` tells a single's
    album who uploaded the track and what its raw title was.
    """
    if words is None:
        words = load_wordlists()
    title_template, artist_template = templates(style or settings.title_style, settings)
    values = token_values(suggestion, settings.artist_separator)
    # With no title text, the title stays empty rather than becoming just "(Kaia)".
    has_title = bool(values["title"] or values["version"])
    title_values = _without_names_shown(values, suggestion, settings.artist_separator, words)
    title = overrides.get("title", fill(title_template, title_values) if has_title else "")
    track_no, track_total = _track(overrides, suggestion)
    return Tags(
        title=title,
        artist=overrides.get("artist", fill(artist_template, values)),
        album=_album(suggestion, overrides, settings, source, words),
        album_artist=_album_artist(suggestion, overrides, settings.artist_separator),
        year=_number(overrides, "year", suggestion.year),
        genre=_text_or_none(overrides, "genre", suggestion.genre),
        track_no=track_no,
        track_total=track_total,
    )


def templates(style: TitleStyle, settings: Settings) -> tuple[str, str]:
    """The title and artist templates for a style."""
    if style == "custom":
        return settings.custom_title_template, settings.custom_artist_template
    title, artist = PRESETS[style]
    return title.replace("{feat}", settings.feat_wording), artist


def token_values(suggestion: TagSuggestion, separator: str) -> dict[str, str]:
    """What each template token stands for."""
    main, featured = suggestion.main_artists, suggestion.featured
    return {
        "title": suggestion.base_title,
        "version": suggestion.version or "",
        "main": separator.join(main),
        "featured": separator.join(featured),
        "artists": separator.join([*main, *featured]),
    }


def _without_names_shown(
    values: dict[str, str], suggestion: TagSuggestion, separator: str, words: Wordlists
) -> dict[str, str]:
    """The values for the title, whose feat. part leaves out names the title already credits.

    "boombox [edyn]" stays as it is in "feat. in title", and edyn stays in the artist field. A
    name the title only mentions stays, so "Back to the Future (feat. Future)" keeps Future.
    """
    shown = suggestion.base_title + (suggestion.version or "")
    featured = [name for name in suggestion.featured if not credits_name(shown, name, words)]
    return {**values, "featured": separator.join(featured)}


def credits_name(text: str, name: str, words: Wordlists) -> bool:
    """Whether `text` credits `name`: right after a marker like "featuring", "w/" or "@", or in
    brackets.

    Case, spaces and a leading @ don't count, so "w/ sydneyrunner" credits "sydney runner".
    """
    chars = [re.escape(char) for char in name.strip().lstrip("@") if not char.isspace()]
    if not chars:
        return False
    name_pattern = r"\s*".join(chars) + r"(?!\w)"
    if re.search(_credit_marker(words) + name_pattern, text, re.IGNORECASE):
        return True
    groups = _BRACKETED.findall(text)
    return any(re.search(r"(?<!\w)@?" + name_pattern, group, re.IGNORECASE) for group in groups)


def _credit_marker(words: Wordlists) -> str:
    """A regex for what credits the name right after it: a feature word, or another marker."""
    return rf"(?:(?:{words.feature}|{words.feature_bracketed})\s*|{_OTHER_CREDIT_MARKERS})"


def fill(template: str, values: Mapping[str, str]) -> str:
    """Fill in a template. Empty parts collapse, so no stray "()" or "feat." is left behind."""
    pieces = _TOKEN.split(_drop_empty_groups(template, values))
    # Pieces alternate literal text and token names, starting and ending with literal text.
    out = [pieces[0]]
    for index, (name, literal) in enumerate(zip(pieces[1::2], pieces[2::2], strict=True)):
        value = values[name]
        before = out[-1]
        joiner = _after_last_bracket(before)
        if value:
            out.extend([value, literal])
        elif joiner.strip():
            # An empty token takes the words before it along, like "feat." in "feat. {featured}".
            out[-1] = before[: len(before) - len(joiner)]
            out.extend(["", literal])
        elif index == 0 or before.rstrip().endswith(("(", "[")):
            # At the start, it takes the joiner after it, like " x " in "{featured} x {main}".
            out.extend(["", _from_first_bracket(literal)])
        else:
            out.extend(["", literal])
    return tidy("".join(out))


def _drop_empty_groups(template: str, values: Mapping[str, str]) -> str:
    """Remove each bracketed part whose tokens are all empty, innermost first."""

    def drop_if_empty(match: re.Match[str]) -> str:
        tokens = _TOKEN.findall(match.group())
        if tokens and not any(values[token] for token in tokens):
            return ""
        return match.group()

    while True:
        shorter = _GROUP.sub(drop_if_empty, template)
        if shorter == template:
            return template
        template = shorter


def _after_last_bracket(literal: str) -> str:
    """The part of a literal after its last bracket, or all of it when it has none."""
    brackets = list(_BRACKET.finditer(literal))
    return literal[brackets[-1].end() :] if brackets else literal


def _from_first_bracket(literal: str) -> str:
    """The part of a literal from its first bracket on, or nothing when it has none."""
    bracket = _BRACKET.search(literal)
    return literal[bracket.start() :] if bracket else ""


def _album(
    suggestion: TagSuggestion,
    overrides: Mapping[str, str],
    settings: Settings,
    source: SourceInfo | None,
    words: Wordlists,
) -> str:
    """The album: typed, or the suggestion's, or else what the album-for-singles setting asks for.

    "Same as the title" means the song's title alone, in every style: the suggested title or the
    typed one, with its version and without artists or features. It also replaces an album from
    the source that names the track itself, like "Paper Moon (feat. Lou V)".
    """
    # First, since every track of an album set has one, and reading titles is slow.
    if "album" in overrides:
        return overrides["album"]
    if settings.singles_album != "title":
        texts = {"fixed": settings.singles_album_text, "blank": ""}
        return texts[settings.singles_album] if suggestion.album is None else suggestion.album
    credited = [*suggestion.main_artists, *suggestion.featured]
    credited += _typed_names(overrides.get("artist", ""), settings.artist_separator)
    uploader = uploader_name(source) if source else ""

    def alone(title: str) -> str:
        return song_title(title, credited, uploader, settings, words)

    suggested = tidy(suggestion.base_title + (suggestion.version or ""))
    title = overrides.get("title", "").strip() or suggested
    if suggestion.album is None:
        return alone(title)
    # A file's album is what Spotify's playlists know it by, so a re-tag keeps it.
    if source is not None and source.kind == "file":
        return suggestion.album
    album = without_single_suffix(suggestion.album)
    titles = {title, suggested, source.title if source else title}
    # These are often the same text, and each is read once.
    songs = {text: alone(text) for text in {album, *titles}}
    names_the_track = any(same_title(songs[album], songs[text]) for text in titles)
    return songs[title] if names_the_track else suggestion.album


def _typed_names(typed: str, separator: str) -> list[str]:
    """A typed artist whole and as the names it lists, for matching only."""
    return [typed, *comma_parts(typed), *_separator_parts(typed, separator)] if typed else []


def _album_artist(suggestion: TagSuggestion, overrides: Mapping[str, str], separator: str) -> str:
    """The album artist: typed, or the suggestion's while a typed artist still names it.

    A typed artist that no longer names it becomes the album artist whole, since splitting
    typed text would break names like "Tyler, The Creator".
    """
    if "album_artist" in overrides:
        return overrides["album_artist"]
    first_main = suggestion.main_artists[0] if suggestion.main_artists else ""
    suggested = suggestion.album_artist or first_main
    typed_artist = overrides.get("artist")
    if typed_artist is None or _still_names(typed_artist, suggested, separator):
        return suggested
    return typed_artist


def _still_names(typed: str, artist: str, separator: str) -> bool:
    """Whether typed artist text names `artist` as a whole name: all of it, or a run of its parts.

    Parts are split on commas, and on the artist separator setting, for matching only.
    """
    if same_artist(typed, artist):
        return True
    typed_splits = [comma_parts(typed), _separator_parts(typed, separator)]
    # A name with a joiner of its own, like "Tyler, The Creator", is split the same way.
    artist_splits = [
        comma_parts(artist) or [artist],
        _separator_parts(artist, separator) or [artist],
    ]
    return any(
        _in_a_row(parts, names) for parts, names in zip(typed_splits, artist_splits, strict=True)
    )


def _separator_parts(text: str, separator: str) -> list[str]:
    """The names `text` lists with the artist separator, like comma_parts does with commas."""
    # Ignoring case, so " X " counts for " x ".
    parts = [part.strip() for part in re.split(re.escape(separator), text, flags=re.IGNORECASE)]
    if len(parts) < 2:
        return []
    return [part for part in parts if part]


def _in_a_row(parts: list[str], names: list[str]) -> bool:
    """Whether `names` come one after another somewhere in `parts`, each the same artist."""
    for start in range(len(parts) - len(names) + 1):
        run = parts[start : start + len(names)]
        if all(same_artist(part, name) for part, name in zip(run, names, strict=True)):
            return True
    return False


def _text_or_none(overrides: Mapping[str, str], field: str, default: str | None) -> str | None:
    """A text field that may be empty. A blank override clears it."""
    if field not in overrides:
        return default
    return overrides[field].strip() or None


def _number(overrides: Mapping[str, str], field: str, default: int | None) -> int | None:
    """A number field. A blank override clears it; anything but digits is refused."""
    if field not in overrides:
        return default
    text = overrides[field].strip()
    if not text:
        return None
    if not _WHOLE_NUMBER.fullmatch(text):
        raise InvalidOverride(field, text)
    return int(text)


def _track(
    overrides: Mapping[str, str], suggestion: TagSuggestion
) -> tuple[int | None, int | None]:
    """The track number and total. A typed "3/12" fills in the total too, unless it's typed."""
    number, total = suggestion.track_no, suggestion.track_total
    typed = overrides.get("track_no", "").strip()
    if typed:
        match = _TRACK.fullmatch(typed)
        if match is None:
            raise InvalidOverride("track_no", typed)
        number = int(match[1])
        total = int(match[2]) if match[2] else total
    elif "track_no" in overrides:
        number = None
    return number, _number(overrides, "track_total", total)
