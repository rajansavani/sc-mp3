"""Static checks of the Engine and updates section: every code Python sends has its words."""

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import get_args

import pytest

from scmp3.app.components_view import EngineSource
from scmp3.app.main import WEB_DIR
from scmp3.core.errors import ErrorKind
from scmp3.core.models import EngineChannel, Settings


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
keys = js_blocks.keys

STRINGS = WEB_DIR / "strings" / "settings.js"
FIELDS = WEB_DIR / "components" / "settings" / "fields.js"

# The kinds an update check, an engine update or a YouTube support install can end with.
DOWNLOAD_ERRORS = {
    ErrorKind.offline,
    ErrorKind.rate_limited,
    ErrorKind.service_down,
    ErrorKind.unavailable,
    ErrorKind.bad_download,
    ErrorKind.disk,
}


def strings_text() -> str:
    return STRINGS.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "codes"),
    [("sources", get_args(EngineSource)), ("channels", get_args(EngineChannel))],
)
def test_every_engine_source_and_channel_has_its_words(name: str, codes: tuple[str, ...]) -> None:
    assert keys(strings_text(), "engine", name) == set(codes)


def test_every_error_a_download_can_end_with_has_its_words() -> None:
    errors = keys(strings_text(), "engine", "downloadErrors")
    assert errors == {kind.value for kind in DOWNLOAD_ERRORS}


def test_the_channel_choice_offers_every_channel_with_a_label() -> None:
    assert keys(strings_text(), "choices", "engine_channel") == set(get_args(EngineChannel))
    fields = FIELDS.read_text(encoding="utf-8")
    choices = re.search(r"engine_channel: \[([^\]]*)\]", fields)
    assert choices, "fields.js has no engine_channel choices"
    assert re.findall(r'"(\w+)"', choices.group(1)) == list(get_args(EngineChannel))


@pytest.mark.parametrize("setting", ["check_app_updates", "check_engine_updates"])
def test_each_update_switch_has_a_label_and_a_hint(setting: str) -> None:
    switches = block(strings_text(), "switches")
    assert setting in Settings().to_dict()
    assert re.search(rf"{setting}: \{{\s*label: \"[^\"]+\",\s*hint: \"[^\"]+\"", switches)
