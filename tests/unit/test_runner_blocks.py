"""Tests for how the live checks tell a blocked GitHub runner from a real failure.

The blocks are what the canary's failed runs logged, and tests/network/conftest.py decides.
"""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

VIDEO = "https://www.youtube.com/watch?v=Yy-NyPTRYU8"
TRACK = "https://soundcloud.com/ashburyheightsofficial/traffic-tcp-demo-2008-1"
WEBPAGE_429 = (
    "[youtube] Yy-NyPTRYU8: Unable to download webpage: HTTP Error 429: Too Many Requests "
    "(caused by <HTTPError 429: Too Many Requests>)"
)
API_403 = (
    "[youtube] Yy-NyPTRYU8: Unable to download API page: HTTP Error 403: Forbidden "
    "(caused by <HTTPError 403: Forbidden>)"
)
NO_ANSWER = (
    "[youtube] Yy-NyPTRYU8: Failed to extract any player response; please report this issue on  "
    "https://github.com/yt-dlp/yt-dlp/issues?q= , filling out the appropriate issue template. "
    "Confirm you are on the latest version using  yt-dlp -U"
)


def load_network_conftest() -> ModuleType:
    """tests/network/conftest.py, which pytest loads by itself only for the live checks."""
    path = Path(__file__).parents[1] / "network" / "conftest.py"
    spec = importlib.util.spec_from_file_location("scmp3_test_network_conftest", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


network = load_network_conftest()


def not_saved(url: str, kind: str, detail: str) -> str:
    """The line `scmp3 get` logs for a link it couldn't save."""
    return f"Couldn't save {url}: {kind}: {detail}"


YOUTUBE_BLOCKS = {
    "run 45027293194": [
        WEBPAGE_429,
        "ERROR: [youtube] Yy-NyPTRYU8: This content isn\u2019t available.",
        not_saved(
            VIDEO,
            "engine_outdated",
            "[youtube] Yy-NyPTRYU8: This content isn\u2019t available.",
        ),
    ],
    "run 45212188829": [
        WEBPAGE_429,
        *[API_403] * 4,
        f"ERROR: {NO_ANSWER}",
        not_saved(VIDEO, "engine_outdated", NO_ANSWER),
    ],
    "runs 45848553841 and 47661004291": [
        "ERROR: [youtube] Yy-NyPTRYU8: Video unavailable. This content isn\u2019t available.",
        not_saved(
            VIDEO,
            "unavailable",
            "[youtube] Yy-NyPTRYU8: Video unavailable. This content isn\u2019t available.",
        ),
    ],
    "the bot check": [
        not_saved(
            VIDEO,
            "bot_check",
            "[youtube] Yy-NyPTRYU8: Sign in to confirm you\u2019re not a bot. This helps protect "
            "our community. Use --cookies-from-browser or --cookies for the authentication. See  "
            "https://github.com/yt-dlp/yt-dlp/wiki/FAQ for how to manually pass cookies",
        ),
    ],
    "the rate limit": [
        not_saved(
            VIDEO,
            "rate_limited",
            "[youtube] Yy-NyPTRYU8: Video unavailable. This content isn't available, try again "
            "later. The current session has been rate-limited by YouTube for up to an hour.",
        ),
    ],
}
REAL_FAILURES = {
    "nothing was logged": [],
    "no answer without a 429": [
        "[youtube] Yy-NyPTRYU8: Unable to download webpage: HTTP Error 403: Forbidden",
        API_403,
        not_saved(VIDEO, "engine_outdated", NO_ANSWER),
    ],
    "a missing format": [
        not_saved(
            VIDEO,
            "engine_outdated",
            "[youtube] Yy-NyPTRYU8: Requested format is not available. "
            "Use --list-formats for a list of available formats",
        ),
    ],
    "a missing format after a 429": [
        WEBPAGE_429,
        not_saved(
            VIDEO, "engine_outdated", "[youtube] Yy-NyPTRYU8: Requested format is not available."
        ),
    ],
    "a failed signature after a 429": [
        WEBPAGE_429,
        not_saved(VIDEO, "engine_outdated", "[youtube] Yy-NyPTRYU8: Signature extraction failed"),
    ],
    "a refused download": [
        not_saved(VIDEO, "engine_outdated", "unable to download video data: HTTP Error 403"),
    ],
    "a removed video": [
        not_saved(
            VIDEO,
            "unavailable",
            "[youtube] Yy-NyPTRYU8: Video unavailable. This video has been removed by the uploader",
        ),
    ],
    "a private video": [
        not_saved(
            VIDEO,
            "unavailable",
            "[youtube] Yy-NyPTRYU8: Private video. "
            "Sign in if you\u2019ve been granted access to this video",
        ),
    ],
    "a SoundCloud rate limit": [
        not_saved(TRACK, "rate_limited", "[soundcloud] 1: Unable to download JSON metadata"),
    ],
    "a removed SoundCloud track": [
        not_saved(TRACK, "unavailable", "[soundcloud] This content isn't available."),
    ],
    "a DRM refusal": [
        not_saved(TRACK, "drm", "the track's availability is drm"),
    ],
}


@pytest.mark.parametrize("messages", YOUTUBE_BLOCKS.values(), ids=YOUTUBE_BLOCKS.keys())
def test_a_youtube_block_is_the_runners_problem(messages: list[str]) -> None:
    reason = network.runner_block(messages)
    assert reason is not None
    assert reason.startswith(network.YOUTUBE_BLOCK)
    # The summary shows the error, since a skip hides the log, but no link to yt-dlp's pages.
    assert "[youtube] Yy-NyPTRYU8: " in reason
    assert "github.com" not in reason


def test_a_track_blocked_in_the_runners_country_is_the_runners_problem() -> None:
    # What run 50478205936 logged.
    messages = [
        "ERROR: [soundcloud] This video is not available from your location due to geo restriction",
        not_saved(TRACK, "geo_blocked", "the track's availability is geo_blocked"),
    ]
    assert network.runner_block(messages) == network.COUNTRY_BLOCK


@pytest.mark.parametrize("messages", REAL_FAILURES.values(), ids=REAL_FAILURES.keys())
def test_anything_else_is_a_real_failure(messages: list[str]) -> None:
    assert network.runner_block(messages) is None


@pytest.fixture
def summary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A GitHub runner's environment, with its job summary in this file."""
    path = tmp_path / "summary.md"
    path.touch()
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(path))
    return path


def test_a_block_on_a_runner_skips_and_says_why_in_the_summary(summary: Path) -> None:
    messages = [not_saved(TRACK, "geo_blocked", "the track's availability is geo_blocked")]
    with pytest.raises(pytest.skip.Exception, match="country"):
        network.skip_if_blocked("test_get", messages)
    assert summary.read_text(encoding="utf-8") == f"- Skipped `test_get`. {network.COUNTRY_BLOCK}\n"


def test_a_real_failure_on_a_runner_isnt_skipped(summary: Path) -> None:
    network.skip_if_blocked("test_get", REAL_FAILURES["a missing format"])
    assert summary.read_text(encoding="utf-8") == ""


def test_a_block_off_the_runners_isnt_skipped(
    summary: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS")
    network.skip_if_blocked("test_get", YOUTUBE_BLOCKS["the bot check"])
    assert summary.read_text(encoding="utf-8") == ""
