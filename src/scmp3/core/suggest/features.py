"""Step 5 of the suggestion engine: featured artists, in brackets or after "ft." in the title."""

import re

from scmp3.core.suggest.artist_lists import all_in_lists
from scmp3.core.suggest.credit_names import feature_names
from scmp3.core.suggest.draft import Context, Draft, Group, has_words, names_pattern
from scmp3.core.suggest.known_names import is_known_anywhere
from scmp3.core.suggest.name_splits import credit_parts, split_around
from scmp3.core.suggest.names import any_same_artist, dedupe, name_key
from scmp3.core.suggest.words import Wordlists, pattern

# "Take the W" is about winning.
_IS_THE_W = re.compile(r"\b(?:the|a|big)\s+$", re.IGNORECASE)
# "w" is a word of its own in Polish, "in", so a title with these letters keeps it.
_POLISH = re.compile("[\u0105\u0107\u0119\u0142\u0144\u015b\u017a\u017c]", re.IGNORECASE)
# A longer name after a bare "w" is more likely the rest of a sentence.
_MOST_WORDS_AFTER_W = 3


def claim_bracket_features(draft: Draft, context: Context) -> None:
    """Step 5 in brackets: "(feat. Lou V)", "[ft. A & B]", "(with Lou V)" and "(w/ Lou V)"."""
    _claim_feature_groups(draft, context, draft.groups())


def claim_nested_features(draft: Draft, context: Context) -> None:
    """Step 5 in brackets with brackets inside, once the inner ones are claimed.

    "(feat. Lou V (UK))" features "Lou V (UK)". An inner version or producer credit keeps its
    own claim, as in "(feat. Lou V (prod. Hazy))".
    """
    _claim_feature_groups(draft, context, [*draft.groups(), *draft.nested_groups()])


def _claim_feature_groups(draft: Draft, context: Context, groups: list[Group]) -> None:
    """Claim each group that starts with a feature keyword."""
    words = context.words
    keyword = pattern(rf"^\s*{words.feature}\s*:?\s*(?P<names>.*\S)")
    bracket_keyword = pattern(rf"^\s*{words.feature_bracketed}\s*(?P<names>.*\S)")
    for group in groups:
        match = keyword.search(group.inner) or bracket_keyword.search(group.inner)
        if match is None:
            continue
        names = _feature_names(match["names"], context)
        # "(With You)" and "(with Strings)" are part of the title.
        if not names or name_key(names[0]) in words.not_names:
            continue
        draft.claim_credit("extract_feature", group, names=tuple(names))


def claim_inline_features(draft: Draft, context: Context) -> None:
    """Step 5 outside brackets: "ft. Drake" up to a dash, a bracket, a producer or the end."""
    words = context.words
    regex = pattern(rf"{words.feature}\s*:?\s*{names_pattern(_names_stop(words))}")
    for start, end, names_text in draft.inline_matches(regex):
        names = _feature_names(names_text, context)
        if names:
            measure = (
                draft.text[start : start + 3].casefold().startswith("ft")
                and _may_be_a_measure(draft.text[:start], words)
                and not any(is_known_anywhere(name, context) for name in names)
            )
            # "Little Mix" ends like a version, but the lists know it.
            known = all(is_known_anywhere(name, context) for name in names)
            sure = not measure and (known or _looks_like_names(names_text, words))
            # The star of "ft. lou v* (prod. hazy)" belongs to the credit.
            while draft.text[end : end + 1] == "*" and draft.is_free(end, end + 1):
                end += 1
            draft.claim("extract_feature", start, end, enabled=sure, names=tuple(names))


def claim_short_features(draft: Draft, context: Context) -> None:
    """Step 5 for "w": "Song w Lou V" and "Song w/ Lou V", but not "chillin w the gang"."""
    words = context.words
    stop = rf"(?:{_names_stop(words)}|{words.feature}|{words.feature_short})"
    regex = pattern(rf"{words.feature_short}\s*{names_pattern(stop)}")
    version = pattern(rf"^{words.after_names}")
    for start, end, names_text in draft.inline_matches(regex):
        names = _feature_names(names_text, context)
        first_word = name_key(names_text).split()[0].strip(".,!?")
        # "Song w/ slowed" has a version after it, and no name.
        if version.search(names_text) or _IS_THE_W.search(draft.text[:start]):
            continue
        if names and first_word not in words.not_names_after_short:
            short = all(len(name.split()) <= _MOST_WORDS_AFTER_W for name in names)
            sure = short and not _POLISH.search(f"{context.source.title} {context.uploader}")
            draft.claim("extract_feature", start, end, enabled=sure, names=tuple(names))


def _names_stop(words: Wordlists) -> str:
    """What ends a list of names outside brackets: a producer credit or a word like "slowed"."""
    return rf"(?:{words.producer}|{words.after_names})"


def _looks_like_names(text: str, words: Wordlists) -> bool:
    """Whether text after an unbracketed "ft" reads as names, so the feature is sure.

    "ft nobody lmfao" and "ft me sigilkore song" are jokes, and "ft Lou V Sigilkore edit" ends in
    a version that may hold part of the credit, so those are only offered. So is "ft Lou V type
    beat", which is in her style.
    """
    key = name_key(text)
    if any(key == word or key.startswith(f"{word} ") for word in words.joke_starts):
        return False
    return not pattern(rf"{words.made_by}\W*$|\btype\s*beat\b").search(text)


def _may_be_a_measure(before: str, words: Wordlists) -> bool:
    """Whether "ft" after this text may mean feet or Fort, as in "Six Ft" or "in Ft. Lauderdale".

    A small number counts, but not a year like "2024" or a part number like "Pt. 2".
    """
    if pattern(rf"{words.part_words}\s*[0-9]+\s*$").search(before):
        return False
    return bool(pattern(rf"(?:(?<!\S)[0-9]{{1,2}}|{words.uncertain_after})\s*$").search(before))


def _feature_names(text: str, context: Context) -> list[str]:
    """Split featured names, keeping a publisher artist like "Chase & Status" whole."""
    # Nothing without a letter or digit is a name, such as the "/" of "w/" or a lone ".".
    names = [name for name in feature_names(text, context) if has_words(name)]
    return dedupe(piece for name in names for piece in _around_listed(name, context))


def _around_listed(name: str, context: Context) -> list[str]:
    """A featured credit split around the names the publisher lists, as a main credit is.

    So "Kaia vs. Lou V", listing "Kaia, Lou V", features Kaia and Lou V. A listed name stays whole.
    So does a credit with no listed name in it, unless a name like "Rival, Cadmium, Harley Bird"
    lists every part of it.
    """
    publisher = context.publisher
    if any_same_artist([name], publisher):
        return [name]
    pieces = split_around(name, publisher, context.words)
    if not any(is_listed for _piece, is_listed in pieces):
        parts = credit_parts(name, context.words, publisher)
        # The comma-list rule for main credits, so "Rival vs. Harley Bird" features both.
        if all_in_lists(parts, list(publisher), publisher):
            return parts
    return [piece for piece, _listed in pieces]
