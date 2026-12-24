// App state: the snapshot from Python, kept current by events, plus what the UI tracks itself.
// Keys from Python stay snake_case, and the UI's own keys follow them, so nothing is renamed.
import { useEffect, useState } from "preact/hooks";

import { api } from "./api.js";
import { strings } from "./strings/index.js";

// How long a toast stays up before it closes by itself.
const TOAST_MS = 6000;

let state = {
  ready: false, // true once the snapshot has arrived
  jobs: [],
  settings: null,
  account: null,
  components: null,
  first_run: false,
  view: "main", // "main", or a full-window view such as "settings"
  dialog: null, // the open dialog's name, or null
  dialog_props: {}, // what the open dialog was opened with, such as the help's tab
  selected_job_id: null,
  toasts: [],
};

const listeners = new Set();
// Events that arrive before the snapshot wait here, then apply on top of it.
let earlyEvents = [];
// Events that arrive while the jobs are fetched again, applied on top of the answer, or null when
// no fetch is out. Only one fetch runs at a time.
let heldEvents = null;
// A new job to select once its event is here, since the answer to a paste can arrive before it.
let awaitedJobId = null;
let nextToastId = 1;
// Set while listeners are due to hear about the latest changes.
let notifying = false;
// The jobs list that the events of one batch change, with where each job sits in it. The first
// event copies state.jobs and the rest change that copy in place, so a batch from Python costs
// one copy and one render, not one each, however long the queue is.
let draft = null;

// The state changes at once, and listeners hear once the current batch of changes is done.
function update(patch) {
  state = { ...state, ...patch };
  if (notifying) return;
  notifying = true;
  queueMicrotask(() => {
    notifying = false;
    // The next change copies the list again, so the one listeners get never changes later.
    draft = null;
    for (const listener of listeners) listener(state);
  });
}

function draftJobs() {
  if (draft === null) draft = { jobs: [...state.jobs], positions: null };
  return draft;
}

function positionOf(jobId) {
  const current = draftJobs();
  current.positions ??= new Map(current.jobs.map((job, index) => [job.id, index]));
  return current.positions.get(jobId);
}

export function getState() {
  return state;
}

// The current state, re-rendering the component whenever it changes.
export function useStore() {
  const [current, setCurrent] = useState(state);
  useEffect(() => {
    listeners.add(setCurrent);
    // The state may have changed between the first render and this effect.
    setCurrent(state);
    return () => listeners.delete(setCurrent);
  }, []);
  return current;
}

export function loadSnapshot(snapshot) {
  const waiting = earlyEvents;
  earlyEvents = [];
  draft = null;
  update({ ...snapshot, ready: true });
  for (const event of waiting) applyEvent(event);
}

function upsertJob(job) {
  const current = draftJobs();
  const position = positionOf(job.id);
  if (position === undefined) {
    current.positions.set(job.id, current.jobs.length);
    current.jobs.push(job);
  } else {
    current.jobs[position] = job;
  }
  return current.jobs;
}

// The change a job's event makes. The job a paste is waiting for gets selected with it.
function withJob(job) {
  const jobs = upsertJob(job);
  if (job.id !== awaitedJobId) return { jobs };
  awaitedJobId = null;
  return { jobs, selected_job_id: job.id };
}

function withJobProgress(job, { pct, speed, eta }) {
  return { ...job, progress: { ...job.progress, pct, speed, eta } };
}

// Progress can be for a queue item or for one track of a set, which has its own id.
function withProgress(event) {
  const { jobs } = draftJobs();
  const position = positionOf(event.job_id);
  if (position !== undefined) {
    jobs[position] = withJobProgress(jobs[position], event);
    return jobs;
  }
  const owner = jobs.findIndex((job) => job.children.some((child) => child.id === event.job_id));
  if (owner === -1) return jobs;
  const children = jobs[owner].children.map((child) => {
    return child.id === event.job_id ? withJobProgress(child, event) : child;
  });
  jobs[owner] = { ...jobs[owner], children };
  return jobs;
}

// A set's event that carries only the tracks whose dicts changed since the last one. Python
// sends the whole set first, so the set is always here, unless something went wrong.
function withChangedTracks(event) {
  const { jobs } = draftJobs();
  const position = positionOf(event.job.id);
  const before = position === undefined ? null : jobs[position];
  if (!before || before.children.length !== event.count) {
    console.warn("A set's changes came without the set itself, so the queue is fetched again");
    fetchJobsAgain();
    return jobs;
  }
  const children = [...before.children];
  for (const [index, child] of event.tracks) children[index] = child;
  jobs[position] = { ...event.job, children };
  return jobs;
}

async function fetchJobsAgain() {
  if (heldEvents !== null) return;
  heldEvents = [];
  let snapshot = null;
  try {
    snapshot = await api.snapshot();
  } finally {
    const waiting = heldEvents;
    heldEvents = null;
    if (snapshot?.jobs) {
      draft = null;
      update({ jobs: snapshot.jobs });
    }
    for (const event of waiting) applyEvent(event);
  }
}

function withoutJob(state, jobId) {
  const jobs = draftJobs().jobs.filter((job) => job.id !== jobId);
  draft = { jobs, positions: null };
  const selected = state.selected_job_id === jobId ? null : state.selected_job_id;
  return { jobs, selected_job_id: selected };
}

// How each event type changes the state. A new event type needs one entry here.
const EVENT_HANDLERS = {
  job: (current, event) => withJob(event.job),
  set_tracks: (current, event) => ({ jobs: withChangedTracks(event) }),
  progress: (current, event) => ({ jobs: withProgress(event) }),
  job_removed: (current, event) => withoutJob(current, event.job_id),
  account: (current, event) => ({ account: event.account }),
  components: (current, event) => ({ components: event.components }),
  toast: (current, event) => ({ toasts: [...current.toasts, makeToast(event.level, event.text)] }),
  // A queued link that resolved to something sc-mp3 can't save, told like a rejection at add time.
  rejected: (current, event) => {
    reportRejected(event.rejected);
    return {};
  },
};

export function applyEvent(event) {
  if (!state.ready) {
    earlyEvents.push(event);
    return;
  }
  if (heldEvents !== null) {
    heldEvents.push(event);
    return;
  }
  const handler = EVENT_HANDLERS[event.type];
  if (!handler) {
    console.warn(`No handler for "${event.type}" events`, event);
    return;
  }
  update(handler(state, event));
}

function makeToast(level, text) {
  const id = nextToastId++;
  setTimeout(() => dismissToast(id), TOAST_MS);
  return { id, level, text };
}

export function addToast(level, text) {
  update({ toasts: [...state.toasts, makeToast(level, text)] });
}

export function dismissToast(id) {
  update({ toasts: state.toasts.filter((toast) => toast.id !== id) });
}

// Shows a toast when a call returned an error, and says whether it did.
export function reportError(result) {
  if (!result || !result.error) return false;
  const text = strings.shell.errors[result.error] ?? strings.shell.unknownError(result.error);
  addToast("error", text);
  return true;
}

// A link that's queued already isn't a mistake: its item gets selected, with a short note.
function reportAlreadyQueued(items) {
  if (items[0].job_id) selectJob(items[0].job_id);
  const one = strings.main.rejectReasons.ALREADY_IN_QUEUE;
  addToast("info", items.length === 1 ? one : strings.main.alreadyQueuedMany(items.length));
}

// Shows what add_inputs or a `rejected` event turned down, one toast per reason, so a paste of
// 50 stray words doesn't bury the window.
export function reportRejected(rejected) {
  const text = strings.main;
  const byReason = new Map();
  for (const item of rejected) {
    byReason.set(item.reason, [...(byReason.get(item.reason) ?? []), item]);
  }
  const queued = byReason.get("ALREADY_IN_QUEUE");
  byReason.delete("ALREADY_IN_QUEUE");
  if (queued) reportAlreadyQueued(queued);
  for (const [reason, items] of byReason) {
    const why = text.rejectReasons[reason] ?? text.rejectReasons.NOT_SUPPORTED;
    // PASTE_TOO_LONG has no input of its own to name.
    const named = items.filter((item) => item.input);
    if (named.length === 0) addToast("error", why);
    else if (named.length === 1) addToast("error", text.notAddedOne(named[0].input, why));
    else addToast("error", text.notAddedMany(named.length, why));
  }
}

// A job that isn't in the queue is on its way, or was removed already. Selecting it now would
// leave the selection on nothing, so it waits for the job's event.
export function selectJob(jobId) {
  const isHere = state.jobs.some((job) => job.id === jobId);
  awaitedJobId = isHere ? null : jobId;
  if (isHere) update({ selected_job_id: jobId });
}

export function openView(view) {
  update({ view });
}

export function closeView() {
  update({ view: "main" });
}

export function openDialog(name, props = {}) {
  update({ dialog: name, dialog_props: props });
}

export function closeDialog() {
  update({ dialog: null, dialog_props: {} });
}

// The settings update_settings saved. first_run follows first_run_done, as in snapshot().
export function setSettings(settings) {
  update({ settings, first_run: !settings.first_run_done });
}
