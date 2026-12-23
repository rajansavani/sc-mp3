"""Tests for downloads whose connection drops, against a local server that breaks off answers."""

import contextlib
import functools
import random
import socket
import struct
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal

import pytest
from yt_dlp.utils import DownloadError

from scmp3.core import download as dl
from scmp3.core import engine
from scmp3.core.errors import Cancelled, ErrorKind, ScmpError
from scmp3.core.models import Progress
from scmp3.core.reconnect import Reconnects
from scmp3.core.sources import ytdlp_errors

# How the server breaks an answer off: it hangs up, resets the connection, or goes silent.
type Break = Literal["hang_up", "reset", "silence"]

SONG = random.Random("song").randbytes(256 * 1024)
# Different everywhere, so a part that's missing, doubled or out of place shows up.
SEGMENTS = [random.Random(number).randbytes(64 * 1024) for number in range(6)]
START = b"the part before the audio"
PLAYLIST = "\n".join(
    [
        "#EXTM3U",
        "#EXT-X-TARGETDURATION:2",
        # A first part without audio, as SoundCloud's streams have.
        '#EXT-X-MAP:URI="init.mp3"',
        *(f"#EXTINF:2.0,\nseg{number}.mp3" for number in range(len(SEGMENTS))),
        "#EXT-X-ENDLIST",
    ]
)
BODIES = {
    "/song.mp3": SONG,
    "/index.m3u8": PLAYLIST.encode(),
    "/init.mp3": START,
    **{f"/seg{number}.mp3": body for number, body in enumerate(SEGMENTS)},
}
# SO_LINGER on with no time, which makes closing a socket reset its connection.
# Windows takes two 16-bit numbers for it, and the others two of C's ints.
RESET_ON_CLOSE = struct.pack("hh" if sys.platform == "win32" else "ii", 1, 0)


# Every way to break off, over each library yt-dlp downloads with. curl takes about 8 seconds to
# notice silence, so that one is left to the message test in test_soundcloud_errors.py.
BREAKS = pytest.mark.parametrize(
    ("client", "how"),
    [
        pytest.param({}, "hang_up", id="requests-hang_up"),
        pytest.param({}, "reset", id="requests-reset"),
        pytest.param({}, "silence", id="requests-silence"),
        pytest.param({"impersonate": "chrome"}, "hang_up", id="curl-hang_up"),
        pytest.param({"impersonate": "chrome"}, "reset", id="curl-reset"),
    ],
)


@dataclass
class Trouble:
    """What goes wrong on the server, and the requests it got."""

    # How many more answers for a path break off halfway.
    drops: dict[str, int] = field(default_factory=dict)
    # The path whose first request takes the server down for good.
    down_from: str | None = None
    missing: frozenset[str] = frozenset()
    how: Break = "hang_up"
    is_down: bool = False
    # Each request's path and the byte it asked to start from.
    requests: list[tuple[str, int]] = field(default_factory=list)
    # Set when the test ends, so a silent answer's thread ends too.
    over: threading.Event = field(default_factory=threading.Event)

    def breaks_off(self, path: str) -> bool:
        """Whether this answer breaks off, using up one of the path's drops."""
        if path == self.down_from:
            self.is_down = True
        if self.is_down:
            return True
        left = self.drops.get(path, 0)
        self.drops[path] = max(0, left - 1)
        return left > 0


class FlakyHandler(BaseHTTPRequestHandler):
    """Serves BODIES, honoring Range as real servers do, and breaks answers off as told."""

    def __init__(self, *args: Any, trouble: Trouble, **kwargs: Any) -> None:
        self.trouble = trouble
        super().__init__(*args, **kwargs)

    def do_GET(self) -> None:
        start = int((self.headers.get("Range") or "bytes=0-").removeprefix("bytes=").split("-")[0])
        self.trouble.requests.append((self.path, start))
        if self.path in self.trouble.missing:
            self.send_error(404)
            return
        was_down = self.trouble.is_down
        breaks_off = self.trouble.breaks_off(self.path)
        if was_down:
            self._break_off()
            return
        body = BODIES[self.path]
        self.send_response(206 if start else 200)
        if start:
            self.send_header("Content-Range", f"bytes {start}-{len(body) - 1}/{len(body)}")
        self.send_header("Content-Length", str(len(body) - start))
        self.end_headers()
        rest = body[start:]
        # Half of what's left, so a server that keeps dropping still gets further each time.
        with contextlib.suppress(ConnectionError):
            self.wfile.write(rest[: len(rest) // 2] if breaks_off else rest)
            self.wfile.flush()
        if breaks_off:
            self._break_off()

    def _break_off(self) -> None:
        self.close_connection = True
        if self.trouble.how == "silence":
            self.trouble.over.wait(30)
        elif self.trouble.how == "reset":
            # What was sent arrives first, since a reset throws away what's still on its way.
            time.sleep(0.05)
            self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, RESET_ON_CLOSE)
            self.connection.close()

    def finish(self) -> None:
        with contextlib.suppress(OSError):
            super().finish()

    def log_message(self, format: str, *args: Any) -> None:
        """Keep the server quiet in test output."""


@contextlib.contextmanager
def flaky_server(trouble: Trouble) -> Iterator[str]:
    """Run the server on this machine only, and give its address."""
    handler = functools.partial(FlakyHandler, trouble=trouble)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        trouble.over.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def track_info(server: str, kind: str, **changes: Any) -> dict[str, Any]:
    """Info for a track whose only format is the server's whole file, or its HLS stream."""
    links = {
        "file": {"url": f"{server}/song.mp3"},
        "hls": {"url": f"{server}/index.m3u8", "protocol": "m3u8_native"},
    }
    audio = {"format_id": "mp3", "ext": "mp3", "acodec": "mp3", "vcodec": "none"}
    return {
        "id": "local",
        "title": "Local test",
        "extractor": "generic",
        "extractor_key": "Generic",
        "webpage_url": f"{server}/track",
        "epoch": int(time.time()),
        "formats": [{**audio, **links[kind], **changes}],
    }


def local_ydl(*, progress_hook: Any = None, extra: Mapping[str, Any] | None = None) -> Any:
    """The real make_ydl, with a direct connection whatever proxy the machine has set."""
    return engine.make_ydl(progress_hook=progress_hook, extra={**(extra or {}), "proxy": ""})


def run_download(
    info: dict[str, Any],
    staging: Path,
    *,
    waits: Sequence[float] = (0.01,) * 5,
    give_up_after: float = 10,
    cancel: threading.Event | None = None,
    on_progress: Callable[[Progress], None] | None = None,
) -> Path:
    """Call download() with a real YoutubeDL and short waits between the tries."""
    return dl.download(
        info,
        "mp3",
        staging,
        ydl_factory=local_ydl,
        cancel=cancel,
        on_progress=on_progress,
        reconnects=Reconnects(cancel, waits=waits, give_up_after=give_up_after),
    )


def files_in(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


def test_a_file_whose_connection_drops_several_times_comes_through_whole(tmp_path: Path) -> None:
    trouble = Trouble(drops={"/song.mp3": 4})
    with flaky_server(trouble) as server:
        path = run_download(track_info(server, "file"), tmp_path)
    assert path.read_bytes() == SONG
    assert files_in(tmp_path) == ["source.mp3"]
    # Each new try asks for the rest, not for the whole file again.
    starts = [start for _, start in trouble.requests]
    assert len(starts) == 5
    assert starts == sorted(set(starts))


def test_a_stream_whose_fragments_drop_comes_through_whole(tmp_path: Path) -> None:
    trouble = Trouble(drops={"/init.mp3": 1, "/seg0.mp3": 1, "/seg2.mp3": 5, "/seg5.mp3": 3})
    with flaky_server(trouble) as server:
        path = run_download(track_info(server, "hls"), tmp_path)
    assert path.read_bytes() == START + b"".join(SEGMENTS)
    assert files_in(tmp_path) == ["source.mp3"]
    # A fragment that arrived isn't asked for again after a later one drops.
    assert trouble.requests.count(("/seg1.mp3", 0)) == 1


@BREAKS
def test_every_way_a_connection_breaks_is_survived(
    client: dict[str, str], how: Break, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(dl, "SOCKET_TIMEOUT", 1)
    trouble = Trouble(drops={"/song.mp3": 1}, how=how)
    with flaky_server(trouble) as server:
        path = run_download(track_info(server, "file", **client), tmp_path)
    assert path.read_bytes() == SONG
    assert len(trouble.requests) == 2


@BREAKS
def test_every_way_a_network_stays_down_is_offline(
    client: dict[str, str], how: Break, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(dl, "SOCKET_TIMEOUT", 1)
    trouble = Trouble(down_from="/song.mp3", how=how)
    with flaky_server(trouble) as server, pytest.raises(DownloadError) as raised:
        run_download(track_info(server, "file", **client), tmp_path, waits=(0.01,))
    assert ytdlp_errors.to_scmp_error(raised.value).kind is ErrorKind.offline
    assert len(trouble.requests) == 2


@pytest.mark.parametrize(("kind", "path"), [("file", "/song.mp3"), ("hls", "/seg3.mp3")])
@pytest.mark.parametrize(
    ("limits", "error_type"),
    [
        pytest.param({"waits": ()}, DownloadError, id="no tries"),
        pytest.param({"waits": (0.01, 0.01)}, DownloadError, id="out of tries"),
        pytest.param({"give_up_after": 0}, ScmpError, id="out of time"),
    ],
)
def test_a_network_that_stays_down_leaves_no_files(
    kind: str, path: str, limits: dict[str, Any], error_type: type[Exception], tmp_path: Path
) -> None:
    trouble = Trouble(down_from=path)
    with flaky_server(trouble) as server, pytest.raises(error_type) as raised:
        run_download(track_info(server, kind), tmp_path, **limits)
    # `raised` still holds the error here, as the caller does while it cleans up.
    assert files_in(tmp_path) == []
    assert ytdlp_errors.to_scmp_error(raised.value).kind is ErrorKind.offline


@pytest.mark.parametrize(("kind", "path"), [("file", "/song.mp3"), ("hls", "/seg3.mp3")])
def test_a_cancel_while_waiting_for_the_network_works_at_once(
    kind: str, path: str, tmp_path: Path
) -> None:
    cancel = threading.Event()
    timer = threading.Timer(1, cancel.set)
    trouble = Trouble(down_from=path)
    with flaky_server(trouble) as server, pytest.raises(Cancelled):
        timer.start()
        start = time.monotonic()
        run_download(
            track_info(server, kind), tmp_path, waits=(60,), give_up_after=100, cancel=cancel
        )
    assert time.monotonic() - start < 30
    assert files_in(tmp_path) == []


def test_a_fragment_the_server_refuses_isnt_asked_for_again(tmp_path: Path) -> None:
    trouble = Trouble(missing=frozenset({"/seg3.mp3"}))
    with flaky_server(trouble) as server, pytest.raises(DownloadError) as raised:
        run_download(track_info(server, "hls"), tmp_path)
    assert trouble.requests.count(("/seg3.mp3", 0)) == 1
    assert files_in(tmp_path) == []
    assert ytdlp_errors.to_scmp_error(raised.value).kind is ErrorKind.unavailable


def fails_on_progress(progress: Progress) -> None:
    raise ZeroDivisionError("a bug in on_progress")


def test_a_failure_in_sc_mp3s_own_code_leaves_no_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # pytest keeps every log record, and with it the traceback that keeps yt-dlp's files open.
    monkeypatch.setattr(dl.log, "disabled", True)
    with flaky_server(Trouble()) as server, pytest.raises(ZeroDivisionError):
        run_download(track_info(server, "hls"), tmp_path, on_progress=fails_on_progress)
    assert files_in(tmp_path) == []


def test_a_failure_in_sc_mp3s_own_code_is_logged_with_the_line_that_failed(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with flaky_server(Trouble()) as server, pytest.raises(ZeroDivisionError):
        run_download(track_info(server, "file"), tmp_path, on_progress=fails_on_progress)
    assert "in fails_on_progress" in caplog.text
