"""Text around a title that isn't part of it: side comments in asterisks, track numbers, file
endings, and what's typed after the credits. Each is a promo change of its own."""

import re

from scmp3.core.suggest.draft import VERSION, ClaimKind, Context, Draft, has_words
from scmp3.core.suggest.words import pattern

# "*ty 4 6k*" or "**NEW**". One asterisk alone, as in "STRANDED *" or "sh*t", isn't a comment.
_SIDE_COMMENT = re.compile(r"(?<![\w*])\*+(?=[^\s*])[^*]*[^\s*]\s?\*+")
# Letters or digits side by side, which a face such as "*\uff9f+.*" doesn't have.
_WORD = re.compile(r"[^\W_]{2}")
# "5. Google", "01. Song" or "01 Song". "7 rings" and "50 Cent" have no dot and no leading zero.
_TRACK_NUMBER = re.compile(r"^\s*(?:\d{1,2}\.\s+|0\d\s*[-.)]?\s+)(?=\S)")
# "NEW 2025", and a hashtag with a number first, as in "#1c".
_NEW_YEAR = re.compile(r"(?<!\S)new\s+20\d\d\s*$", re.IGNORECASE)
_NUMBER_TAG = re.compile(r"(?<!\S)#\d+[^\W\d_]\w*\s*$")
_PLAIN_NUMBER_TAG = re.compile(r"(?<!\S)#\d+\s*$")
# "Song dj lantern x hazy exclusive" says who had the song first.
_DJ_EXCLUSIVE = re.compile(r"(?<!\S)dj\s?\w+(?:\s+x\s+\w+)?\s+exclusive\W*$", re.IGNORECASE)
# A handle at the end, as in "Song @kaia", but not in "Live @ Berlin" or "Mix by @kaia".
_HANDLE = re.compile(r"(?<!\S)(?<!\bby )(?<!\bw/ )(?<!\bx )(?<!& )@[\w.]+\s*$", re.IGNORECASE)
# Letters mixed with a digit, a dot or an underscore, or in capitals, are an account's name.
_ACCOUNT_HANDLE = re.compile(r"@(?:\w*[\d_.]\w*|[A-Z]{3,})")
_BRACKET_HANDLE = re.compile(r"\s*(?:ig|insta|instagram)?\s*:?\s*@[\w.-]+\s*", re.IGNORECASE)
_WEBSITE = re.compile(
    r"\s*(?:https?://)?[\w-]+(?:\.[\w-]+)*\.(?:com|net|org|co|fm|io|ru|cc|me|to)(?:/\S*)?\s*",
    re.IGNORECASE,
)
# A copy's number before a file ending, as in "song-1.mp3".
_COPY_NUMBER = r"(?:\s?-\d|\s?\(\d\))?"


def claim_track_number(draft: Draft, context: Context) -> None:
    """The track number a title starts with, as in "5. Google"."""
    match = _TRACK_NUMBER.search(draft.masked())
    if match and has_words(draft.text[match.end() :]):
        draft.claim("remove_promo", match.start(), match.end())


def claim_file_ending(draft: Draft, context: Context) -> None:
    """The end of a file's name, as in "Song.mp3" or "Song-1.mp3"."""
    regex = pattern(rf"{_COPY_NUMBER}{context.words.file_endings}\s*$")
    match = regex.search(draft.masked())
    if match and has_words(draft.text[: match.start()]):
        _claim_match(draft, match)


def claim_bracket_handle(draft: Draft, context: Context) -> None:
    """A handle or a website in brackets, as in "Song (@kaia)", "Song [lantern.com]" or the
    account name "Kaia (@kaiamusic)"."""
    for group in draft.groups():
        named = _BRACKET_HANDLE.fullmatch(group.inner) or _WEBSITE.fullmatch(group.inner)
        if named and has_words(draft.text[: group.start]):
            draft.claim("remove_promo", group.start, group.end)


def claim_side_comments(draft: Draft, context: Context) -> None:
    """Comments in asterisks, as in "Song *ty 4 6k*". One with a keep word is the version, and
    "*prod by hazy*" is a producer credit."""
    keep = pattern(context.words.keep)
    producer = pattern(rf"^\*+\s*{context.words.producer}")
    credit = pattern(rf"^\s*(?:-\s|{context.words.producer}|{context.words.feature})")
    masked = draft.masked()
    for match in _SIDE_COMMENT.finditer(masked):
        if not _WORD.search(match.group()):
            continue
        kind: ClaimKind = VERSION if keep.search(match.group()) else "remove_promo"
        if producer.search(match.group()):
            kind = "remove_producer"
        # A title that's all in asterisks is the title.
        before, after = draft.text[: match.start()], draft.text[match.end() :]
        if not has_words(before + after):
            continue
        # "I *really* like you" stresses a word of the title, with words right beside it.
        stressed = before.rstrip()[-1:].isalnum() and after.lstrip()[:1].isalnum()
        outside = not stressed or credit.search(after)
        if outside or kind != "remove_promo":
            draft.claim(kind, match.start(), match.end())
        else:
            draft.claim(kind, match.start(), match.end(), enabled=False)


def claim_after_credits(draft: Draft, context: Context) -> None:
    """What ends a title after its credits, as in "Song (prod. Hazy) leak" or "... #34"."""
    words = context.words
    alone = pattern(rf"(?<!\S){words.promo_alone}\s*$")
    after_credit = pattern(rf"(?<!\S){words.promo_after_credit}\s*$")
    while True:
        masked = draft.masked()
        sure = (_NEW_YEAR, _NUMBER_TAG, _DJ_EXCLUSIVE, alone)
        match = next((found for regex in sure if (found := regex.search(masked))), None)
        if match is None and _follows_credit(draft, masked):
            match = after_credit.search(masked) or _PLAIN_NUMBER_TAG.search(masked)
        if match is None or not has_words(masked[: match.start()]):
            return
        if not _claim_match(draft, match):
            return


def claim_handle(draft: Draft, context: Context) -> None:
    """A handle at the end, once the features have taken theirs, as in "Song @kaia"."""
    while match := _HANDLE.search(masked := draft.masked()):
        if not has_words(masked[: match.start()]):
            return
        # "Meet me @midnight" is a title, so a plain word needs a credit or a bracket before it.
        sure = _ACCOUNT_HANDLE.search(match.group()) or not _follows_a_word(draft, match.start())
        end = match.start() + len(match.group().rstrip())
        if not draft.claim("remove_promo", match.start(), end, enabled=bool(sure)):
            return


def _follows_a_word(draft: Draft, start: int) -> bool:
    """Whether the title's own words come right before `start`, rather than a claim or a bracket."""
    return has_words(draft.masked()[:start].rstrip()[-1:]) and not any(
        claim.end == len(draft.text[:start].rstrip()) for claim in draft.claims
    )


def _claim_match(draft: Draft, match: re.Match[str]) -> bool:
    """Claim what a pattern found in the masked text, without the claims blanked out after it."""
    return draft.claim("remove_promo", match.start(), match.start() + len(match.group().rstrip()))


def _follows_credit(draft: Draft, masked: str) -> bool:
    """Whether the title's last word comes right after a credit in it."""
    last_word = masked.rstrip().rfind(" ") + 1
    before = draft.text[:last_word].rstrip()
    credits = ("remove_producer", "extract_feature")
    return any(claim.kind in credits and claim.end == len(before) for claim in draft.claims)
