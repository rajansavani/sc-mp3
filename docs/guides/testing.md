# Tests

`tests/unit/` never goes online. `tests/network/` saves real links, and runs only when you ask for it.

Open the test file of the module you're changing first, since its top shows which fakes the area uses. The job manager, the pipeline and the title rules are each tested as a whole, in `test_jobs*.py`, `test_pipeline_*.py` and `test_suggest_*.py`, so not all of their modules have a file.

## Running them

| What | Command |
|---|---|
| One file, often in a second or two | `uv run pytest tests/unit/test_library.py` |
| One area | `uv run pytest tests/unit -k "jobs or bridge"` |
| Everything, in about 2.5 minutes | `uv run pytest` |
| Real links | `uv run --extra deno pytest -m network` |

Words after `-k` need `and`, `or` or `not` between them.

## What every test gets

`tests/conftest.py` gives each test:

- An empty folder as `SCMP3_HOME`, so settings, logs and songs never reach your own. A test marked `real_app_folders` runs without it, to check the paths themselves.
- A keyring in memory. Programs the test starts get one that refuses every call.

It also makes `tiny_mp3` and `tiny_m4a`, each a second of silence, for the tests that ask. The whole run shares them, so copy one before you change it.

## The fakes

| In `tests/fixtures/` | What it's for |
|---|---|
| `job_fakes.py`, `set_job_fakes.py` | The app's steps, pools and timers. Nothing runs until the test says so, as in `jobs.pools.run("resolve")` |
| `pipeline_fakes.py`, `set_fakes.py`, `youtube_fakes.py` | A yt-dlp that replays recorded answers, and copies sample audio as its downloads |
| `signin_fakes.py` | Made-up tokens, keyrings, and SoundCloud's answers to a sign-in |
| `local_files.py` | Files you already have, with tags in them |
| `js_blocks.py` | Reads the UI's JavaScript objects, to compare them with Python |
| `ui_*.py` | Runs the real UI in a hidden window, on Windows only |

pytest runs in importlib mode, so a test can't import these by name. Copy a loader, such as `load_job_fakes` in `test_jobs.py`.

## Adding a test

- Name it after the behavior, as in `test_a_download_without_ffmpeg_fails_before_anything_is_fetched`.
- A title needs no code, only a case in `tests/data/titles.toml`.
- To record a new answer, run `uv run python tests/fixtures/record.py NAME=URL` once. It leaves out tokens and signed links. `record_youtube.py` does the same for YouTube, and needs Deno.
- Some tests compare Python with the UI. A new error kind, setting, cleanup or bridge call fails them until its words and its mock are there.

## Traps

- The audio tests make their samples with a full ffmpeg on your PATH, and skip without one. Read the count of skipped tests before you trust a pass. The app's own small ffmpeg can't make them.
- Pass in the clock, the sleep, the opener or the platform's name, so a test never waits, and can check the other systems from yours.
- Check the order things happen in, not how long they take. GitHub's computers are several times slower than yours.
- Windows paths are equal ignoring case. Compare them as text when the case matters.
- git checks out text files with LF, so a test for Windows line endings builds its text in code.
- pywebview starts once per process, so a test with a window runs in a child process.
