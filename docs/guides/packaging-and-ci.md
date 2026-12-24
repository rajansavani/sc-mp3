# Packaging and CI

`packaging/` builds the Windows and Mac apps with PyInstaller. `.github/workflows/` tests, builds and releases them. On Linux people install the package with uv, so there's nothing to build.

Open `packaging/build.py` first for the app, or `.github/workflows/release.yml` for a release.

## How a build goes

`uv run python packaging/build.py` builds for the computer it runs on, and stops at the first step that fails:

1. `fetch_binaries.py` downloads the ffmpeg pinned in `binaries.lock` and checks its SHA-256.
2. PyInstaller runs `scmp3.spec`.
3. `bundle_check.py` looks for the builder's own paths in every file, and `bundle_licenses.py` copies each package's license.
4. The app starts once with `--version`, and the zip and its checksum go into `dist/`.

## The workflows

| Workflow | When | What it does |
|---|---|---|
| `ci.yml` | each push and pull request | ruff and the tests on Ubuntu, Windows and an Intel Mac, and the README's Linux install |
| `release.yml` | a `v1.2.3` tag, or by hand | builds the three apps, saves real tracks with each, and for a tag drafts the release |
| `engine-bump.yml` | daily | opens a pull request when yt-dlp has a new version that passes the tests |
| `canary.yml` | nightly | saves real links, and opens an issue when that fails |
| `ffmpeg.yml` | an `ffmpeg-9.0.2-1` tag, or by hand | builds our own small ffmpeg, and for a tag drafts it as a pre-release |

## The usual changes

- To add a dependency, run `uv add <name>` and give it a row in `THIRD_PARTY_NOTICES.md`. If its wheel has no license file, the build stops until there's one in `packaging/licenses/<name>/`.
- A file the app reads goes inside `src/scmp3/`, and is read with `importlib.resources`. The spec takes everything there.
- For a new ffmpeg codec or filter, change `packaging/ffmpeg/build.sh` and release a new `ffmpeg-*` tag. Then pin its zips in `binaries.lock`, and its release and sources in `release.yml`.
- To release, set the version in `pyproject.toml` and run `uv lock`. Try it with `gh workflow run release.yml --ref <branch>`, which drafts nothing. Then push the tag, and publish the draft by hand.

## Traps

- The Windows app has no console, so what it prints is lost unless it's piped. Its log is `logs/sc-mp3.log` under `SCMP3_HOME`, and "The window shows the UI" there means it started.
- Windows marks files unzipped from a browser download, and .NET then won't load pythonnet. `sc-mp3.exe.config` beside the exe allows it. A build you made yourself isn't marked, so it can't show this problem.
- Past 250 characters in a file's path, curl_cffi's DLL fails without a word. `frozen.py` checks the folder at start.
- The ffmpeg on your PATH can do more than the app's, so a save can work for you and fail in the app. `fetch_binaries.py` puts the app's in `packaging/bin/`, and your checkout then uses that one.
- The bundle id in `scmp3.spec` stays as it is. The Keychain knows the Mac app by it.
- On a Mac, uv's Python has to sit outside your home folder, or its path ends up in the app. The README says how.
- GitHub often has no free Apple silicon Mac, and a job that never gets one fails the run. So CI uses an Intel Mac.
- CI doesn't run on a pull request that GitHub Actions opened, so the engine bump runs the tests itself.
- A step that runs out of time fails, but a job that does is cancelled, and skips the steps that report. Give slow steps their own `timeout-minutes`.
- Pin actions by commit in the workflows that release something, `release.yml` and `ffmpeg.yml`.
- An ffmpeg release stays a pre-release. The app's update check and the README both follow the repo's latest release.

## Testing

`uv run pytest tests/unit/test_build.py` tests the build without running PyInstaller, and most scripts in `packaging/` have a test file like it. `check_window.py` opens windows and uses the clipboard, so leave it to GitHub's runners. What only a person can check, such as Spotify itself, is in `docs/qa-checklist.md`.
