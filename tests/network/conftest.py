"""Skips a live check when only GitHub's runner is in the way, with the reason in the job summary.

YouTube blocks datacenter addresses like the runners', and a runner can be in a country where a
label's track is blocked. Neither means sc-mp3 or a site broke. Everything else still fails, and
off GitHub's runners these fail too.
"""

import os
import re
from collections.abc import Callable, Sequence

import pytest

from scmp3.core.errors import ErrorKind

# How `scmp3 get` logs a link it couldn't save: the link, the error's kind, then its detail.
NOT_SAVED = re.compile(r"Couldn't save \S+: (?P<kind>\w+): (?P<detail>.*)", re.DOTALL)
# YouTube's notice for a blocked address. A removed or private video gets a longer one.
BLOCKED_NOTICE = re.compile(
    r"\[youtube\] \S+: (Video unavailable\. )?This content isn't available\.?"
)
# yt-dlp's words when YouTube answered none of its requests.
NO_ANSWER = "Failed to extract any player response"
TOO_MANY_REQUESTS = "HTTP Error 429"
# The advice yt-dlp ends some errors with: to report the problem, or to pass cookies.
ADVICE = re.compile(r"(; please report this issue| Use --cookies).*", re.DOTALL)

COUNTRY_BLOCK = "This track is blocked in the country that GitHub's runner is in."
YOUTUBE_BLOCK = "YouTube blocked GitHub's runner, so this check needs a home connection."


@pytest.fixture
def skip_if_runner_is_blocked(
    request: pytest.FixtureRequest, caplog: pytest.LogCaptureFixture
) -> Callable[[], None]:
    """Call this after `scmp3 get`, and before checking what it did."""
    return lambda: skip_if_blocked(request.node.name, caplog.messages)


def skip_if_blocked(test: str, messages: Sequence[str]) -> None:
    """Skip the test if the log says that GitHub's runner is blocked from its link."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    reason = runner_block(messages)
    if reason is None:
        return
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write(f"- Skipped `{test}`. {reason}\n")
    pytest.skip(reason)


def runner_block(messages: Sequence[str]) -> str | None:
    """Why a runner can't check a link, from what `scmp3 get` logged. None for a real failure."""
    failure = next(filter(None, map(NOT_SAVED.fullmatch, messages)), None)
    if failure is None:
        return None
    kind, detail = failure["kind"], failure["detail"]
    if kind == ErrorKind.geo_blocked:
        return COUNTRY_BLOCK
    if is_youtube_block(kind, detail, messages):
        # The skip hides the log, so the reason keeps the error. The canary's issue repeats it, so
        # yt-dlp's advice goes, with its links to yt-dlp's own pages.
        return f"{YOUTUBE_BLOCK} The error was: {ADVICE.sub('', detail)}"
    return None


def is_youtube_block(kind: str, detail: str, messages: Sequence[str]) -> bool:
    """Whether YouTube refused the runner's address, rather than changed how its site works."""
    if not detail.startswith("[youtube] "):
        return False
    if kind in (ErrorKind.bot_check, ErrorKind.rate_limited):
        return True
    # YouTube writes "isn't" with a typographic apostrophe.
    if BLOCKED_NOTICE.fullmatch(detail.replace("\u2019", "'")):
        return True
    # A changed site can leave no answer too, so this counts only when YouTube also sent a 429.
    return NO_ANSWER in detail and any(
        message.startswith("[youtube] ") and TOO_MANY_REQUESTS in message for message in messages
    )
