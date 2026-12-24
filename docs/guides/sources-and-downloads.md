# Sources, downloads and saving

`src/scmp3/core/` takes a pasted link to a tagged file in the library. The app and `scmp3 get` run the same code. Titles have a guide of their own, `titles.md`.

Open `pipeline/__init__.py` first. The three stages below are its functions, and each has a module beside it.

## How a link flows through

1. `inputs.py` splits the pasted text, and `urls.py` gives each link a kind, such as `soundcloud_track`, and its normalized form. Neither uses the network.
2. `prepare` (`resolving.py`) looks the kind up in `RESOLVERS`. The source's module asks yt-dlp about the track, SoundCloud's makes one api-v2 call besides, and the answers become a `SourceInfo`. Then come the check for an earlier save and the suggested tags.
3. `fetch` (`downloading.py`) picks a format, downloads `source.*` into the job's staging folder, and converts it to `audio.mp3` or `audio.m4a`.
4. `finalize` (`saving.py`) writes the tags and cover, checks the length, moves the file into the library in one step and adds it to the history.

A set is listed by `prepare_set`, and each of its tracks goes through the same stages (`saving_sets.py`). For a file you already have, `prepare` reads it and `retag` writes into it (`retagging.py`).

## Where to change what

| What | Where |
|---|---|
| Fields, formats and sets | `sources/soundcloud*.py`, `sources/youtube*.py`, `sources/localfile.py` |
| yt-dlp's options, and API calls through it | `engine.py` |
| The ffmpeg commands, and which one runs | `convert.py`, `conversion_choice.py` |
| File names, folders and taken names | `library.py`, `filenames.py`, and `placing.py` for the move |
| Tags and covers | `tagger.py`, `tag_mp3.py`, `tag_m4a.py`, `cover_sources.py`, `artwork.py` |

## Adding a source

1. Add its name to `SourceKind` (`models/sources.py`), and a module in `sources/` with a `resolve_track(url, ydl, token)` like the others.
2. In `urls.py`, add a `LinkKind`, a handler and the hosts in `_LINK_HOSTS`.
3. In `pipeline/`, add rows to `RESOLVERS` (`resolving.py`), `SOURCES` and `LINK_SOURCES` (`sources.py`).
4. Name it in `cli_get.py` (`SOURCE_NAMES`), `web/strings/main.js` (`sources`, `cleanupsTitle`, `coverFrom`) and `web/components/job-view.js` (`LINK_HOSTS`).
5. If it minds quick requests, space them in `RESOLVE_SPACING` (`app/job_flow.py`) and `DOWNLOAD_SPACING` (`app/job_downloads.py`).

## Adding an error

1. Add an `ErrorKind`, or an `ErrorReason` when a kind fits but its advice doesn't, in `errors.py`. `MESSAGE_CASES` in `sources/ytdlp_errors.py` maps yt-dlp's words to them.
2. Write its words in `cli_output.py` and `web/strings/errors.js`, and pick its buttons in `ERROR_KINDS` (`web/components/job-view.js`). Tests fail until a kind has all of these.
3. If it should retry by itself, give it waits in `AUTO_RETRY_WAITS` (`app/job_book.py`).

## Traps

- Never resume a broken download by running yt-dlp again on its fragments. It repeats the stream's first part, then skips some audio. `reconnect.py` has yt-dlp try again within one run, and `download()` deletes every `source.*` file first.
- yt-dlp can be imported once per process, and the app may load a newer copy than it shipped with. Import it inside functions, through `engine.load_yt_dlp()`.
- Read `info["artists"]`, never `info["artist"]`, where yt-dlp swaps the commas for full-width ones.
- We pick the `format_id`, not yt-dlp. Never take one with `_preview`, a 30-second clip. Each SoundCloud format yt-dlp lists costs a request, out of about 600 in 10 minutes.
- yt-dlp gets the SoundCloud sign-in as a login, through `make_ydl(token)`. Never set an Authorization header on it, which breaks extraction. The one its login makes is shared by every `YoutubeDL` in the process, so only `auth.py` sets and clears it.
- YouTube needs Deno, whose path is always passed in. For a rental film, YouTube hands over the trailer, so a video id that isn't the one asked for is refused.
- After an error or a cancel, yt-dlp keeps its files open until its objects are collected, and Windows won't delete an open file. `release_files` in `ytdlp_errors.py` lets go of them.
- The ffmpeg we ship can do only what the app asks of it. A new codec or filter works with yours and fails in the app, until `packaging/ffmpeg/build.sh` has it too.
- `plan_destination` never looks at the disk, since the UI's previews call it. `reuse_folders_by_case` and `resolve_collision` do, at save time.
- `tagger.write` replaces every tag. A re-tag uses `tagger.update`, so lyrics and the like stay.
- In the person's own folders, make temp files with `paths.create_temp_file`. `tempfile.mkstemp` hangs on Windows when a folder refuses new files.

## Testing

The tests replay recorded answers, and are named after the modules: `test_soundcloud_resolve.py`, `test_download.py`, `test_pipeline_saving.py`. `testing.md` says how to record an answer, and how to test with real links.
