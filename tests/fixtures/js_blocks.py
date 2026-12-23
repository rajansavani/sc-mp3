"""Reads the object literals in the UI's JavaScript, so tests can check their keys and values.

Comments and the insides of strings are blanked before reading, so their braces, commas and
colons don't count. Regex literals aren't known, so a `//` in one reads as a comment, and a
template literal inside another one's `${}` isn't handled either.
"""

import re

# Comments and string literals, whose insides are blanked before the code is read.
NOT_CODE = re.compile(
    r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`""",
    re.DOTALL,
)
# How each bracket changes the depth.
DEPTH = {"{": 1, "[": 1, "(": 1, "}": -1, "]": -1, ")": -1}
# The start of a `key: value` entry. Spreads, methods and shorthand entries have none.
KEY = re.compile(r"(\w+)\s*:")


def block(text: str, *names: str) -> str:
    """The inside of the object literal that `names` lead to, without its braces.

    The first name is the first `name: {` or `name = {` in the text. Each name after it is an
    entry of the object before, so `block(text, "errors", "disk")` is errors.disk.
    """
    start, end = _object(masked(text), names)
    return text[start:end]


def entries(text: str, *names: str) -> dict[str, str]:
    """The entries one level inside the object literal that `names` lead to, as key and value."""
    code = masked(text)
    start, end = _object(code, names)
    spans = _entries(code, start, end)
    return {key: text[value_start:value_end] for key, (value_start, value_end) in spans.items()}


def keys(text: str, *names: str) -> set[str]:
    """The keys one level inside the object literal that `names` lead to."""
    return set(entries(text, *names))


def masked(text: str) -> str:
    """The text with comments and the insides of strings blanked, so every position stays put."""
    return NOT_CODE.sub(_blank, text)


def _blank(token: re.Match[str]) -> str:
    """A comment as spaces, or a string as its quotes around spaces."""
    text = token.group()
    if text.startswith("/"):
        return " " * len(text)
    return text[0] + " " * (len(text) - 2) + text[-1]


def _object(code: str, names: tuple[str, ...]) -> tuple[int, int]:
    """Where the inside of the object literal that `names` lead to starts and ends."""
    first, *inner = names
    header = re.search(rf"(?<![\w$.]){re.escape(first)}\s*[:=]\s*\{{", code)
    assert header, f"no {first} block"
    start = header.end()
    end = _closing(code, start)
    for name in inner:
        value = _entries(code, start, end).get(name)
        assert value and code[value[0]] == "{", f"no {name} block in {'.'.join(names)}"
        start = value[0] + 1
        end = _closing(code, start)
    return start, end


def _closing(code: str, start: int) -> int:
    """Where the bracket that closes the one just before `start` is."""
    depth = 1
    for index in range(start, len(code)):
        depth += DEPTH.get(code[index], 0)
        if depth == 0:
            return index
    raise AssertionError(f"the block at {start} isn't closed")


def _entries(code: str, start: int, end: int) -> dict[str, tuple[int, int]]:
    """Each `key: value` entry from `start` to `end`, with where its value starts and ends."""
    found = {}
    for piece_start, piece_end in _pieces(code, start, end):
        key_start, key_end = _trimmed(code, piece_start, piece_end)
        key = KEY.match(code, key_start, key_end)
        if key is not None:
            found[key.group(1)] = _trimmed(code, key.end(), key_end)
    return found


def _pieces(code: str, start: int, end: int) -> list[tuple[int, int]]:
    """Where each piece between the commas at the top level, from `start` to `end`, is."""
    pieces = []
    depth = 0
    piece_start = start
    for index in range(start, end):
        depth += DEPTH.get(code[index], 0)
        if code[index] == "," and depth == 0:
            pieces.append((piece_start, index))
            piece_start = index + 1
    pieces.append((piece_start, end))
    return pieces


def _trimmed(code: str, start: int, end: int) -> tuple[int, int]:
    """The span without the blanks at either end, which include blanked comments."""
    piece = code[start:end]
    return start + len(piece) - len(piece.lstrip()), start + len(piece.rstrip())
