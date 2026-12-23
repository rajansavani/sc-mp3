"""Shared fixtures: a temp SCMP3_HOME, a fake keyring, ffmpeg, and tiny audio files made with it.

Each test's SCMP3_HOME and tmp_path take a counter's next number, so making them stays quick.
"""

import itertools
import re
import shutil
import subprocess
from pathlib import Path

import keyring.core
import pytest
from keyring.errors import PasswordDeleteError

from scmp3.core.token_store import TokenStore


def pytest_configure(config: pytest.Config) -> None:
    """Register the markers for internet tests and for tests of the real app folders."""
    config.addinivalue_line("markers", "network: needs the internet; run with `pytest -m network`")
    config.addinivalue_line(
        "markers", "real_app_folders: runs without SCMP3_HOME, to check the real app folders"
    )


class NumberedFolders:
    """Makes new folders in one parent, each named with the next number of a counter.

    pytest's own mktemp lists its whole parent to pick each number, which grows with the square of
    the test count when every test makes a folder.
    """

    def __init__(self, parent: Path) -> None:
        self.parent = parent
        self._numbers = itertools.count()

    def make(self, prefix: str) -> Path:
        # Without the underscore, prefix a1 with number 5 and prefix a with 15 would both be a15.
        folder = self.parent / f"{prefix}_{next(self._numbers)}"
        folder.mkdir()
        return folder


@pytest.fixture(scope="session")
def home_folders(tmp_path_factory: pytest.TempPathFactory) -> NumberedFolders:
    """The session's folder for each test's SCMP3_HOME."""
    return NumberedFolders(tmp_path_factory.mktemp("homes"))


@pytest.fixture(scope="session")
def tmp_folders(tmp_path_factory: pytest.TempPathFactory) -> NumberedFolders:
    """The session's folder for each test's tmp_path."""
    return NumberedFolders(tmp_path_factory.mktemp("tmp"))


@pytest.fixture
def tmp_path(request: pytest.FixtureRequest, tmp_folders: NumberedFolders) -> Path:
    """An empty folder for each test, named after the test as pytest's own tmp_path is."""
    return tmp_folders.make(re.sub(r"\W", "_", request.node.name)[:30])


@pytest.fixture(autouse=True)
def scmp3_home(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Path | None:
    """An empty folder set as SCMP3_HOME for every test, so no test touches the real app folders.

    Tests marked `real_app_folders` run with SCMP3_HOME unset instead, and get None.
    """
    if request.node.get_closest_marker("real_app_folders"):
        monkeypatch.delenv("SCMP3_HOME", raising=False)
        return None
    # A folder of its own, so a test's tmp_path stays empty for the test.
    homes: NumberedFolders = request.getfixturevalue("home_folders")
    home = homes.make("scmp3_home")
    monkeypatch.setenv("SCMP3_HOME", str(home))
    return home


class MemoryKeyring:
    """A keyring backend that keeps its entries in a dict."""

    def __init__(self) -> None:
        self.entries: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.entries.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.entries[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        if (service, username) not in self.entries:
            raise PasswordDeleteError("not found")
        del self.entries[(service, username)]


@pytest.fixture(autouse=True)
def fake_keyring(monkeypatch: pytest.MonkeyPatch) -> MemoryKeyring:
    """A fresh in-memory keyring for every test, so no test reaches the system's keyring.

    Child processes get keyring's backend that refuses every call. A test that needs a broken
    or limited keyring passes its own backend on top of this.
    """
    fake = MemoryKeyring()
    # set_keyring can't put back a backend keyring hasn't chosen yet, so the global is swapped.
    monkeypatch.setattr(keyring.core, "_keyring_backend", fake)
    monkeypatch.setenv("PYTHON_KEYRING_BACKEND", "keyring.backends.fail.Keyring")
    # The store remembers a refused keyring for the process, so no test leaks that to the next.
    monkeypatch.setattr(TokenStore, "keyring_refused", False)
    return fake


@pytest.fixture(scope="session")
def ffmpeg_exe() -> Path:
    """The ffmpeg on PATH. Tests that use it skip when it's missing."""
    found = shutil.which("ffmpeg")
    if found is None:
        pytest.skip("ffmpeg isn't on PATH")
    return Path(found)


def make_silence(ffmpeg: Path, dest: Path, codec_args: list[str]) -> Path:
    """Write one second of stereo silence to `dest`, encoded with `codec_args`."""
    command = [
        str(ffmpeg),
        *("-hide_banner", "-loglevel", "error", "-nostdin"),
        *("-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "1"),
        *codec_args,
        str(dest),
    ]
    # Output isn't captured here, so pytest shows ffmpeg's error when the fixture fails.
    subprocess.run(command, check=True)
    return dest


# The files below are shared by the whole session, so copy one before changing it.
@pytest.fixture(scope="session")
def tiny_mp3(ffmpeg_exe: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A one-second silent MP3 at 320 kbps CBR."""
    dest = tmp_path_factory.mktemp("tiny_audio") / "silence.mp3"
    return make_silence(ffmpeg_exe, dest, ["-c:a", "libmp3lame", "-b:a", "320k"])


@pytest.fixture(scope="session")
def tiny_m4a(ffmpeg_exe: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A one-second silent AAC file in an M4A container."""
    dest = tmp_path_factory.mktemp("tiny_audio") / "silence.m4a"
    return make_silence(ffmpeg_exe, dest, ["-c:a", "aac", "-b:a", "128k"])
