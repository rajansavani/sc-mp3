"""Runs the UI in a hidden app window with made-up jobs, and prints which queue item is selected
after each kind of paste and removal, as JSON. test_ui_events.py runs it in a child process, since
pywebview can start only once per process. It closes itself within 300 seconds.
"""

import json
import sys
import threading
import time
from pathlib import Path
from typing import Any

import webview

# The other probe's folder is on sys.path when this file runs as a script.
from ui_rejected_link import UI_WAIT, WAIT, SetBehindShortLink, give_up, watch_for_the_ui
from webview.util import get_app_root

from scmp3.app import main, page_loading
from scmp3.app.bridge import Api
from scmp3.app.context import AppContext
from scmp3.app.events import EventBus
from scmp3.app.job_covers import CoverReader
from scmp3.app.job_record import JobRecord
from scmp3.app.job_views import job_view
from scmp3.app.jobs import JobManager
from scmp3.core import history, settings
from scmp3.core.history import History
from scmp3.core.inputs import ParsedInput
from scmp3.core.models import Job
from scmp3.core.settings import SettingsStore
from scmp3.core.sources import soundcloud

# Each case starts with an empty queue, plays events and answers in a set order, and notes the
# selected item. The jobs and the answers are made up here, so the order never depends on timing.
CASES = """
(async () => {
  const { addInputs } = await import("./components/inputs.js");
  const { removeJob } = await import("./components/job-actions.js");
  const { getState, selectJob } = await import("./store.js");
  const { options } = await import("preact");
  const template = TEMPLATE;
  const bridge = window.pywebview.api;
  const send = (event) => window.scmp3.emit(event);
  const show = (id, state) => send({ type: "job", job: { ...template, id, state } });
  const gone = (id) => send({ type: "job_removed", job_id: id });
  // A hidden window runs timers once a second, and messages at once.
  const { port1, port2 } = new MessageChannel();
  const turn = () => new Promise((resolve) => {
    port1.onmessage = resolve;
    port2.postMessage(null);
  });
  options.requestAnimationFrame = (runEffects) => queueMicrotask(runEffects);
  // Enough turns for the page to render, run its effects, and render what they changed.
  const settle = async () => {
    for (let count = 0; count < 20; count += 1) await turn();
  };
  bridge.add_inputs = async () => ({ added: ["new"], rejected: [] });
  const answerPaste = async () => {
    await addInputs("a link");
    await settle();
  };
  // A paste as the browser sends it, aimed at the link field whether or not that has focus.
  const pasteAtField = async (focused) => {
    const field = document.getElementById("top-bar-paste");
    if (focused) field.focus();
    else field.blur();
    const clipboardData = new DataTransfer();
    clipboardData.setData("text/plain", "a link");
    const details = { clipboardData, bubbles: true, cancelable: true };
    field.dispatchEvent(new ClipboardEvent("paste", details));
    await settle();
  };
  bridge.remove = async (id) => { gone(id); return {}; };
  const cases = {
    async event_after_the_answer() {
      show("old", "saved");
      await settle();
      await answerPaste();
      show("new", "queued");
    },
    async event_before_the_answer() {
      show("old", "saved");
      await settle();
      show("new", "queued");
      await answerPaste();
    },
    async while_another_needs_review() {
      show("old", "needs_review");
      await settle();
      await answerPaste();
      show("new", "queued");
    },
    async another_picked_before_the_event() {
      show("old", "saved");
      show("other", "saved");
      await settle();
      await answerPaste();
      selectJob("other");
      show("new", "queued");
    },
    async selected_one_removed() {
      for (const id of ["first", "second", "third"]) show(id, "needs_review");
      selectJob("second");
      await settle();
      await removeJob(getState().jobs[1]);
    },
    async pasted_with_no_field_focused() {
      show("old", "saved");
      await settle();
      await pasteAtField(false);
      show("new", "queued");
    },
    async pasted_into_a_focused_field() {
      show("old", "saved");
      await settle();
      await pasteAtField(true);
      show("new", "queued");
      await settle();
      document.activeElement.blur();
    },
    async rejected_after_the_answer() {
      show("old", "saved");
      await settle();
      await answerPaste();
      show("new", "resolving");
      await settle();
      gone("new");
    },
    async rejected_before_the_answer() {
      show("old", "saved");
      await settle();
      show("new", "resolving");
      gone("new");
      await answerPaste();
    },
  };
  // The page's own snapshot has to be in, or it would empty the queue in the middle of a case.
  while (!document.querySelector(".queue")) await turn();
  const selected = {};
  for (const [name, play] of Object.entries(cases)) {
    await play();
    await settle();
    const item = document.querySelector('.queue-item[aria-current="true"]');
    selected[name] = item?.dataset.jobId ?? null;
    for (const job of getState().jobs) gone(job.id);
    await settle();
  }
  window.__selected = JSON.stringify(selected);
})().catch((error) => { window.__selected = JSON.stringify({ error: String(error) }); });
0
"""


def make_jobs(context: AppContext) -> JobManager:
    # Nothing is added through Python, so no step ever runs.
    covers = CoverReader(soundcloud.make_ydl)
    return JobManager(context.settings, context.events, steps=SetBehindShortLink(), covers=covers)


def drive(
    window: webview.Window, template: str, ui_ready: threading.Event, result: dict[str, Any]
) -> None:
    try:
        if not ui_ready.wait(UI_WAIT):
            result["error"] = f"the UI didn't load within {UI_WAIT:.0f} s"
            return
        window.evaluate_js(CASES.replace("TEMPLATE", template))
        deadline = time.monotonic() + WAIT
        while time.monotonic() < deadline:
            answer = window.evaluate_js("window.__selected ?? null")
            if answer:
                result.update(answer if isinstance(answer, dict) else json.loads(answer))
                return
            time.sleep(0.1)
        result["error"] = "the cases didn't finish"
    except Exception as error:
        result["error"] = repr(error)
    finally:
        window.destroy()


def run() -> int:
    main.register_web_types()
    main.route_pywebview_logging()
    context = AppContext(
        settings=SettingsStore(settings.default_path()),
        history=History(history.default_path()),
        events=EventBus(),
        make_jobs=make_jobs,
    )
    context.settings.update({"first_run_done": True, "offer_clipboard_links": False})
    link = "https://soundcloud.com/ada/a-song"
    record = JobRecord(
        Job(id="template", kind="track", input=link), ParsedInput("soundcloud", link)
    )
    template = json.dumps(job_view(record, context.settings.load()))
    page = page_loading.page_location(main.INDEX_PAGE, Path(get_app_root()))
    page_loading.start_page_server(webview.http.start_global_server, page)
    window = webview.create_window("sc-mp3 test", page, js_api=Api(context), hidden=True)
    ui_ready = watch_for_the_ui(window, context.events)
    result: dict[str, Any] = {}
    threading.Thread(target=give_up, daemon=True).start()
    threading.Thread(target=drive, args=(window, template, ui_ready, result), daemon=True).start()
    webview.start(http_server=True, private_mode=True)
    context.events.close()
    context.jobs.shut_down()
    print(json.dumps(result), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(run())
