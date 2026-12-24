# Titles, artists and features

`src/scmp3/core/suggest/` turns a raw title, the uploader's name and the listed artists into suggested tags. It's pure functions with no network, so you can try any title in a test.

Open `steps.py` first. It lists every rule in the order they run. Then read `suggestion.py`, which runs them.

## How a title flows through

1. `suggest(source, settings)` makes a `Draft` (`draft.py`) for the uploader's name, for each listed artist and for the title, and runs each one's steps.
2. A step never edits text. It claims a region, as in `draft.claim("remove_promo", start, end)`. The first claim on a region wins, and later steps see the text without it in `draft.masked()`.
3. Each claim becomes a `Change`, one switch in the editor. A claim made with `enabled=False` is only offered, so its switch starts off.
4. `assembly.py` puts the title and the version back together without the claims that are on. `artist_lists.py` picks the main and featured artists.
5. `render()` in `render.py` fills in the title style and what the person typed. `album_title.py` names a single's album, by running the same steps over the title.

Flipping a switch calls `apply_changes`, which runs all of this again from the source. So does a settings change, for every job in review.

## Where to change what

| What | Where |
|---|---|
| Promo, producer, version, genre and label words, known artists | `wordlists.toml`, read by `words.py` |
| "Artist - Title" and "Title - Artist" | `title_order.py`, `artists.py`, `artist_end.py`, and `leading_artist.py` for a title with no dash |
| Features | `features.py` |
| Producers | "prod." in `rules.py`, brackets with only names in `bare_producers.py`, listed artists who produced in `producers.py` |
| Splitting "a, b & c" into names | `credit_names.py`, `name_splits.py` |
| Whether two names are one artist, and how it's spelled | `names.py`, `known_names.py` |
| Side comments, track numbers, handles, file endings | `extras.py` |
| Emoji, and symbols around a name | `emoji.py`, `decorations.py` |
| Channels, labels and fan accounts | `uploaders.py`, `youtube.py` |
| The words on a switch | `labels.py`, and `keptLabels` in `web/strings/main.js` for when it's off |

## Adding a rule

1. If it's only a word, add it to `wordlists.toml`. A new list there also needs a field and a line in `words.py`.
2. Otherwise write `claim_something(draft, context)` in the module it fits, and put it in `steps.py` before the rules it should win over.
3. A new kind of change needs its name in `ChangeKind` (`core/models/tags.py`), and its words in both places in the table's last row.
4. Add cases to `tests/data/titles.toml`, where the rule applies and where it mustn't. The top of that file explains the format.

## Traps

- SoundCloud fills in the publisher artist with the account's own name. A listed artist who is the uploader proves nothing about who made the song.
- SoundCloud's artist field is free text, so a list in it is split. A name from YouTube Music or a file's tag is taken whole.
- A wrong cut is worse than a missed one. When a rule is often wrong, only offer it.
- With every switch off, the original title has to come back. The corpus test checks this for each case.
- `queue.json` keeps the switches a person flipped by the change's id, which is its kind and text. Renaming a kind loses them.
- Match whole words, with `alternation` and `phrase_pattern` from `words.py`. A plain "ft" also matches inside "Left".
- Look for dashes with `spaced_dashes`. One inside brackets is part of a face, as in "(˵ •̀ ᴗ - ˵ )".
- "Simon and Garfunkel" is one act. Split on "and" or "n" only beside a known name. The same goes for "&", except after "feat.", where it always splits.
- A known artist whose name is an ordinary word, like "Future", also goes in the `ordinary` list, so it counts only in a credit.
- Emoji and symbols are part of the title. Only real emoji get a switch, by Unicode's own list in `emoji-data.txt`.
- `suggest` takes about 1 ms, and a paste can queue 2,000 tracks. Get regexes from `words.pattern`, which keeps them compiled.

## Testing

`uv run pytest tests/unit -k suggest` takes about 15 seconds, and `test_suggest_corpus.py` alone about 10. For one title, `suggest(SourceInfo("soundcloud", "", "", title, uploader), Settings())` shows the result and each change.
