"""Static checks that every error Python can send the UI has its words and its buttons there, and
every job state its status line.

A missing entry would show the "no message for" fallback instead of PLAN §4.11's next step. The
checks of tests/fixtures/js_blocks.py, which reads the files, are here too.
"""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import get_args

import pytest

from scmp3.app.account_problems import PROFILE_LEFT
from scmp3.app.main import WEB_DIR
from scmp3.app.signin import WindowProblem
from scmp3.core.errors import ErrorKind, ErrorPlace, ErrorReason
from scmp3.core.models import JobState
from scmp3.core.tokens import TokenProblem


def load_js_blocks() -> ModuleType:
    """tests/fixtures/js_blocks.py, which pytest's importlib mode can't import by name."""
    name = "scmp3_test_js_blocks"
    if name not in sys.modules:
        path = Path(__file__).parents[1] / "fixtures" / "js_blocks.py"
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.modules[name] = module
    return sys.modules[name]


js_blocks = load_js_blocks()
block = js_blocks.block
entries = js_blocks.entries
keys = js_blocks.keys

ERRORS_JS = (WEB_DIR / "strings" / "errors.js").read_text(encoding="utf-8")
ACCOUNT_JS = (WEB_DIR / "strings" / "account.js").read_text(encoding="utf-8")
JOB_VIEW_JS = (WEB_DIR / "components" / "job-view.js").read_text(encoding="utf-8")
# The places a disk error can be about besides the library, each with its own words.
OTHER_PLACES = sorted(set(get_args(ErrorPlace)) - {"library"})
BANNER_TONES = {'"danger"', '"warn"', '"neutral"'}


def error_variants() -> dict[str, str]:
    """Each variant of an error kind's words in errors.js, with its kind."""
    found = {}
    for kind in keys(ERRORS_JS, "errors"):
        if "variants" not in keys(ERRORS_JS, "errors", kind):
            continue
        for variant in keys(ERRORS_JS, "errors", kind, "variants"):
            found[variant] = kind
    return found


@pytest.mark.parametrize("kind", list(ErrorKind))
def test_every_error_kind_has_its_status_and_headline(kind: ErrorKind) -> None:
    assert {"status", "headline"} <= keys(ERRORS_JS, "errors", kind.value)


@pytest.mark.parametrize("kind", list(ErrorKind))
def test_every_error_kind_has_a_banner_with_a_tone_and_buttons(kind: ErrorKind) -> None:
    banner = entries(JOB_VIEW_JS, "ERROR_KINDS", kind.value)
    assert banner["tone"] in BANNER_TONES
    assert "actions" in banner


def test_the_error_variants_are_the_reasons_and_the_places_besides_the_library() -> None:
    # The names job-view.js's errorVariant() gives: the disk error's places, the YouTube reasons
    # a video is unavailable, and a re-tag's file reasons.
    assert set(error_variants()) == {*get_args(ErrorReason), *OTHER_PLACES}


@pytest.mark.parametrize("variant", [*get_args(ErrorReason), *OTHER_PLACES])
def test_every_error_reason_and_place_has_its_own_headline(variant: str) -> None:
    kind = error_variants().get(variant)
    assert kind is not None, f"no words for {variant}"
    assert "headline" in keys(ERRORS_JS, "errors", kind, "variants", variant)


@pytest.mark.parametrize("place", OTHER_PLACES)
def test_a_disk_error_outside_the_library_has_its_own_words_and_buttons(place: str) -> None:
    # Without these, the error would offer to choose another library folder.
    assert place in keys(ERRORS_JS, "errors", "disk", "variants")
    assert place in keys(JOB_VIEW_JS, "ERROR_KINDS", "disk", "variants")


def test_every_job_state_has_a_status_line() -> None:
    # job-view.js turns each state into its status line from strings/main.js.
    assert keys(JOB_VIEW_JS, "STATUS") == {state.value for state in JobState}


@pytest.mark.parametrize("problem", list(WindowProblem))
def test_every_sign_in_window_problem_has_words(problem: WindowProblem) -> None:
    assert problem.value in keys(ACCOUNT_JS, "windowProblems")


@pytest.mark.parametrize("problem", list(TokenProblem))
def test_every_refused_paste_has_words(problem: TokenProblem) -> None:
    assert problem.value in keys(ACCOUNT_JS, "refused")


def test_a_browser_profile_left_after_signing_out_has_words() -> None:
    assert PROFILE_LEFT in keys(ACCOUNT_JS, "signOutProblems")


@pytest.mark.parametrize("name", ["problems", "windowProblems", "signOutProblems"])
def test_every_sign_in_task_has_words_for_an_unexpected_problem(name: str) -> None:
    assert "other" in keys(ACCOUNT_JS, name)


# The block reader


def test_the_block_reader_stops_at_the_matching_brace() -> None:
    assert block("a: { b: { c: 1 }, d: `${x}` } e: {}", "a") == " b: { c: 1 }, d: `${x}` "


def test_the_key_reader_finds_inline_and_nested_keys() -> None:
    text = "const x = {\n  outer: {\n    one: 1,\n    two: {\n      deep: 3,\n    },\n  },\n};\n"
    assert keys(text, "x") == {"outer"}
    assert keys(text, "x", "outer") == {"one", "two"}
    assert keys(text, "x", "outer", "two") == {"deep"}
    # A first name alone is found at any depth.
    assert keys(text, "two") == {"deep"}
    assert keys("  flat: { a: 1, b: 2 },\n", "flat") == {"a", "b"}


def test_the_key_reader_skips_comments_and_strings() -> None:
    text = 'export const X = {\n  // a, b: {\n  c: "d: {, e",\n  f: `${g}, h: }`,\n  i: 1 };'
    assert keys(text, "X") == {"c", "f", "i"}


def test_the_entry_reader_gives_each_value_as_written() -> None:
    text = 'const X = { tone: "warn", actions: ["retry", "remove"], more: { tone: "ok" } };'
    assert entries(text, "X") == {
        "tone": '"warn"',
        "actions": '["retry", "remove"]',
        "more": '{ tone: "ok" }',
    }


def test_a_block_that_isnt_there_is_named_in_the_failure() -> None:
    with pytest.raises(AssertionError, match="no y block"):
        keys("const x = { a: 1 };", "y")
    with pytest.raises(AssertionError, match=r"no b block in x\.b"):
        keys("const x = { a: 1 };", "x", "b")
