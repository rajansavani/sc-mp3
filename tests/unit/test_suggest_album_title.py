"""Tests for a single's album: the song's title and version, without artists or features."""

import importlib
from dataclasses import replace

import pytest

from scmp3.core.models import Settings, SinglesAlbum, SourceInfo, TitleStyle
from scmp3.core.suggest import apply_changes, render, suggest

SPACED_LIST = "kaia lou mara (hazy) - Paper Moon Ft. Nilo"


def track(title: str, uploader: str = "Kaia", album: str | None = None) -> SourceInfo:
    """A SoundCloud track with no publisher artists."""
    return SourceInfo(
        kind="soundcloud",
        id="soundcloud:tracks:3",
        url="https://soundcloud.com/kaia/paper-moon",
        title=title,
        uploader=uploader,
        album=album,
    )


def album_of(
    source: SourceInfo,
    settings: Settings | None = None,
    style: TitleStyle | None = None,
    **typed: str,
) -> str:
    """The album of a track with these fields typed by hand."""
    settings = settings or Settings()
    return render(suggest(source, settings), style, typed, settings, source=source).album


@pytest.mark.parametrize("style", ["artist_field", "feat_in_title", "all_in_title"])
@pytest.mark.parametrize(
    ("uploader", "title", "typed", "album"),
    [
        ("Hazy", SPACED_LIST, {}, "Paper Moon"),
        (
            "Hazy",
            SPACED_LIST,
            {"title": "Paper Moon (kaia, lou, mara, hazy, nilo)", "artist": "kaia"},
            "Paper Moon",
        ),
        ("Kaia Trilogy", "KAIA LOU VEE - PAPER MOON", {}, "PAPER MOON"),
        ("Kaia", "Paper Moon", {"title": "Paper Moon (VIP Mix)"}, "Paper Moon (VIP Mix)"),
        (
            "Kaia",
            "Paper Moon",
            {"title": "Paper Moon (Kaia, Lou V) (VIP Mix)"},
            "Paper Moon (VIP Mix)",
        ),
        ("Kaia", "Paper Moon", {"title": "Paper Moon feat. Lou V"}, "Paper Moon"),
        ("Kaia", "Paper Moon", {"title": "Kaia - Paper Moon"}, "Paper Moon"),
        (
            "Kaia",
            "Paper Moon",
            {"title": "Paper Moon (For My Brother)"},
            "Paper Moon (For My Brother)",
        ),
        ("silverlakes", "Burn Down - Demo 2008", {}, "Burn Down - Demo 2008"),
    ],
)
def test_the_album_is_the_songs_title_and_version_alone(
    uploader: str, title: str, typed: dict[str, str], album: str, style: TitleStyle
) -> None:
    assert album_of(track(title, uploader), style=style, **typed) == album


@pytest.mark.parametrize(
    ("typed", "album"),
    [
        ("Paper Moon (Kaia)", "Paper Moon"),
        ("Paper Moon [kaia & lou v]", "Paper Moon"),
        ("Paper Moon (kaia (UK), lou v)", "Paper Moon"),
        ("Paper Moon (kaia \U0001f525, lou v)", "Paper Moon"),
        ("Paper Moon (Kaia, Lou V) - VIP Mix", "Paper Moon - VIP Mix"),
        ("Paper Moon - Kaia", "Paper Moon"),
        ("Paper Moon (Kaia Remix)", "Paper Moon (Kaia Remix)"),
        ("Paper Moon (Kaia's Song)", "Paper Moon (Kaia's Song)"),
        ("Paper Moon (Kaia Sessions)", "Paper Moon (Kaia Sessions)"),
        ("Paper Moon (10,000 Miles)", "Paper Moon (10,000 Miles)"),
        ("Paper Moon (Rain & Thunder)", "Paper Moon (Rain & Thunder)"),
        ("Six Ft Under", "Six Ft Under"),
        ("Paper Moon \u2014 Night Theme", "Paper Moon \u2014 Night Theme"),
        ("  Paper Moon ", "Paper Moon"),
    ],
)
def test_a_typed_title_loses_brackets_that_list_artists_and_keeps_the_rest(
    typed: str, album: str
) -> None:
    assert album_of(track("Paper Moon"), title=typed) == album


@pytest.mark.parametrize("typed", ["(Kaia, Lou V)", "(feat. Lou V)", "Kaia"])
def test_a_title_that_is_only_artists_stays_whole(typed: str) -> None:
    assert album_of(track("Paper Moon"), title=typed) == typed


def test_a_typed_artist_counts_as_one_of_the_tracks_artists() -> None:
    typed = {"title": "Paper Moon (Mara)"}

    assert album_of(track("Paper Moon"), **typed) == "Paper Moon (Mara)"
    assert album_of(track("Paper Moon"), **typed, artist="Mara, Nilo") == "Paper Moon"
    unlisted = {"title": "Paper Moon (kaia mara nilo)", "artist": "Mara, Nilo"}
    assert album_of(track("Paper Moon"), **unlisted) == "Paper Moon"


@pytest.mark.parametrize(
    ("uploader", "title"),
    [
        ("silverlakes", "Night Theme - Paper Moon"),
        # "Lou" is too short to count, and "Kaia's" is about her.
        ("Lou Vee", "Lou Reed - Paper Moon"),
        ("Kaia Trilogy", "Kaia's Theme - Paper Moon"),
        # The end is a version, so the start is the title.
        ("Kaia Trilogy", "Kaia Nights - Lou V Remix"),
    ],
)
def test_a_split_switched_off_that_doesnt_name_the_uploader_leaves_the_title_whole(
    uploader: str, title: str
) -> None:
    source = track(title, uploader)
    suggestion = suggest(source, Settings())
    changes = [replace(change, enabled=False) for change in suggestion.changes]
    whole = apply_changes(replace(suggestion, changes=changes), source, Settings())

    assert render(whole, None, {}, Settings(), source=source).album == title


def test_the_offered_split_still_counts_after_the_artists_are_set_by_hand() -> None:
    source = track("KAIA LOU VEE - PAPER MOON", "Kaia Trilogy")
    by_hand = replace(suggest(source, Settings()), main_artists=["Mara"])

    assert render(by_hand, None, {}, Settings(), source=source).album == "PAPER MOON"


def test_a_feature_put_back_in_the_title_stays_out_of_the_album() -> None:
    source, settings = track("Paper Moon (feat. Lou V)"), Settings()
    suggestion = suggest(source, settings)
    suggestion.changes[0].enabled = False
    put_back = apply_changes(suggestion, source, settings)

    tags = render(put_back, "artist_field", {}, settings, source=source)

    assert (tags.title, tags.album) == ("Paper Moon (feat. Lou V)", "Paper Moon")


@pytest.mark.parametrize(
    "album",
    ["Paper Moon (feat. Lou V)", "Paper Moon - Single", "PAPER MOON (Kaia, Lou V) (Single)"],
)
def test_a_source_album_named_after_the_track_becomes_the_songs_title(album: str) -> None:
    source = track("Paper Moon (feat. Lou V)", album=album)

    assert album_of(source) == "Paper Moon"
    assert album_of(source, title="Paper Moons (kaia, lou v)") == "Paper Moons"


@pytest.mark.parametrize("album", ["Lantern", "Lantern (feat. Lou V)", "Paper Moon (Remixes)"])
def test_a_source_album_that_names_another_release_stays_as_it_is(album: str) -> None:
    source = track("Paper Moon (feat. Lou V)", album=album)

    assert album_of(source) == album
    assert album_of(source, title="Paper Moon (kaia, lou v)") == album


def test_a_title_track_with_a_version_keeps_its_albums_name() -> None:
    assert album_of(track("Lantern (VIP Mix)", album="Lantern")) == "Lantern"


def test_a_file_keeps_the_album_it_has() -> None:
    source = replace(track("Paper Moon", album="Paper Moon (feat. Lou V)"), kind="file")

    assert album_of(source) == "Paper Moon (feat. Lou V)"


@pytest.mark.parametrize(("setting", "album"), [("fixed", "Singles"), ("blank", "")])
def test_the_fixed_and_blank_settings_never_read_the_title(
    setting: SinglesAlbum, album: str
) -> None:
    settings = Settings(singles_album=setting, singles_album_text="Singles")
    released = track("Paper Moon", album="Paper Moon (feat. Lou V)")

    assert album_of(track("Paper Moon"), settings, title="Paper Moon (kaia, lou v)") == album
    assert album_of(released, settings) == "Paper Moon (feat. Lou V)"


def test_a_typed_album_is_kept_exactly_as_typed() -> None:
    typed = "Paper Moon (Kaia, Lou V)"

    assert album_of(track("Paper Moon"), album=typed) == typed


def test_a_custom_title_template_leaves_the_album_as_the_song_title() -> None:
    settings = Settings(
        title_style="custom",
        custom_title_template="{artists} - {title}{version}",
        custom_artist_template="{main}",
    )
    source = track("Paper Moon (feat. Lou V) (VIP Mix)")
    tags = render(suggest(source, settings), None, {}, settings, source=source)

    assert (tags.title, tags.album) == (
        "Kaia, Lou V - Paper Moon (VIP Mix)",
        "Paper Moon (VIP Mix)",
    )
    # The same title typed by hand gives the same album.
    assert album_of(source, settings, title=tags.title) == "Paper Moon (VIP Mix)"


@pytest.fixture
def titles_read(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every title read for its song title, in order."""
    # By name, since the package's own `render` is the function.
    module = importlib.import_module("scmp3.core.suggest.render")
    read: list[str] = []
    song_title = module.song_title

    def recorded(title: str, *args: object) -> str:
        read.append(title)
        return song_title(title, *args)

    monkeypatch.setattr(module, "song_title", recorded)
    return read


def test_a_typed_album_reads_no_title(titles_read: list[str]) -> None:
    album_of(track("Paper Moon", album="Paper Moon (feat. Lou V)"), album="Lantern")

    assert titles_read == []


def test_a_source_album_reads_each_title_once(titles_read: list[str]) -> None:
    album_of(track("Paper Moon", album="Lantern"), title="Paper Moon")

    assert sorted(titles_read) == ["Lantern", "Paper Moon"]
