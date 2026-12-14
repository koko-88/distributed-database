"use strict";

const $ = id => document.getElementById(id);
const scenarios = [
  ["System startup", "Start or attach to Compose. Check three nodes, HAProxy, schema and API readiness."],
  ["Create account", "Create an account and compare its opening balance with the stored row."],
  ["Read balance", "Read an account by ID and compare the response with its persisted balance."],
  ["Transfer", "Move funds and inspect the transfer ID and both account balances."],
  ["Idempotent sends", "Repeat the same transfer and send a changed body. Inspect the 409, debit and row count."],
  ["Serialization retry", "Inject a first-attempt 40001. Follow the retry and check for one committed transfer."],
  ["Connection failover", "Close the first connection. Observe reconnection through HAProxy and the committed transfer."],
  ["Node outage", "Pause roach1, exercise the service, then restore the node and check readiness."],
  ["Concurrent insertions", "Submit concurrent transfers. Compare rows, balances and successful transfers per gateway."]
];
const components = [
  ["client", "Client", "HTTP request"], ["api", "Uvicorn / FastAPI", "HTTP endpoint"],
  ["validation", "Pydantic", "Input validation"], ["banking", "Banking", "Business logic"],
  ["psycopg", "Psycopg", "PostgreSQL wire"], ["haproxy", "HAProxy", "TCP routing"],
  ["database", "CockroachDB", "SQL gateway"], ["response", "Client", "HTTP response"]
];
const state = { events: [], traces: new Map(), lastId: 0, current: null, mode: "Live", filter: "",
  page: 0, timer: null, replayEnd: 0, busy: false, sending: false, connected: false, ready: false };
const PAGE_SIZE = 40;
const clock = new Intl.DateTimeFormat("en-GB", {hour:"2-digit",minute:"2-digit",second:"2-digit",fractionalSecondDigits:3});

function el(tag, value, cls) {
  const element = document.createElement(tag);
  if (value !== undefined) element.textContent = value;
  if (cls) element.className = cls;
  return element;
}
function empty(text) { return el("p", text, "empty"); }
function time(event) { return clock.format(new Date(event.time * 1000)); }
function scope() { return state.filter ? state.traces.get(state.filter) || [] : state.events; }
function setMode(mode) {
  clearTimeout(state.timer);
  state.mode = mode;
  $("view-mode").textContent = mode;
  $("live").setAttribute("aria-pressed", mode === "Live");
  $("pause").setAttribute("aria-pressed", mode === "Paused");
}
function selectEvent(event, scroll = false) {
  state.current = event;
  const rows = scope();
  state.page = Math.floor(Math.max(0, rows.indexOf(event)) / PAGE_SIZE);
  renderTimeline();
  renderFocus();
  if (scroll) {
    const list = $("events");
    const row = list.querySelector(".current");
    if (row) list.scrollTop += row.getBoundingClientRect().bottom - list.getBoundingClientRect().bottom;
  }
}
function timelineRow(event) {
  const button = el("button", undefined, "event" + (event === state.current ? " current" : ""));
  button.append(el("time", time(event)), el("span", event.stage, "stage"), el("span", event.title));
  button.title = event.trace;
  button.onclick = () => { setMode("Paused"); selectEvent(event); };
  return button;
}
function renderTimeline() {
  const rows = scope();
  const total = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  state.page = Math.min(state.page, total - 1);
  $("event-count").textContent = rows.length + (rows.length === 1 ? " event" : " events");
  const start = state.page * PAGE_SIZE;
  $("events").replaceChildren(...rows.slice(start, start + PAGE_SIZE).map(timelineRow));
  if (!rows.length) $("events").append(empty("Recorded events will appear here."));
  $("paging").hidden = total === 1;
  $("page").textContent = (state.page + 1) + " / " + total;
  $("earlier").disabled = state.page === 0;
  $("later").disabled = state.page === total - 1;
  $("next").disabled = !rows.length || rows.at(-1) === state.current;
  $("replay").disabled = !rows.length;
}
function fields(data) {
  const list = el("dl");
  if (data?.successful_transfers_per_gateway) {
    for (const [id, count] of Object.entries(data.successful_transfers_per_gateway)) {
      const bar = el("progress");
      bar.max = data.requested_transfers;
      bar.value = count;
      bar.setAttribute("aria-label", "Successful transfers through gateway " + id);
      const row = el("dd", count + " ");
      row.append(bar);
      list.append(el("dt", "SQL gateway " + id), row);
    }
  }
  for (const [key, value] of Object.entries(data || {})) {
    const dd = el("dd");
    dd.append(el("pre", typeof value === "string" ? value : JSON.stringify(value, null, 2)));
    list.append(el("dt", key.replaceAll("_", " ")), dd);
  }
  return list;
}
function renderFocus() {
  const event = state.current;
  const history = event?.trace ? state.traces.get(event.trace) || [] : [];
  const seen = new Set();
  let previous;
  for (const item of history) {
    if (item.id >= event.id) break;
    seen.add(item.stage);
    previous = item;
  }
  for (const node of $("map").children) {
    node.classList.toggle("seen", seen.has(node.dataset.stage));
    node.classList.toggle("active", node.dataset.stage === event?.stage);
  }
  $("observed").textContent = event
    ? "Observed · " + (previous ? previous.stage + " → " : "") + event.stage + " · " + event.title
    : "Waiting for the first event.";
  $("inspector-stage").textContent = event?.stage || "";
  if (!event) { $("inspector").replaceChildren(empty("Select a recorded event to inspect its details.")); return; }
  $("inspector").replaceChildren(el("h3", event.title, "record-title"),
    el("p", time(event) + " · " + (event.trace || "System") + " · Event " + event.id, "meta"), fields(event.data));
}
function renderEvidence() {
  const rows = scope().filter(e => e.stage === "evidence" || e.stage === "error");
  const panel = $("evidence");
  if (!rows.length) { panel.replaceChildren(empty("Scenario evidence and failures appear here when recorded.")); return; }
  const open = new Set([...panel.querySelectorAll("details[open]")].map(item => item.dataset.id));
  panel.replaceChildren(...rows.slice().reverse().map(event => {
    const detail = el("details");
    detail.dataset.id = String(event.id);
    detail.open = open.has(detail.dataset.id);
    detail.append(el("summary", time(event) + " · " + event.title), el("p", event.trace, "meta"), fields(event.data));
    return detail;
  }));
}
function replayNext() {
  if (state.mode !== "Replay") return;
  const rows = scope();
  const next = rows[rows.indexOf(state.current) + 1];
  if (!next || next.id > state.replayEnd) { setMode("Paused"); return; }
  selectEvent(next, true);
  state.timer = setTimeout(replayNext, Number($("speed").value));
}
$("live").onclick = () => { setMode("Live"); selectEvent(scope().at(-1) || null, true); };
$("pause").onclick = () => setMode("Paused");
$("next").onclick = () => {
  setMode("Paused");
  const rows = scope();
  selectEvent(rows[Math.min(rows.length - 1, rows.indexOf(state.current) + 1)], true);
};
$("replay").onclick = () => { setMode("Replay"); state.replayEnd = scope().at(-1)?.id || 0; state.current = null; replayNext(); };
$("trace").onchange = e => {
  const live = state.mode === "Live";
  setMode(live ? "Live" : "Paused");
  state.filter = e.target.value;
  selectEvent(scope().at(-1) || null, true);
  renderEvidence();
};
for (const [id, offset] of [["earlier", -1], ["later", 1]]) {
  $(id).onclick = () => { setMode("Paused"); state.page += offset; renderTimeline(); $("events").scrollTop = 0; };
}
for (const name of ["execution", "erd"]) {
  $(name + "-tab").onclick = () => {
    for (const view of ["execution", "erd"]) {
      $(view).hidden = view !== name;
      $(view + "-tab").setAttribute("aria-pressed", view === name);
    }
  };
}
for (const [stage, name, description] of components) {
  const item = el("div", undefined, "component");
  item.dataset.stage = stage;
  item.append(el("strong", name), el("small", description));
  item.tabIndex = 0;
  item.setAttribute("role", "button");
  item.onclick = () => {
    const match = scope().findLast(e => e.stage === stage && e.id <= (state.current?.id ?? Infinity)
      && (!state.current?.trace || e.trace === state.current.trace));
    if (match) { setMode("Paused"); selectEvent(match, true); }
  };
  item.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); item.click(); } };
  $("map").append(item);
}
function availability() {
  [...$("scenarios").children].forEach((button, index) => {
    button.disabled = !state.connected || state.busy || state.sending || (index > 0 && !state.ready);
  });
}
async function run(number) {
  if (number === 8 && !$("count").reportValidity()) return;
  state.filter = $("trace").value = "";
  setMode("Live");
  state.sending = true;
  availability();
  [...$("scenarios").children].forEach((button, i) => button.classList.toggle("selected", i === number));
  $("action-state").textContent = "Starting " + scenarios[number][0].toLowerCase() + "…";
  try {
    const result = await fetch("/run/" + number, {method: "POST", headers: {"Content-Type": "application/json", "X-Demo": "1"},
      body: JSON.stringify({count: number === 8 ? Number($("count").value) : 30})});
    if (!result.ok) throw Error((await result.text()) || "HTTP " + result.status);
    state.busy = true;
    $("action-state").textContent = scenarios[number][0] + " accepted. Follow its recorded events.";
  } catch (error) { $("action-state").textContent = "Could not start scenario. " + error.message; }
  finally { state.sending = false; availability(); }
}
scenarios.forEach(([name, description], i) => {
  const button = el("button", undefined, "scenario");
  button.append(el("span", "UC-0" + i, "scenario-id"), el("span", name), el("i", "›"), el("small", description));
  button.onclick = () => run(i);
  $("scenarios").append(button);
});
function record(batch) {
  if (batch.length && batch[0].id <= state.lastId) {
    state.events = [];
    state.traces.clear();
    state.lastId = 0;
    state.current = null;
    state.filter = "";
    $("trace").options.length = 1;
    setMode("Live");
    renderEvidence();
  }
  let changed = false;
  let evidenceChanged = false;
  for (const event of batch) {
    if (event.id <= state.lastId) continue;
    state.lastId = event.id;
    state.events.push(event);
    if (event.trace && !state.traces.has(event.trace)) {
      state.traces.set(event.trace, []);
      const option = el("option", event.trace + " · " + event.title);
      option.value = event.trace;
      $("trace").append(option);
    }
    if (event.trace) state.traces.get(event.trace).push(event);
    if (!state.filter || state.filter === event.trace) {
      changed = true;
      evidenceChanged ||= event.stage === "evidence" || event.stage === "error";
    }
  }
  if (changed && state.mode === "Live") {
    const rows = scope();
    clearTimeout(state.timer);
    const start = Math.max(rows.indexOf(state.current) + 1, rows.length - 24);
    function advance(i) {
      if (state.mode !== "Live" || !rows[i]) return;
      selectEvent(rows[i], true);
      if (i + 1 < rows.length) state.timer = setTimeout(() => advance(i + 1), 105);
    }
    advance(start);
  }
  else if (changed) renderTimeline();
  if (evidenceChanged) renderEvidence();
}
function showNodes(nodes) {
  $("cluster").replaceChildren(...["roach1", "roach2", "roach3"].map(name => {
    const status = nodes?.[name] || "Unknown";
    const node = el("span", name + "  �  " + status);
    if (status === "UP" || status === "DOWN") node.className = status === "UP" ? "ready" : "failed";
    return node;
  }));
}
showNodes();
async function poll() {
  try {
    const res = await fetch("/events?after=" + state.lastId, {cache: "no-store"});
    if (!res.ok) throw Error();
    const data = await res.json();
    state.connected = true;
    state.busy = data.busy;
    state.ready = data.ready;
    $("readiness").textContent = data.ready ? "Stack ready" : "Stack unavailable";
    $("readiness").className = data.ready ? "ready" : "failed";
    showNodes(data.nodes);
    $("nodes").textContent = "API " + (data.ready ? "ready" : "unavailable") + " � HAProxy " +
      (Object.keys(data.nodes).length ? "reporting" : "unknown");
    record(data.events);
  } catch {
    showNodes();
    state.connected = false;
    $("readiness").textContent = "Viewer disconnected";
    $("readiness").className = "failed";
    $("nodes").textContent = "Current node status unavailable";
  } finally { availability(); setTimeout(poll, 650); }
}
availability();
renderTimeline();
renderFocus();
renderEvidence();
poll();


