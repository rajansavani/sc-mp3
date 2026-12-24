"""Finishing the app's work when macOS quits it.

On Command-Q, Quit in the Dock and logging out, AppKit ends the process from inside pywebview's
run loop, so nothing after webview.start() runs. It says so first, and waits for whoever listens.
"""

import logging
import sys
import threading
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)


def once(task: Callable[[], None]) -> Callable[[], None]:
    """The task as a function that runs it on the first call, and does nothing on later ones."""
    lock = threading.Lock()

    def run() -> None:
        # Never released, so every later call finds it taken.
        if lock.acquire(blocking=False):
            task()

    return run


def when_macos_quits(
    task: Callable[[], None], *, platform: str = sys.platform, app_kit: Any = None
) -> None:
    """Run the task just before AppKit ends the process. Does nothing on Windows and Linux.

    pywebview has asked about unsaved tracks by then, so the app is really closing.
    """
    if platform != "darwin":
        return
    # Tests pass `app_kit`.
    if app_kit is None:
        import AppKit

        app_kit = AppKit

    def on_quit(_notification: Any) -> None:
        try:
            task()
        # AppKit ends the process either way, so the log is the only place left to say it.
        except Exception:
            log.exception("sc-mp3 couldn't finish its work before macOS quit it")

    # With no queue, AppKit runs this on the main thread and waits for it to return.
    app_kit.NSNotificationCenter.defaultCenter().addObserverForName_object_queue_usingBlock_(
        app_kit.NSApplicationWillTerminateNotification, None, None, on_quit
    )
