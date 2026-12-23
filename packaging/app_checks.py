"""What check_saving.py and check_window.py share: named steps, retries, and the free tracks they
save with a built app.
"""

import io
import shutil
import sys
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from mutagen.id3 import ID3
from mutagen.mp3 import MP3
from PIL import Image, ImageGrab

from scmp3.core.errors import ErrorKind

# A check whose download failed runs this many times in all.
ATTEMPTS = 3
RETRY_PAUSE = 20.0  # seconds
# The failures that come from the network rather than from the app.
NETWORK_KINDS = (ErrorKind.offline, ErrorKind.rate_limited, ErrorKind.service_down)

LENGTH_TOLERANCE = 2.0  # seconds
# SoundCloud once served only 100x100 artwork for two months, so a smaller cover is a problem.
MIN_COVER_SIDE = 500


class CheckFailed(Exception):
    """A step didn't do what it should. The message says which step, and what was wrong."""


class NetworkFailure(CheckFailed):
    """A step failed because SoundCloud couldn't be reached, so it's worth another try."""


@dataclass(frozen=True)
class FreeTrack:
    """A freely licensed SoundCloud upload, and what its saved MP3 should hold."""

    url: str
    artist: str
    # Only the start is checked, so a change to title cleanup doesn't fail a release.
    title_start: str
    year: str
    seconds: int
    kbps: int
    source_id: str


# Two of the tracks tests/network/test_free_tracks_live.py saves every night.
# An AAC 160 kbps stream, encoded again at 320 kbps.
CONVERTED = FreeTrack(
    url="https://soundcloud.com/kevin-9-1/carefree",
    artist="Kevin MacLeod",
    title_start="Carefree",
    year="2014",
    seconds=205,
    kbps=320,
    source_id="soundcloud:tracks:163473885",
)
# An MP3 upload, copied at its own 128 kbps.
COPIED = FreeTrack(
    url="https://soundcloud.com/joshwoodward/let-it-in",
    artist="Josh Woodward Music",
    title_start="Let It In",
    year="2014",
    seconds=242,
    kbps=128,
    source_id="soundcloud:tracks:150591777",
)


@contextmanager
def step(name: str) -> Iterator[None]:
    """Print the step's name, and put it in front of whatever goes wrong inside."""
    print(f"- {name}", flush=True)
    try:
        yield
    except CheckFailed as error:
        raise type(error)(f"{name}: {error}") from error
    except Exception as error:
        raise CheckFailed(f"{name}: {type(error).__name__}: {error}") from error


def run_with_retries(
    check: Callable[[int], None], *, sleep: Callable[[float], None] = time.sleep
) -> int:
    """Run the check with its attempt's number, again after a network failure. 0 when it passed."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            check(attempt)
            return 0
        except NetworkFailure as error:
            if attempt == ATTEMPTS:
                annotate("error", f"{error} (tried {ATTEMPTS} times)")
                return 1
            annotate("warning", f"{error} Trying again in {RETRY_PAUSE:.0f} s.")
            sleep(RETRY_PAUSE)
        except CheckFailed as error:
            annotate("error", str(error))
            return 1
    return 1


def annotate(level: str, message: str) -> None:
    """Print a message that GitHub shows on the run's page. It has to be a single line."""
    print(f"::{level}::" + " / ".join(message.splitlines()), flush=True)


def app_environment(home: Path, base: Mapping[str, str]) -> dict[str, str]:
    """The environment for an app that keeps all its files in `home`."""
    # pywebview's own debug lines go into the app's log too.
    return {**base, "SCMP3_HOME": str(home), "PYWEBVIEW_LOG": "debug"}


def keep_logs(home: Path, results: Path) -> None:
    """Copy the app's logs into the results, whether or not the check passed."""
    logs = home / "logs"
    if logs.is_dir():
        shutil.copytree(logs, results / "logs", dirs_exist_ok=True)


def take_screenshot(path: Path) -> None:
    """Save a picture of the whole screen. Without one the check still says what it found."""
    try:
        ImageGrab.grab().save(path)
    except OSError as error:
        annotate("warning", f"Couldn't take the screenshot {path.name}: {error}")


def check_saved(track: FreeTrack, saved: Path, library: Path, title: str | None = None) -> None:
    """Raise CheckFailed unless `saved` is the library's only file and holds what it should."""
    problems = saved_problems(track, saved, library, title)
    if problems:
        raise CheckFailed(f"{saved.name}: {', '.join(problems)}.")


def saved_problems(
    track: FreeTrack, saved: Path, library: Path, title: str | None = None
) -> list[str]:
    """What's wrong with a saved track. `title` is the one typed by hand, if there was one."""
    files = [path for path in library.rglob("*") if path.is_file()]
    if files != [saved]:
        return [f"the library holds {[path.name for path in files]}"]
    audio = MP3(saved)
    tags = ID3(saved)
    found_title = tag_text(tags, "TIT2")
    expected = [
        ("folder", saved.parent.name, track.artist),
        ("bitrate", round(audio.info.bitrate / 1000), track.kbps),
        ("ID3 version", tags.version, (2, 3, 0)),
        ("artist", tag_text(tags, "TPE1"), track.artist),
        ("year", tag_text(tags, "TDRC"), track.year),
        ("link", tag_text(tags, "WOAS"), track.url),
        ("source id", tag_text(tags, "TXXX:SCMP3_SOURCE_ID"), track.source_id),
    ]
    if title is not None:
        expected.append(("title", found_title, title))
    problems = [
        f"its {what} is {found}, not {wanted}"
        for what, found, wanted in expected
        if found != wanted
    ]
    if title is None and not found_title.startswith(track.title_start):
        problems.append(f"its title is {found_title}, not {track.title_start}")
    if abs(audio.info.length - track.seconds) > LENGTH_TOLERANCE:
        problems.append(f"it's {audio.info.length:.1f} s long, not {track.seconds} s")
    return problems + cover_problems(tags)


def tag_text(tags: ID3, frame: str) -> str:
    """A tag's text, or "missing"."""
    return str(tags[frame]) if frame in tags else "missing"


def cover_problems(tags: ID3) -> list[str]:
    covers = tags.getall("APIC")
    if len(covers) != 1:
        return [f"it has {len(covers)} covers, not 1"]
    [cover] = covers
    with Image.open(io.BytesIO(cover.data)) as image:
        width, height = image.size
    if cover.mime != "image/jpeg" or width != height or width < MIN_COVER_SIDE:
        return [f"its cover is {cover.mime} at {width}x{height}"]
    return []


def set_up_output() -> None:
    """Print any title on any runner, since Windows gives a redirected Python its own code page."""
    sys.stdout.reconfigure(encoding="utf-8")
