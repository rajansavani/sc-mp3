"""Live checks of `scmp3 get --yes` on freely licensed links. The nightly canary runs these.

Run with `pytest -m network`. YouTube needs Deno, so run `uv sync --locked --extra deno` first.
conftest.py skips a link that GitHub's runner is blocked from. Anywhere else a block fails its test.
"""

import io
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest
from mutagen.id3 import ID3
from mutagen.mp3 import MP3
from PIL import Image

from scmp3 import cli, cli_output
from scmp3.core.sources.deno import find_deno

pytestmark = pytest.mark.network

# SoundCloud once served only 100x100 artwork for two months, so a smaller cover is a failure.
MIN_COVER_SIDE = 500


@dataclass(frozen=True)
class FreeTrack:
    """A freely licensed upload, and what its saved MP3 should hold."""

    url: str
    artist: str
    # Only the start of the title is checked, so changes to title cleanup don't fail the canary.
    title_start: str
    year: str
    seconds: int
    kbps: int
    source_id: str


# CC BY uploads on the artists' own accounts, which have offered their music free for years.
SOUNDCLOUD_TRACKS = [
    # An AAC 160 kbps stream with its own artwork, encoded again at 320 kbps.
    FreeTrack(
        url="https://soundcloud.com/kevin-9-1/carefree",
        artist="Kevin MacLeod",
        title_start="Carefree",
        year="2014",
        seconds=205,
        kbps=320,
        source_id="soundcloud:tracks:163473885",
    ),
    # A link whose slug repeats the artist, as many uploads do.
    FreeTrack(
        url="https://soundcloud.com/broke-for-free/broke-for-free-juparo",
        artist="Broke For Free",
        title_start="Juparo",
        year="2013",
        seconds=248,
        kbps=320,
        source_id="soundcloud:tracks:112431474",
    ),
    # A legacy MP3 upload, copied at its own 128 kbps rather than encoded again.
    FreeTrack(
        url="https://soundcloud.com/joshwoodward/let-it-in",
        artist="Josh Woodward Music",
        title_start="Let It In",
        year="2014",
        seconds=242,
        kbps=128,
        source_id="soundcloud:tracks:150591777",
    ),
]
# On Kevin MacLeod's official channel, marked CC BY by YouTube.
YOUTUBE_VIDEO = FreeTrack(
    url="https://www.youtube.com/watch?v=Yy-NyPTRYU8",
    artist="Kevin MacLeod",
    title_start="Exit the Premises",
    year="2015",
    seconds=212,
    kbps=320,
    source_id="youtube:Yy-NyPTRYU8",
)


@pytest.fixture
def deno() -> None:
    """Fail rather than skip without Deno, so the canary can't pass with YouTube untested."""
    if find_deno() is None:
        pytest.fail("YouTube needs Deno. Run `uv sync --locked --extra deno` first.")


@pytest.mark.parametrize("track", SOUNDCLOUD_TRACKS, ids=lambda track: track.source_id)
def test_a_free_soundcloud_track_saves_with_its_tags_length_and_cover(
    track: FreeTrack,
    ffmpeg_exe: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    skip_if_runner_is_blocked: Callable[[], None],
) -> None:
    exit_code = get(track.url, tmp_path)
    skip_if_runner_is_blocked()
    assert exit_code == cli_output.EXIT_OK
    check_saved(track, saved_file(capsys), tmp_path)


def test_a_free_youtube_video_saves_with_its_tags_length_and_cover(
    deno: None,
    ffmpeg_exe: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    skip_if_runner_is_blocked: Callable[[], None],
) -> None:
    exit_code = get(YOUTUBE_VIDEO.url, tmp_path)
    skip_if_runner_is_blocked()
    assert exit_code == cli_output.EXIT_OK
    check_saved(YOUTUBE_VIDEO, saved_file(capsys), tmp_path)


def get(url: str, library: Path) -> int:
    """Run `scmp3 get --yes` on one link and return its exit code."""
    return cli.main(["get", "--yes", "--out", str(library), url])


def saved_file(capsys: pytest.CaptureFixture[str]) -> Path:
    """The file `scmp3 get` said it saved."""
    # Progress goes to stderr, so stdout holds only the saved file's path.
    return Path(capsys.readouterr().out.strip())


def check_saved(track: FreeTrack, saved: Path, library: Path) -> None:
    """Check the saved MP3's place, length, bitrate, tags and cover."""
    assert saved.parent == library / track.artist
    assert [path for path in library.rglob("*") if path.is_file()] == [saved]
    audio = MP3(saved)
    assert audio.info.length == pytest.approx(track.seconds, abs=2)
    assert round(audio.info.bitrate / 1000) == track.kbps
    tags = ID3(saved)
    assert tags.version == (2, 3, 0)
    assert str(tags["TPE1"]) == track.artist
    assert str(tags["TIT2"]).startswith(track.title_start)
    assert str(tags["TDRC"]) == track.year
    assert str(tags["WOAS"]) == track.url
    assert str(tags["TXXX:SCMP3_SOURCE_ID"]) == track.source_id
    [cover] = tags.getall("APIC")
    assert cover.mime == "image/jpeg"
    width, height = Image.open(io.BytesIO(cover.data)).size
    assert width == height >= MIN_COVER_SIDE
