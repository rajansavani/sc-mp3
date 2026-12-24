# The app: queue, bridge and window

`src/scmp3/app/` runs the queue, the window and every call the page makes. `core/` does the work. The page itself is in `ui.md`.

Open `jobs.py` first for the queue, or `main.py` for how the app starts and closes. The top of `job_book.py` explains the lock.

## How a call flows through

1. The page calls `api.save([id])`. pywebview runs `save` from `bridge/jobs.py` on a new thread. It checks the arguments and hands them to `JobManager`.
2. `JobManager` takes the queue's one lock, changes the job's record, calls `publish` and returns.
3. A worker claims the step with a ticket, runs it outside the lock (`job_steps.py` calls `core/pipeline`), then takes the lock and applies the result, if its ticket is still the step's.
4. `publish` queues an event. `EventBus` (`events.py`) builds the job's dict on its own thread, and sends about ten batches a second to `window.scmp3.emit`.

A job goes queued, resolving, needs_review, saving, saved, or ends in skipped or error. The download isn't a state. It runs during the review, in `job.progress` and then `job.staged_audio`.

## Where to change what

| What | Where |
|---|---|
| The calls on jobs | `jobs.py`, `job_actions.py`, `job_editing.py`, `job_set_calls.py`, `job_settings.py`, `job_lifecycle.py`: together they're `JobManager` |
| The steps | `job_book.py`, `job_cover_tasks.py`, `job_downloads.py`, `job_set_tasks.py`, `job_retries.py`, `job_flow.py`: one `JobFlow` class, each file building on the one before |
| The threads: 4 resolve, 1 to 4 download, 1 saves, 2 do the rest | `workers.py`, sized and spaced in `job_flow.py` and `job_downloads.py` |
| A job's dict for the page, and its entry in `queue.json` | `job_views.py`, `job_keeping.py` |
| What the bridge can reach, and update checks | `context.py`, `update_checks.py`, `components_view.py` |
| Signing in | `account_state.py`, `signin*.py`, `chromium.py`, and `core/auth.py` for the tokens |
| Window place, closing, drops, dialogs | `window_*.py`, `closing.py`, `cocoa_quit.py`, `drops.py`, `desktop.py` |

## Adding a call or an event

- A call is a method on its area's class in `bridge/`, with the same name in `web/mock/`. New error codes need words in `web/strings/shell.js`. Give helpers a leading underscore, since pywebview exposes every public method.
- An event is a dict with a `type`, sent with `events.emit`. It needs an entry in `EVENT_HANDLERS` (`web/store.js`), and one in `MERGE_RULES` (`events.py`) if only the newest counts.

## Adding a setting

1. Add the field with its default to `Settings` (`core/models/settings.py`). Old files get the default, so only a change to an existing setting needs a migration (`core/settings.py`).
2. Add it to the mock (`web/mock/settings.js`) and to `MENU_DEFAULTS` in `tests/unit/test_settings.py`.
3. Give it words in `web/strings/settings.js`, values in `CHOICES` (`web/components/settings/fields.js`), and a control in its section beside that file.
4. If a value of the right type can still be wrong, add a check to `VALUE_CHECKS` (`bridge/settings.py`).

## Traps

- Replace a record's lists and dicts, never change them in place. Snapshots share them with other threads.
- After every change call `publish`, or the page and `queue.json` never hear of it.
- Nothing slow in a bridge call or under the lock: no disk, network or yt-dlp. A test fails calls over 50 ms.
- A download's progress callback runs inside yt-dlp. If it raises, the download fails.
- Talk to the page through the event bus alone. `evaluate_js` can hang on a window that's closing.
- SoundCloud replaces the refresh token when it's used. Renew only through `core/auth.py`, whose locks keep two jobs, or two copies of the app, from spending the same one.
- The sign-in window is a plain browser with no DevTools port, because Google turns away one that has it. The cookies are read afterwards, by a second, headless start on the same profile.
- Command-Q on a Mac ends the process without going back to `main.py`. Closing work belongs in `shut_down` there, which runs either way.
- Never stop a process by its name, since the person's own browser has the same one. `browser_processes.py` finds and ends ours.

## Testing

`tests/fixtures/job_fakes.py` has pools that run nothing until the test says so, as in `jobs.pools.run("resolve")`. `uv run pytest tests/unit -k "jobs or bridge"` takes about 25 seconds.
