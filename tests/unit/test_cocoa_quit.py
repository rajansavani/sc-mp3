"""Tests for finishing the app's work when macOS quits it, with a stand-in for AppKit."""

import logging
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from scmp3.app import main
from scmp3.app.cocoa_quit import once, when_macos_quits

WILL_TERMINATE = "NSApplicationWillTerminateNotification"


class FakeAppKit:
    """AppKit's notification center, which runs what listens when the app is quit."""

    NSApplicationWillTerminateNotification = WILL_TERMINATE

    def __init__(self) -> None:
        self.listeners: list[tuple[str, Callable[[Any], None]]] = []
        self.NSNotificationCenter = SimpleNamespace(defaultCenter=lambda: self)

    def addObserverForName_object_queue_usingBlock_(
        self, name: str, sender: Any, queue: Any, block: Callable[[Any], None]
    ) -> None:
        # A queue would let AppKit end the process before the block had run.
        assert (sender, queue) == (None, None)
        self.listeners.append((name, block))

    def quit(self) -> None:
        for name, block in self.listeners:
            if name == WILL_TERMINATE:
                block(None)


def test_quitting_on_macos_runs_the_task() -> None:
    app_kit, ran = FakeAppKit(), []
    when_macos_quits(lambda: ran.append("finished"), platform="darwin", app_kit=app_kit)
    assert ran == []
    app_kit.quit()
    assert ran == ["finished"]


def test_the_task_runs_once_when_the_app_quits_and_the_window_closes_too() -> None:
    app_kit, ran = FakeAppKit(), []
    finish = once(lambda: ran.append("finished"))
    when_macos_quits(finish, platform="darwin", app_kit=app_kit)
    app_kit.quit()
    finish()
    assert ran == ["finished"]


def test_an_error_while_quitting_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    def fail() -> None:
        raise OSError("the disk is full")

    app_kit = FakeAppKit()
    when_macos_quits(fail, platform="darwin", app_kit=app_kit)
    with caplog.at_level(logging.ERROR):
        app_kit.quit()
    assert "couldn't finish its work" in caplog.text
    assert "the disk is full" in caplog.text


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_nothing_is_set_up_off_macos(platform: str) -> None:
    app_kit = FakeAppKit()
    when_macos_quits(lambda: None, platform=platform, app_kit=app_kit)
    assert app_kit.listeners == []


def test_shutting_down_keeps_the_windows_place_before_it_waits_for_saves(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    done: list[str] = []

    def record(name: str) -> Callable[..., None]:
        return lambda *args: done.append(name)

    context = SimpleNamespace(
        account=SimpleNamespace(shut_down=record("account")),
        updates=SimpleNamespace(stop=record("updates")),
        jobs=SimpleNamespace(shut_down=record("jobs")),
    )
    monkeypatch.setattr(main.webview_data, "remove_data_folder", record("webview data"))
    main.shut_down(context, SimpleNamespace(keep=record("place")))
    assert done == ["place", "account", "updates", "jobs", "webview data"]
