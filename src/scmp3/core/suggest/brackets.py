"""The brackets the rules know, and where a text's brackets open and close.

It imports nothing from the engine, so every other module can use it.
"""

from dataclasses import dataclass

# Bracket pairs the rules look inside, with the full-width ones Japanese and Chinese titles use.
BRACKET_PAIRS = {
    "(": ")",
    "[": "]",
    "{": "}",
    "\u3010": "\u3011",
    "\uff08": "\uff09",
    "\uff3b": "\uff3d",
}
OPENERS = "".join(BRACKET_PAIRS)
CLOSERS = "".join(BRACKET_PAIRS.values())
BRACKETS = OPENERS + CLOSERS
# A bracket right after ":" or ";" is part of an emoticon like ":(" or ";-)", not a bracket.
NOT_EMOTICON = r"(?<![:;])(?<![:;]-)"


@dataclass(frozen=True)
class BracketScan:
    """Where a text's brackets are. The brackets of emoticons don't count."""

    pairs: tuple[tuple[int, int], ...]  # each matched pair as (opener, closer), in closing order
    open_at: tuple[int, ...]  # the openers left open, outermost first
    unmatched: tuple[int, ...]  # the closers with no opener for them


def scan_brackets(text: str) -> BracketScan:
    """Match each closer with the opener before it, innermost first."""
    pairs: list[tuple[int, int]] = []
    open_at: list[int] = []
    unmatched: list[int] = []
    for index, char in enumerate(text):
        if char not in BRACKETS or is_emoticon(text, index):
            continue
        if char in OPENERS:
            open_at.append(index)
        elif open_at and BRACKET_PAIRS[text[open_at[-1]]] == char:
            pairs.append((open_at.pop(), index))
        else:
            unmatched.append(index)
    return BracketScan(tuple(pairs), tuple(open_at), tuple(unmatched))


def is_emoticon(text: str, index: int) -> bool:
    """Whether the bracket at `index` ends an emoticon like ":(" or ";-)"."""
    return text.endswith((":", ";", ":-", ";-"), 0, index)
