# The UI

`src/scmp3/web/` is Preact and htm in plain ES modules. There's no build step and no npm: edit a file and reload.

Open `app.js` first for what's on screen, then `store.js` for the state behind it.

`uv run scmp3 --dev-ui` opens the UI in your browser on sample data from `mock/`. Add to the address to see more:
- `&states` for every warning and error, `&artists` for long credits, `&many=500` for a long queue
- `&first_run` for setup, `&account=signed_in`, `&clipboard`, `&no_youtube`
- A link ending in `/error-drm`, or another error kind, fails that way once you add it. The top of each file in `mock/` lists the rest.

## How it works

1. `start()` in `app.js` asks Python for a snapshot, and `loadSnapshot` puts it in the store.
2. Components read it with `useStore()`, and call Python with `api.<name>(...)` from `api.js`. An answer is a result or `{error: code}`, which `reportError(answer)` shows as a toast.
3. Later changes come as events, through `window.scmp3.emit`. `EVENT_HANDLERS` in `store.js` has one entry for each type. So a button calls Python, and the screen changes when the job's event arrives.

## Where to change what

| What | Where |
|---|---|
| A part of the window | `components/`. A capitalized file is a component, and a lowercase one is logic they share |
| How a job reads: its title, status, error and buttons | `components/job-view.js` |
| The settings screen | `components/settings/`, one file per section, with the controls in `fields.js` |
| The words on screen | `strings/`, one file per area. The labels on cleanups come from Python (`core/suggest/labels.py`) |
| Colors, sizes and spacing | `styles/tokens.css`. Buttons and fields are in `controls.css`, banners and dialogs beside it |
| Preact, htm and the fonts | `vendor/`, `fonts/`: copied unchanged, as `vendor/VERSIONS.md` says |

## Adding a panel

1. Write the component in `components/`, its words in `strings/`, and its stylesheet in `styles/`, linked in `index.html`.
2. Say where it opens:
   - a view that fills the window: `VIEWS` in `app.js`, opened with `openView(name)`, and its heading in `HOMES` in `focus-keeper.js`
   - a dialog or side panel: `DIALOGS` in `app.js`, opened with `openDialog(name)`
   - a settings section: `SECTIONS` in `Settings.js`
3. If it needs a new call or setting, `app.md` says how to add one. The mock needs the call too.

## Traps

- Keys from Python stay in snake_case. There's no conversion on either side.
- Never change a job from the store in place. A queue item renders again only when its job is a new object.
- An answer can arrive before the event it's about, or after it. `selectJob` waits for a job that isn't here yet.
- A drop zone needs `onDragEnter` as well as `onDragOver`, or WebKit refuses the drop.
- Only Python gets a dropped file's full path (`app/drops.py`), and only Python can read the clipboard outside a paste.
- The page's security policy blocks inline scripts and `style="..."` in HTML. Preact's `style=${{...}}` is fine. Changing the import map changes its hash in `index.html`, which a test checks.
- An open dialog makes the rest of the page inert, so toasts move into it.
- The app runs in WebView2, WebKit and QtWebEngine, and your browser is only one of them. WebKit has no `navigator.userAgentData`, for one. `currentOs()` in `FirstRun.js` copes.
- Text needs a contrast of 4.5:1, and the edge of a field 3:1, which `--line-field` gives.
- No emoji, exclamation marks, em dashes or curly apostrophes in `strings/`. Tests check.

## Testing

`uv run pytest tests/unit -k web` takes a few seconds. It checks that every import resolves, every code from Python has words, and the mock has every call. How the UI behaves is checked by eye in `--dev-ui`, apart from `test_ui_events.py`, which runs it in a hidden window on Windows.
