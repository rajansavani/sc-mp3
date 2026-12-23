"""Drives the page inside the app's window through WebView2's debugging port."""

import json
import time
import urllib.request
from collections.abc import Callable
from typing import Any, Protocol
from urllib.parse import urlsplit

from app_checks import CheckFailed

from scmp3.app.devtools import BrowserDevTools, open_socket

START_TIMEOUT = 60.0  # seconds
POLL_PAUSE = 0.25
# The page's title, which tells the app's page from any other the port lists.
PAGE_TITLE = "sc-mp3"
CTRL = 2  # DevTools' number for the Ctrl key

# Scrolls an element into view and returns its middle, or why a mouse couldn't click it there.
MIDDLE_OF = """(() => {
  const element = document.querySelector(%s);
  if (!element) return { problem: "isn't on the page" };
  element.scrollIntoView({ block: "center" });
  const box = element.getBoundingClientRect();
  const [x, y] = [box.x + box.width / 2, box.y + box.height / 2];
  const top = document.elementFromPoint(x, y);
  if (!element.contains(top)) return { problem: `is covered by ${top?.outerHTML.slice(0, 200)}` };
  return { x, y };
})()"""


class DevTools(Protocol):
    """The part of the DevTools client the page needs, so tests can pass a fake."""

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]: ...


class AppPage:
    """The app's page, used the way someone would: with a mouse and a keyboard."""

    def __init__(
        self,
        devtools: DevTools,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._devtools = devtools
        self._clock = clock
        self._sleep = sleep

    def evaluate(self, script: str) -> Any:
        """Run a JavaScript expression in the page, wait for its promise, and return its value."""
        answer = self._devtools.call(
            "Runtime.evaluate",
            {"expression": script, "awaitPromise": True, "returnByValue": True},
        )
        if "exceptionDetails" in answer:
            problem = answer["exceptionDetails"].get("exception", {}).get("description")
            raise CheckFailed(f"the page's script failed: {problem}")
        return answer["result"].get("value")

    def wait_for(self, what: str, script: str, timeout: float) -> Any:
        """Wait until the script's value is truthy, and return it. `what` goes in the error."""
        deadline = self._clock() + timeout
        while not (value := self.evaluate(script)):
            if self._clock() > deadline:
                raise CheckFailed(f"{what} didn't show within {timeout:.0f} s.")
            self._sleep(POLL_PAUSE)
        return value

    def click(self, selector: str) -> None:
        """Click the middle of an element with the mouse, unless something covers it."""
        place = self.evaluate(MIDDLE_OF % json.dumps(selector))
        if "problem" in place:
            raise CheckFailed(f"{selector} {place['problem']}.")
        for event in ("mousePressed", "mouseReleased"):
            self._devtools.call(
                "Input.dispatchMouseEvent",
                {"type": event, "button": "left", "clickCount": 1, **place},
            )

    def press_ctrl(self, letter: str, command: str) -> None:
        """Press Ctrl and a letter. DevTools takes the edit it stands for by name, like `paste`."""
        key = {
            "key": letter,
            "code": f"Key{letter.upper()}",
            "windowsVirtualKeyCode": ord(letter.upper()),
            "modifiers": CTRL,
        }
        self._devtools.call(
            "Input.dispatchKeyEvent", {"type": "rawKeyDown", "commands": [command], **key}
        )
        self._devtools.call("Input.dispatchKeyEvent", {"type": "keyUp", **key})

    def retype(self, selector: str, text: str) -> None:
        """Click a field, select what it holds, and type over it."""
        self.click(selector)
        self.press_ctrl("a", "selectAll")
        self._devtools.call("Input.insertText", {"text": text})


def connect(port: int, *, still_running: Callable[[], bool]) -> AppPage:
    """Wait for the app's page to show up on the debugging port, and connect to it."""
    targets = []
    deadline = time.monotonic() + START_TIMEOUT
    while time.monotonic() < deadline:
        if not still_running():
            raise CheckFailed("the app closed by itself while it started.")
        targets = listed_targets(port)
        socket_url = page_socket(targets)
        if socket_url is not None:
            return AppPage(BrowserDevTools(open_socket(port, urlsplit(socket_url).path)))
        time.sleep(POLL_PAUSE)
    listed = [(target.get("type"), target.get("title")) for target in targets]
    raise CheckFailed(
        f"the app's page wasn't on port {port} within {START_TIMEOUT:.0f} s, only {listed}."
    )


def listed_targets(port: int) -> list[dict[str, Any]]:
    """What the debugging port lists, or nothing while it isn't open yet."""
    # Never through a proxy, since the port is on this machine.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}/json/list", timeout=5) as response:
            return json.load(response)
    except OSError:
        return []


def page_socket(targets: list[dict[str, Any]]) -> str | None:
    """The WebSocket address of the app's page, once it has loaded far enough to have a title."""
    for target in targets:
        if target.get("type") == "page" and target.get("title") == PAGE_TITLE:
            return target.get("webSocketDebuggerUrl")
    return None
