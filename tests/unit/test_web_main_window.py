"""Static checks of the main window's UI: every banner action, cleanup and choice has its text.

The behavior itself is checked in a browser against the mock. These catch a cleanup or a choice
added in Python without its words in the UI. test_web_error_texts.py checks the error kinds'.
"""

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import get_args

import pytest

from scmp3.app.main import WEB_DIR
from scmp3.core.errors import ErrorKind
from scmp3.core.models import AudioFormat, ChangeKind, SourceKind, TitleStyle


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


keys = load_js_blocks().keys

# The colors T-020 added for banners, notes and dialogs.
T020_TOKENS = [
    "--warn-surface",
    "--warn-line",
    "--danger",
    "--danger-surface",
    "--danger-line",
    "--field-error-line",
    "--scrim",
    "--dialog-bg",
]

STRINGS = WEB_DIR / "strings" / "main.js"
# The job error texts, which main.js takes in.
ERROR_STRINGS = WEB_DIR / "strings" / "errors.js"
JOB_VIEW = WEB_DIR / "components" / "job-view.js"
BANNERS = WEB_DIR / "components" / "EditorBanners.js"
MOCK_FIELD_CHECKS = WEB_DIR / "mock" / "field-checks.js"

# Typographic apostrophes and single quotes. UI text uses the straight one.
LEFT_QUOTE, RIGHT_QUOTE = chr(0x2018), chr(0x2019)
CURLY_APOSTROPHES = re.compile(f"[{LEFT_QUOTE}{RIGHT_QUOTE}]")


def strings_text() -> str:
    return STRINGS.read_text(encoding="utf-8")


def error_strings_text() -> str:
    return ERROR_STRINGS.read_text(encoding="utf-8")


def test_every_banner_action_has_a_label_and_a_handler() -> None:
    lists = re.findall(r"actions: \[([^\]]*)\]", JOB_VIEW.read_text(encoding="utf-8"))
    actions = set(re.findall(r'"(\w+)"', " ".join(lists)))
    assert actions
    assert actions <= keys(error_strings_text(), "errorActions")
    assert actions <= keys(BANNERS.read_text(encoding="utf-8"), "ACTIONS")


def test_every_error_offers_remove_from_the_queue_last() -> None:
    lists = re.findall(r"actions: \[([^\]]*)\]", JOB_VIEW.read_text(encoding="utf-8"))
    assert len(lists) > len(ErrorKind)
    for actions in lists:
        assert re.findall(r'"(\w+)"', actions)[-1:] == ["remove"], actions


def test_every_field_refusal_the_mock_sends_has_text() -> None:
    reasons = set(re.findall(r'"([A-Z][A-Z_]+)"', MOCK_FIELD_CHECKS.read_text(encoding="utf-8")))
    assert reasons
    assert reasons <= keys(strings_text(), "fieldErrors")


@pytest.mark.parametrize(
    "strings_file", sorted((WEB_DIR / "strings").glob("*.js")), ids=lambda path: path.name
)
def test_ui_text_uses_straight_apostrophes(strings_file: Path) -> None:
    lines = strings_file.read_text(encoding="utf-8").splitlines()
    curly = [number for number, line in enumerate(lines, start=1) if CURLY_APOSTROPHES.search(line)]
    assert curly == [], f"curly apostrophes on lines {curly}"


def test_the_apostrophe_check_sees_both_curly_kinds() -> None:
    sample = f"it{RIGHT_QUOTE}s {LEFT_QUOTE}this{RIGHT_QUOTE} it's"
    assert CURLY_APOSTROPHES.findall(sample) == [RIGHT_QUOTE, LEFT_QUOTE, RIGHT_QUOTE]


def test_every_cleanup_kind_has_a_label_for_when_it_is_off() -> None:
    assert keys(strings_text(), "keptLabels") == set(get_args(ChangeKind))


@pytest.mark.parametrize(
    ("block", "choices"),
    [
        ("styles", get_args(TitleStyle)),
        ("audioTargets", get_args(AudioFormat)),
        ("sources", get_args(SourceKind)),
        ("cleanupsTitle", get_args(SourceKind)),
    ],
)
def test_every_choice_has_its_words(block: str, choices: tuple[str, ...]) -> None:
    assert keys(strings_text(), block) == set(choices)


def test_the_tokens_define_the_banner_and_dialog_colors() -> None:
    tokens = (WEB_DIR / "styles" / "tokens.css").read_text(encoding="utf-8")
    defined = set(re.findall(r"(--[\w-]+)\s*:", tokens))
    assert set(T020_TOKENS) <= defined
