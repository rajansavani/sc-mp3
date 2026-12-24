"""Tests for the checks release.yml runs on each packaged app: packaging/app_checks.py,
check_saving.py, app_page.py and check_window.py. None of them opens an app.
"""

import importlib
import io
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from mutagen.id3 import APIC, ID3, TDRC, TIT2, TPE1, TXXX, WOAS
from PIL import Image

from scmp3.cli_output import ERROR_MESSAGES
from scmp3.core.errors import ErrorKind

PACKAGING = Path(__file__).resolve().parents[2] / "packaging"


def load(name: str) -> ModuleType:
    """Import a check module by name, since packaging/ isn't a package."""
    if str(PACKAGING) not in sys.path:
        sys.path.insert(0, str(PACKAGING))
    return importlib.import_module(name)


checks = load("app_checks")
app_page = load("app_page")
saving = load("check_saving")
window = load("check_window")

# As long and as loud as conftest's silent MP3.
TRACK = checks.FreeTrack(
    url="https://soundcloud.com/ada/one-second",
    artist="Ada",
    title_start="One Second",
    year="2014",
    seconds=1,
    kbps=320,
    source_id="soundcloud:tracks:1",
)


@pytest.fixture(autouse=True)
def no_screenshots(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """The screenshots a check asked for, since a test mustn't take a picture of the screen."""
    asked: list[Path] = []
    for module in (saving, window):
        monkeypatch.setattr(module, "take_screenshot", asked.append)
    return asked


def jpeg(width: int, height: int) -> bytes:
    data = io.BytesIO()
    Image.new("RGB", (width, height)).save(data, "JPEG")
    return data.getvalue()


def save_track(source: Path, library: Path, *, cover: tuple[int, int] = (500, 500)) -> Path:
    """Put an MP3 in the library the way the app would save TRACK."""
    saved = library / TRACK.artist / "Ada - One Second.mp3"
    saved.parent.mkdir(parents=True)
    shutil.copyfile(source, saved)
    tags = ID3()
    tags.add(TIT2(encoding=1, text="One Second (Live)"))
    tags.add(TPE1(encoding=1, text=TRACK.artist))
    tags.add(TDRC(encoding=1, text=TRACK.year))
    tags.add(WOAS(url=TRACK.url))
    tags.add(TXXX(encoding=1, desc="SCMP3_SOURCE_ID", text=TRACK.source_id))
    tags.add(APIC(encoding=0, mime="image/jpeg", type=3, desc="", data=jpeg(*cover)))
    tags.save(saved, v2_version=3)
    return saved


class TestSavedTrack:
    def test_a_track_saved_as_it_should_be_has_no_problems(
        self, tiny_mp3: Path, tmp_path: Path
    ) -> None:
        saved = save_track(tiny_mp3, tmp_path)
        assert checks.saved_problems(TRACK, saved, tmp_path) == []

    def test_each_wrong_tag_is_named_with_what_it_should_be(
        self, tiny_mp3: Path, tmp_path: Path
    ) -> None:
        saved = save_track(tiny_mp3, tmp_path)
        tags = ID3(saved)
        tags.add(TPE1(encoding=1, text="Someone else"))
        tags.delall("WOAS")
        tags.save(saved, v2_version=3)
        assert checks.saved_problems(TRACK, saved, tmp_path) == [
            "its artist is Someone else, not Ada",
            f"its link is missing, not {TRACK.url}",
        ]

    def test_a_title_typed_by_hand_has_to_match_whole(self, tiny_mp3: Path, tmp_path: Path) -> None:
        saved = save_track(tiny_mp3, tmp_path)
        assert checks.saved_problems(TRACK, saved, tmp_path, "One Second (Live)") == []
        assert checks.saved_problems(TRACK, saved, tmp_path, "One Second") == [
            "its title is One Second (Live), not One Second"
        ]

    def test_a_small_cover_is_a_problem(self, tiny_mp3: Path, tmp_path: Path) -> None:
        saved = save_track(tiny_mp3, tmp_path, cover=(100, 100))
        assert checks.saved_problems(TRACK, saved, tmp_path) == [
            "its cover is image/jpeg at 100x100"
        ]

    def test_the_wrong_bitrate_is_a_problem(self, tiny_mp3: Path, tmp_path: Path) -> None:
        saved = save_track(tiny_mp3, tmp_path)
        copied = replace(TRACK, kbps=128)
        assert checks.saved_problems(copied, saved, tmp_path) == ["its bitrate is 320, not 128"]

    def test_audio_cut_short_is_a_problem(self, tiny_mp3: Path, tmp_path: Path) -> None:
        saved = save_track(tiny_mp3, tmp_path)
        longer = checks.CONVERTED.seconds
        [problem] = [
            problem
            for problem in checks.saved_problems(checks.CONVERTED, saved, tmp_path)
            if "long" in problem
        ]
        assert problem.endswith(f"s long, not {longer} s")

    def test_a_second_file_in_the_library_is_a_problem(
        self, tiny_mp3: Path, tmp_path: Path
    ) -> None:
        saved = save_track(tiny_mp3, tmp_path)
        (tmp_path / "left over.part").touch()
        [problem] = checks.saved_problems(TRACK, saved, tmp_path)
        assert "left over.part" in problem


class TestRetries:
    def run(self, outcomes: list[Exception | None]) -> tuple[int, list[int], list[float]]:
        """Run a check that ends as each outcome says, and return what happened."""
        attempts: list[int] = []
        pauses: list[float] = []

        def check(attempt: int) -> None:
            attempts.append(attempt)
            outcome = outcomes[attempt - 1]
            if outcome is not None:
                raise outcome

        return checks.run_with_retries(check, sleep=pauses.append), attempts, pauses

    def test_a_network_failure_is_tried_again(self) -> None:
        outcome = self.run([checks.NetworkFailure("offline"), None])
        assert outcome == (0, [1, 2], [checks.RETRY_PAUSE])

    def test_a_network_that_stays_down_fails_the_check(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        code, attempts, _ = self.run([checks.NetworkFailure("offline")] * checks.ATTEMPTS)
        assert (code, attempts) == (1, [1, 2, 3])
        assert "::error::offline (tried 3 times)" in capsys.readouterr().out

    def test_any_other_failure_isnt_tried_again(self) -> None:
        assert self.run([checks.CheckFailed("no cover")]) == (1, [1], [])

    def test_an_error_stays_on_one_line_for_github(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        checks.annotate("error", "First.\nSecond.")
        assert capsys.readouterr().out == "::error::First. / Second.\n"


class TestStep:
    def test_a_failure_starts_with_the_step_and_keeps_its_kind(self) -> None:
        with pytest.raises(checks.NetworkFailure, match=r"^Save it: offline$"):  # noqa: SIM117
            with checks.step("Save it"):
                raise checks.NetworkFailure("offline")

    def test_an_unexpected_error_names_the_step_too(self) -> None:
        with (
            pytest.raises(checks.CheckFailed, match=r"^Save it: KeyError: 'id'$"),
            checks.step("Save it"),
        ):
            raise KeyError("id")


class TestSavingFromTheCommandLine:
    def save(self, tmp_path: Path, **result: Any) -> Path:
        def run(command: list[str], **options: Any) -> subprocess.CompletedProcess[str]:
            assert command[1:3] == ["get", "--yes"]
            # The app keeps to the check's own folder.
            assert options["env"]["SCMP3_HOME"] == str(tmp_path / "home")
            return subprocess.CompletedProcess(command, **result)

        return saving.save(Path("app"), TRACK, tmp_path / "home", tmp_path / "music", run)

    def test_the_saved_file_is_the_path_the_app_printed(self, tmp_path: Path) -> None:
        saved = self.save(tmp_path, returncode=0, stdout="music/a.mp3\n", stderr="")
        assert saved == Path("music/a.mp3")

    def test_a_network_error_is_worth_another_try(self, tmp_path: Path) -> None:
        said = ERROR_MESSAGES[ErrorKind.service_down].format(source="SoundCloud")
        with pytest.raises(checks.NetworkFailure, match="isn't responding"):
            self.save(tmp_path, returncode=1, stdout="", stderr=said)

    def test_any_other_error_fails_with_what_the_app_said(self, tmp_path: Path) -> None:
        said = ERROR_MESSAGES[ErrorKind.convert_failed]
        with pytest.raises(checks.CheckFailed, match="couldn't be converted") as caught:
            self.save(tmp_path, returncode=1, stdout="", stderr=said)
        assert not isinstance(caught.value, checks.NetworkFailure)

    def test_an_app_that_prints_no_path_fails(self, tmp_path: Path) -> None:
        with pytest.raises(checks.CheckFailed, match="printed no path"):
            self.save(tmp_path, returncode=0, stdout="", stderr="")

    def test_a_failed_check_keeps_the_log_and_a_screenshot(
        self, tmp_path: Path, no_screenshots: list[Path]
    ) -> None:
        def run(command: list[str], **options: Any) -> subprocess.CompletedProcess[str]:
            log = Path(options["env"]["SCMP3_HOME"]) / "logs/sc-mp3.log"
            log.parent.mkdir(parents=True)
            log.write_text("what went wrong", encoding="utf-8")
            return subprocess.CompletedProcess(command, 1, "", "no")

        results = tmp_path / "results"
        with pytest.raises(checks.CheckFailed, match=r"^Save https://"):
            saving.check_app(Path("app"), tmp_path / "work", results, run)
        assert (results / "logs/sc-mp3.log").read_text(encoding="utf-8") == "what went wrong"
        assert no_screenshots == [results / "failed.png"]


class FakeDevTools:
    """Answers each script with the next value given, and records the other calls."""

    def __init__(self, *values: Any) -> None:
        self.values = list(values)
        self.inputs: list[dict[str, Any]] = []

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if method == "Runtime.evaluate":
            return {"result": {"value": self.values.pop(0)}}
        self.inputs.append({"method": method, **(params or {})})
        return {}


def page_with(*values: Any) -> Any:
    """A page whose scripts give these values, one after another, on a clock that only sleeps."""
    now = [0.0]

    def sleep(seconds: float) -> None:
        now[0] += seconds

    return app_page.AppPage(FakeDevTools(*values), clock=lambda: now[0], sleep=sleep)


class TestAppPage:
    def test_waiting_ends_once_the_script_gives_something(self) -> None:
        assert page_with(None, "", "Carefree").wait_for("the title", "script", 5) == "Carefree"

    def test_waiting_too_long_says_what_didnt_show(self) -> None:
        with pytest.raises(checks.CheckFailed, match=r"^the title didn't show within 1 s\.$"):
            page_with(*[None] * 10).wait_for("the title", "script", 1)

    def test_a_click_lands_in_the_middle_of_the_element(self) -> None:
        devtools = FakeDevTools({"x": 10, "y": 20})
        app_page.AppPage(devtools).click(".save-button")
        assert [(event["type"], event["x"], event["y"]) for event in devtools.inputs] == [
            ("mousePressed", 10, 20),
            ("mouseReleased", 10, 20),
        ]

    def test_a_covered_element_isnt_clicked(self) -> None:
        devtools = FakeDevTools({"problem": "is covered by <dialog>"})
        with pytest.raises(checks.CheckFailed, match="save-button is covered by <dialog>"):
            app_page.AppPage(devtools).click(".save-button")
        assert devtools.inputs == []

    def test_only_the_apps_loaded_page_is_picked(self) -> None:
        page = {"type": "page", "title": "sc-mp3", "webSocketDebuggerUrl": "ws://127.0.0.1/1"}
        others = [{"type": "worker", "title": "sc-mp3"}, {"type": "page", "title": "about:blank"}]
        assert app_page.page_socket(others) is None
        assert app_page.page_socket([*others, page]) == "ws://127.0.0.1/1"


class TestWindowCheck:
    def test_a_saved_track_ends_the_wait(self) -> None:
        job = {"state": "saved", "output_path": "a.mp3"}
        assert window.wait_for_job(page_with(None, job), TRACK, "saved") == job

    @pytest.mark.parametrize(
        ("kind", "error"),
        [("offline", checks.NetworkFailure), ("convert_failed", checks.CheckFailed)],
    )
    def test_a_track_that_stops_with_an_error_fails_with_its_kind(
        self, kind: str, error: type[Exception]
    ) -> None:
        job = {"state": "error", "error": {"kind": kind}}
        with pytest.raises(checks.CheckFailed, match=kind) as caught:
            window.wait_for_job(page_with(job), TRACK, "saved")
        assert type(caught.value) is error

    def test_setup_that_stops_at_a_step_says_which(self) -> None:
        place = {"x": 1, "y": 1}
        page = page_with(True, place, *[False] * 200)
        with pytest.raises(checks.CheckFailed, match="step 2 of setup"):
            window.go_through_setup(page)
