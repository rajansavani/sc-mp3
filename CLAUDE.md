# CLAUDE.md

sc-mp3 is a desktop app for Windows, macOS and Linux. You paste a SoundCloud or YouTube link, check the title, artist and cover, and save a tagged MP3 for Spotify Local Files. It's Python 3.13 with a pywebview window. The UI is Preact with no build step.

## Read your area's guide first

Each guide says which file to open first, how things flow through the area, how to add the usual thing, and what has gone wrong before.

| Area | Guide in `docs/guides/` | Code |
|---|---|---|
| Titles, artists and features | `titles.md` | `src/scmp3/core/suggest/` |
| Links, downloads, conversion, tags, covers and file names | `sources-and-downloads.md` | the rest of `src/scmp3/core/` |
| The queue, the window, sign-in, settings and updates | `app.md` | `src/scmp3/app/` |
| What's on screen | `ui.md` | `src/scmp3/web/` |
| The Windows and Mac builds, workflows and releases | `packaging-and-ci.md` | `packaging/`, `.github/` |
| Tests and their fakes | `testing.md` | `tests/` |

The command line is `src/scmp3/cli*.py`, with one row per command in `cli.py`. `spikes/` has early experiments with what they found, and `legacy/` the script this app replaced. Nothing imports either.

## Commands

```
uv sync --locked                            # once per checkout
uv run scmp3 --dev-ui                       # the UI in your browser, with sample data
uv run scmp3                                # the app
uv run scmp3 get --yes --out <folder> <link>
uv run pytest tests/unit/test_library.py    # one test file
uv run ruff check                           # all the checks: this and the next two
uv run ruff format --check
uv run pytest
```

Before you run the app or `scmp3 get`, set `SCMP3_HOME` to a temp folder. Settings, the queue, the history, logs and songs go there instead of your own folders. For the app, also set `PYTHON_KEYRING_BACKEND` to `keyring.backends.fail.Keyring`, or it uses your real SoundCloud sign-in, which `SCMP3_HOME` doesn't move. The command line never signs in.

Saving a track needs ffmpeg on your PATH. On Windows and macOS, `uv run python packaging/fetch_binaries.py` gets the one the app ships.

## What everyone needs to know

- `core/` never imports from `app/` or the UI. The command line and the app both run it.
- Get yt-dlp from `engine.load_yt_dlp()`, never with an import at the top of a file. ruff checks this.
- Python sends the UI codes, and the words are in `web/strings/`. The command line's are in `cli_output.py`.
- Never log a token, and keep full paths out of errors and out of logs above DEBUG.
- Settings and queues saved by older versions have to load. A new field in a model needs a default.
- Everything runs on three systems, and CI tests all three.
- The repo is public. Keep out personal data and paths with a user name, and make up the names in tests, like Kaia and Lou V.
- Comments that cite TECH_SPEC, PLAN, RESEARCH or a T-number point to planning notes that aren't in the repo. They're in `docs/planning/`, where that folder exists. git ignores it, so never commit it.
- Work on a branch, and leave `main` alone. A commit's subject is one plain line on what changed, such as `Add the producer-credit rule`, with no ticket number.
- Touch only the files your task needs, and `pyproject.toml`, `uv.lock` or `tests/conftest.py` only when it says so.
- When the code contradicts your task or a decision in the planning notes, ask before you change course.

## Code style

- Write for the next reader: clear names, small functions that each do one thing, and early returns instead of deep nesting. No clever one-liners.
- Pass collaborators in, such as the yt-dlp factory, the HTTP opener and the clock, instead of reaching for globals. Keep global state to the job manager and the settings.
- A new source, cleanup rule, setting or panel should mean adding code in one place. Prefer tables and registries, like `wordlists.toml`, over long if/elif chains.
- Comments are short and frequent: one sentence, on the line or just above it, saying why or what isn't obvious. No comment blocks or banners.
- Docstrings are one line for most functions, and a few lines at most for a module.
- Use type hints everywhere, and dataclasses for data.
- Raise `ScmpError` with an error kind. Never swallow an exception silently.
- Delete dead code instead of commenting it out. A TODO names its ticket: `# TODO(T-061): Handle age-restricted videos.`
- Split a file when it grows past a few hundred lines.
- Give every module unit tests, named after the behavior they check.

## Writing

These rules cover UI text, error messages, the README, release notes, docs and commit messages.

- Be plain and specific: "Saved to Music/sc-mp3." rather than "Your track was successfully saved!"
- An error says what went wrong and what to do about it. Never "Oops" or a bare "Something went wrong".
- Use exact names and numbers: "AAC 160 kbps", "Go+", "Spotify Local Files".
- Keep sentences short, and address the reader as "you".
- Skip marketing words: seamless, effortless, powerful, robust, intuitive, elevate, unlock, supercharge, leverage, empower, cutting-edge, game-changer, journey, dive in, delve, harness, streamline, comprehensive.
- Skip filler: "simply", "just", "easily", "it's worth noting", "whether you're X or Y", "not just X but Y", "say goodbye to".
- Buttons and headings use sentence case: "Save to library".
- In the UI, no emoji, exclamation marks or em dashes. Use a period or a comma.
- Keep formatting light. Don't bold the start of every line, put headings on two-line sections, or group things in threes for rhythm.
