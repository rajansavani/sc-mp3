"""Save a free track through the built Windows app's own window, then close and reopen the app.

Usage: uv run python packaging/check_window.py --app <sc-mp3.exe> --port <port> --work <folder>
--results <folder>
release.yml runs this, and sets WebView2 to open the port first. It opens windows and uses the
clipboard, so don't run it on a PC in use. Screenshots and the app's log go into the results folder.
"""

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

# packaging/ is on sys.path when this file runs as a script.
from app_checks import (
    CONVERTED,
    COPIED,
    NETWORK_KINDS,
    CheckFailed,
    FreeTrack,
    NetworkFailure,
    app_environment,
    check_saved,
    keep_logs,
    run_with_retries,
    set_up_output,
    step,
    take_screenshot,
)
from app_page import AppPage, connect

UI_TIMEOUT = 30.0  # seconds
# The track's info, or its whole download and conversion.
TRACK_TIMEOUT = 120.0
CLOSE_TIMEOUT = 30.0

# No update checks, so nothing but the track is downloaded.
SETTINGS = {"check_engine_updates": False, "check_app_updates": False}
# How many steps first-run setup has.
SETUP_STEPS = 4
NEW_TITLE = "A title typed by the release check"

QUEUE_SHOWS = "document.querySelector('.top-bar') !== null"
SETUP_SHOWS = "document.querySelectorAll('.first-run-step[data-reached]').length === {number}"
# The link's job as Python sees it, once it has reached a state or stopped with an error.
JOB_REACHED = (
    "window.pywebview.api.snapshot().then(({{ jobs }}) => jobs.find((job) =>"
    " job.input === {url} && ['error', {state}].includes(job.state)) ?? null)"
)
SAVED_BANNER = "document.querySelector('.saved-message')?.textContent.trim()"
TITLE_FIELD = "#field-title"
EDITOR_SHOWS = f"document.querySelector('{TITLE_FIELD}')?.value.startsWith({{title}})"


@contextmanager
def open_app(app: Path, port: int, home: Path, output: Path) -> Iterator[AppPage]:
    """Open the app and yield its page. Afterwards the window is closed, as its X would do it."""
    # Redirected output keeps a traceback, which the app would otherwise only show in a box.
    with open(output, "ab") as stream:
        process = subprocess.Popen(
            [str(app)],
            env=app_environment(home, os.environ),
            stdout=stream,
            stderr=subprocess.STDOUT,
        )
    try:
        with step("Open the app"):
            page = connect(port, still_running=lambda: process.poll() is None)
        yield page
        with step("Close the window"):
            close_window(process)
    except BaseException:
        # The picture has to be taken while the window is still there.
        take_screenshot(output.with_name("failed.png"))
        raise
    finally:
        if process.poll() is None:
            taskkill(process, "/T", "/F")


def taskkill(process: subprocess.Popen[bytes], *flags: str) -> None:
    """End the app by its process id. Without /F, its window gets the message its X sends."""
    command = ["taskkill", "/PID", str(process.pid), *flags]
    subprocess.run(command, capture_output=True, check=False)


def close_window(process: subprocess.Popen[bytes]) -> None:
    """Close the app's window, and check that the app ends by itself with exit code 0."""
    taskkill(process)
    try:
        exit_code = process.wait(CLOSE_TIMEOUT)
    except subprocess.TimeoutExpired as error:
        raise CheckFailed(f"the app still ran {CLOSE_TIMEOUT:.0f} s later.") from error
    if exit_code != 0:
        raise CheckFailed(f"the app exited with {exit_code}.")


def go_through_setup(page: AppPage) -> None:
    """Accept each step of first-run setup, until the queue shows."""
    for number in range(1, SETUP_STEPS + 1):
        page.wait_for(f"step {number} of setup", SETUP_SHOWS.format(number=number), UI_TIMEOUT)
        page.click(".first-run-next")
    page.wait_for("the queue", QUEUE_SHOWS, UI_TIMEOUT)


def wait_for_job(page: AppPage, track: FreeTrack, state: str) -> dict[str, Any]:
    """Wait until the track reaches a state, or raise with the error it stopped at."""
    script = JOB_REACHED.format(url=json.dumps(track.url), state=json.dumps(state))
    job = page.wait_for(f"a track that's {state}", script, TRACK_TIMEOUT)
    if job["state"] != "error":
        return job
    error = job["error"]
    failure = NetworkFailure if error["kind"] in NETWORK_KINDS else CheckFailed
    raise failure(f"the track stopped with the error {error['kind']}: {error.get('detail')}.")


def paste(page: AppPage, track: FreeTrack) -> None:
    """Paste the track's link, and check that the editor then shows that track."""
    with step(f"Paste {track.url}"):
        # clip.exe comes with Windows, and puts what it reads on the clipboard.
        subprocess.run(["clip"], input=track.url, text=True, check=True)
        # Out of the link field, which has focus after setup and would wait for Add.
        page.click(".app-queue")
        page.press_ctrl("v", "paste")
        wait_for_job(page, track, "needs_review")
    with step("Show it in the editor"):
        script = EDITOR_SHOWS.format(title=json.dumps(track.title_start))
        page.wait_for(f"{track.title_start} in the editor", script, UI_TIMEOUT)


def save_through_window(page: AppPage, track: FreeTrack, results: Path) -> Path:
    """Paste the track's link, give it a new title, save it, and return the saved file."""
    paste(page, track)
    take_screenshot(results / "editor.png")
    with step("Change the title"):
        page.retype(TITLE_FIELD, NEW_TITLE)
    with step("Save the track"):
        page.click(".save-button")
        job = wait_for_job(page, track, "saved")
        page.wait_for("the saved message", SAVED_BANNER, UI_TIMEOUT)
        take_screenshot(results / "saved.png")
    return Path(job["output_path"])


def check_app(app: Path, port: int, work: Path, results: Path) -> None:
    """Set the app up, save a track, paste another, and check that the app opens again."""
    home, library = work / "home", work / "home/music/sc-mp3"
    settings = home / "config/settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(json.dumps(SETTINGS), encoding="utf-8")
    results.mkdir(parents=True, exist_ok=True)
    try:
        with open_app(app, port, home, results / "output.txt") as page:
            with step("Go through setup"):
                go_through_setup(page)
            saved = save_through_window(page, CONVERTED, results)
            with step("Check the saved MP3"):
                check_saved(CONVERTED, saved, library, NEW_TITLE)
            # Right after typing a title and saving, which once kept the next track off the screen.
            paste(page, COPIED)
            take_screenshot(results / "next.png")
        with (
            open_app(app, port, home, results / "output.txt") as page,
            step("Show the queue again"),
        ):
            # Setup is done, so the app opens at the queue.
            page.wait_for("the queue", QUEUE_SHOWS, UI_TIMEOUT)
            take_screenshot(results / "reopened.png")
    finally:
        keep_logs(home, results)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Save a track through the Windows app's window.")
    parser.add_argument("--app", type=Path, required=True, help="the built sc-mp3.exe")
    parser.add_argument("--port", type=int, required=True, help="WebView2's debugging port")
    parser.add_argument("--work", type=Path, required=True, help="where the app's files go")
    parser.add_argument("--results", type=Path, required=True, help="where the evidence goes")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the check, and return 0 only when every step worked."""
    set_up_output()
    args = parse_args(argv)
    app = args.app.resolve()

    # Each attempt gets its own folders, so a failed one leaves nothing behind.
    def attempt(number: int) -> None:
        work, results = args.work.resolve() / str(number), args.results / f"try-{number}"
        check_app(app, args.port, work, results)

    return run_with_retries(attempt)


if __name__ == "__main__":
    sys.exit(main())
