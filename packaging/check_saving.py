"""Save two free tracks with a built app from the command line, and check the MP3s.

Usage: uv run python packaging/check_saving.py --app <executable> --work <folder> --results <folder>
release.yml runs this on each app it builds. The app's log goes into the results folder.
"""

import argparse
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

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

from scmp3.cli_output import ERROR_MESSAGES

# How long one track may take. It includes the app's start, which is slow the first time.
SAVE_TIMEOUT = 180  # seconds

type RunApp = Callable[..., subprocess.CompletedProcess[str]]


def save(app: Path, track: FreeTrack, home: Path, library: Path, run: RunApp) -> Path:
    """Run `sc-mp3 get --yes` on the track, and return the path it printed."""
    result = run(
        [str(app), "get", "--yes", "--out", str(library), track.url],
        env=app_environment(home, os.environ),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=SAVE_TIMEOUT,
    )
    if result.returncode != 0:
        said = result.stderr.strip()
        failure = NetworkFailure if is_network_failure(said) else CheckFailed
        raise failure(f"sc-mp3 get exited with {result.returncode} and said: {said}")
    printed = result.stdout.strip()
    if not printed:
        raise CheckFailed("sc-mp3 get exited with 0, but printed no path.")
    return Path(printed)


def is_network_failure(said: str) -> bool:
    """Whether the app's error message is one of those for a network failure."""
    messages = (ERROR_MESSAGES[kind].format(source="SoundCloud") for kind in NETWORK_KINDS)
    return any(message in said for message in messages)


def check_app(app: Path, work: Path, results: Path, run: RunApp = subprocess.run) -> None:
    """Save each track into a library of its own, and check what's in it."""
    home = work / "home"
    results.mkdir(parents=True, exist_ok=True)
    try:
        for name, track in {"converted": CONVERTED, "copied": COPIED}.items():
            library = work / name
            with step(f"Save {track.url} from the command line"):
                saved = save(app, track, home, library, run)
            with step(f"Check the {name} MP3"):
                check_saved(track, saved, library)
    except CheckFailed:
        take_screenshot(results / "failed.png")
        raise
    finally:
        keep_logs(home, results)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Save two tracks with a built app.")
    parser.add_argument("--app", type=Path, required=True, help="the app's executable")
    parser.add_argument("--work", type=Path, required=True, help="where the app's files go")
    parser.add_argument("--results", type=Path, required=True, help="where the log goes")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the check, and return 0 only when both tracks were saved as they should be."""
    set_up_output()
    args = parse_args(argv)
    app = args.app.resolve()

    # Each attempt gets its own folders, so a failed one leaves nothing behind.
    def attempt(number: int) -> None:
        check_app(app, args.work.resolve() / str(number), args.results / f"try-{number}")

    return run_with_retries(attempt)


if __name__ == "__main__":
    sys.exit(main())
