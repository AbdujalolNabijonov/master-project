// app.js - the dashboard.
// The page asks the Python server for new data every 2 seconds, so it updates by itself (no refresh).
// The server saves every reading in the database (data/irrigation.db).

function $(id) { return document.getElementById(id); }

// send a request to the server and return the JSON answer
async function api(url, method, body) {
  const options = { method: method || "GET", headers: {} };
  if (body) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Server error " + response.status);
  return data;
}

// text typed by a person must be escaped before it goes into HTML
function esc(text) {
  return String(text == null ? "" : text)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function shortTime(iso) { return iso ? iso.slice(5, 19).replace("T", " ") : ""; }   // 12-08 01:59:12

// the name of the person is remembered in this browser
function savedName() { try { return localStorage.getItem("author") || ""; } catch (e) { return ""; } }
function saveName(name) { try { localStorage.setItem("author", name); } catch (e) {} }

const sensors = [
  { id: "soil_moisture", name: "Soil moisture", unit: "%", low: 30, high: 70 },
  { id: "temperature", name: "Temperature", unit: " °C", min: 10, max: 45 },
  { id: "light", name: "Light", unit: "k lux", min: 0, max: 100 },
  { id: "humidity", name: "Humidity", unit: "%", min: 10, max: 90 },
];


// =====================================================================
//  TABS
// =====================================================================
function showTab(name) {
  for (const tab of document.querySelectorAll(".tab")) {
    tab.classList.toggle("active", tab.dataset.tab === name);
  }
  $("tab-live").hidden = name !== "live";
  $("tab-saved").hidden = name !== "saved";
  location.hash = name;
  if (name === "saved") { loadStats(); reloadTable(true); }
}


// =====================================================================
//  TAB 1: LIVE DASHBOARD
// =====================================================================
let latest = null;        // the reading on the screen now
let shownKey = "";        // changes when the screen must be redrawn
let chartKey = "";
let lockedId = null;      // the reading a person is writing a note for (kept while typing)
let serverNow = 0;        // clock of the server, to show "x seconds ago"
let fetchedAt = 0;
let simulator = null;

async function refreshLive() {
  try {
    const data = await api("/api/live");
    serverNow = Date.parse(data.server_time);
    fetchedAt = Date.now();
    latest = data.latest;
    simulator = data.simulator;
    $("savedCount").textContent = data.total;

    showSimulator(data.simulator);
    showIrrigation(data.irrigation);
    drawChart(data.history);

    // redraw the panels only when something is new (a new reading, a decision, a note)
    const key = latest ? [latest.id, latest.decision, latest.notes.length].join("-") : "none";
    if (key !== shownKey) {
      shownKey = key;
      showReading(latest);
    }
    setOnline(true);
  } catch (error) {
    setOnline(false);
  }
}

function setOnline(online) {
  if (!online) {
    $("liveDot").className = "dot off";
    $("liveText").textContent = "Cannot reach the server";
    $("liveInfo").textContent = "trying again...";
  }
}

// "last reading 4 seconds ago" - runs every second
function updateClock() {
  if (!latest || !simulator) return;
  const seconds = Math.max(0, Math.round((serverNow + (Date.now() - fetchedAt) - Date.parse(latest.created_at)) / 1000));
  const from = { simulator: "simulator", sensor: "real sensor", manual: "typed by hand" }[latest.source];
  $("liveDot").className = "dot " + (simulator.running ? "on" : "");
  $("liveText").textContent = simulator.running ? "LIVE" : "PAUSED";
  $("liveInfo").textContent = "last reading #" + latest.id + ", " + seconds + " s ago (" + from + ")";
}

function showSimulator(sim) {
  const select = $("scenario");
  if (select.options.length === 0) {
    for (const name of sim.options) select.add(new Option(name, name));
  }
  if (document.activeElement !== select) select.value = sim.scenario;
  $("pauseBtn").textContent = sim.running ? "Pause" : "Resume";
}

function showIrrigation(state) {
  const lamp = $("irrigation");
  lamp.textContent = "Irrigation: " + state;
  lamp.className = state === "ON" ? "lamp on" : "lamp";
}

// The answer appears letter by letter, like a chat AI. (Only the way it is shown: the text is the real answer.)
// It takes 2.5 seconds at most. If the answer is the same as before, nothing happens.
let typingTimer = null;
let typedText = null;
function typeAnswer(text) {
  if (text === typedText) return;
  typedText = text;
  clearInterval(typingTimer);
  const box = $("answer");
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {   // people who turned animations off
    box.textContent = text;
    return;
  }
  const step = Math.max(1, Math.ceil(text.length / 125));    // letters added every 20 ms
  let shown = 0;
  box.classList.add("typing");
  typingTimer = setInterval(() => {
    shown += step;
    box.textContent = text.slice(0, shown);
    if (shown >= text.length) {
      clearInterval(typingTimer);
      box.classList.remove("typing");
    }
  }, 20);
}

function showReading(r) {
  if (!r) return;
  $("readingInfo").textContent = "reading #" + r.id + " - " + shortTime(r.created_at);

  // the 4 numbers (red or yellow when the value is a problem)
  let tiles = "";
  for (const s of sensors) {
    const value = r[s.id];
    let css = "";
    if (s.id === "soil_moisture") css = value < s.low || value > s.high ? "bad" : "";
    if (s.id === "temperature" && value > 30) css = "warn";
    if (s.id === "humidity" && value < 40) css = "warn";
    tiles += `<div class="tile ${css}"><span>${s.name}</span><b>${value}${s.unit}</b></div>`;
  }
  $("tiles").innerHTML = tiles;

  // decision tree
  $("status").textContent = r.status;
  $("status").className = "status " + r.status;
  $("action").textContent = r.action;

  // a person approves or rejects
  const decided = r.decision !== null;
  $("approve").disabled = decided;
  $("reject").disabled = decided;
  const lamp = $("decisionLamp");
  if (!decided) { lamp.textContent = "Waiting for a person"; lamp.className = "lamp"; }
  else if (r.decision === "approved") { lamp.textContent = "Approved by a person"; lamp.className = "lamp on"; }
  else { lamp.textContent = "Rejected by a person"; lamp.className = "lamp bad"; }

  // RAG passages and the LLM answer
  let html = "";
  for (const p of r.passages) {
    html += `<div class="passage"><b>[${esc(p.id)}]</b> score ${Number(p.score).toFixed(2)} &middot;
      <small>${esc(p.src)}</small><br>${esc(p.text)}</div>`;
  }
  $("passages").innerHTML = html;
  typeAnswer(r.answer);
  $("mode").textContent = r.llm_mode;

  // notes of this reading
  let notes = "";
  for (const n of r.notes) notes += noteHtml(n);
  $("noteList").innerHTML = notes || '<p class="hint">No notes yet for reading #' + r.id + ".</p>";
  showNoteTarget();
}

function noteHtml(n) {
  const what = [n.observation, n.action_taken].filter(Boolean).map(esc).join(" &middot; ");
  return `<div class="note ${n.by_system ? "system" : ""}">
    <b>${esc(n.author)}</b> <small>${shortTime(n.created_at)}</small><br>
    ${what}${what && n.note ? "<br>" : ""}${esc(n.note)}</div>`;
}

// the chart: soil moisture of the last readings, with the 30-70% good zone
function drawChart(history) {
  const key = history.length ? history[history.length - 1].id + "-" + history.length : "";
  if (key === chartKey) return;
  chartKey = key;

  const w = 640, h = 170, left = 36, right = 10, top = 10, bottom = 22;
  const y = (v) => top + (100 - v) / 100 * (h - top - bottom);
  const x = (i) => left + (history.length <= 1 ? 0 : i / (history.length - 1)) * (w - left - right);

  let svg = `<rect class="okband" x="${left}" y="${y(70)}" width="${w - left - right}" height="${y(30) - y(70)}"></rect>`;
  for (const v of [0, 30, 70, 100]) {
    svg += `<line class="guide" x1="${left}" x2="${w - right}" y1="${y(v)}" y2="${y(v)}"></line>`;
    svg += `<text x="${left - 6}" y="${y(v) + 4}" text-anchor="end">${v}%</text>`;
  }
  if (history.length) {
    const points = history.map((p, i) => x(i) + "," + y(p.soil_moisture)).join(" ");
    svg += `<polyline class="line" points="${points}"></polyline>`;
    history.forEach((p, i) => {
      svg += `<circle class="dot-${p.status}" cx="${x(i)}" cy="${y(p.soil_moisture)}" r="4">
        <title>#${p.id} ${shortTime(p.created_at)}: ${p.soil_moisture}% ${p.status}</title></circle>`;
    });
  }
  svg += `<text x="${left}" y="${h - 4}">soil moisture, last ${history.length} readings (green zone = 30 to 70%)</text>`;
  $("chart").innerHTML = svg;
}

// ----- approve / reject -----
async function decide(decision) {
  if (!latest) return;
  try {
    await api("/api/readings/" + latest.id + "/decision", "POST", { decision });
    $("decisionMsg").textContent = "";
    shownKey = "";
    await refreshLive();
  } catch (error) {
    $("decisionMsg").textContent = error.message;
    $("decisionMsg").className = "msg bad";
  }
}

// ----- simulator controls -----
async function changeScenario() {
  await api("/api/simulator", "POST", { scenario: $("scenario").value });
  refreshLive();
}
async function togglePause() {
  await api("/api/simulator", "POST", { running: !simulator.running });
  refreshLive();
}

// ----- the person adds information -----
// New readings keep arriving while the person types. So when they start typing, the note is
// locked to the reading they were looking at, and it is saved to that reading.
function showNoteTarget() {
  const id = lockedId || (latest && latest.id);
  $("noteTarget").textContent = id
    ? "This will be saved to reading #" + id + (lockedId ? " (kept while you write)" : " (the latest one)")
    : "Waiting for the first reading...";
  $("followLatest").hidden = !lockedId;
}

function saveDraft() {
  try {
    localStorage.setItem("draft", JSON.stringify({
      observation: $("observation").value, actionTaken: $("actionTaken").value, note: $("note").value }));
  } catch (e) {}
}
function loadDraft() {
  try {
    const d = JSON.parse(localStorage.getItem("draft") || "{}");
    $("observation").value = d.observation || "";
    $("actionTaken").value = d.actionTaken || "";
    $("note").value = d.note || "";
  } catch (e) {}
}

async function saveNote(event) {
  event.preventDefault();
  const id = lockedId || (latest && latest.id);
  if (!id) return;
  saveName($("author").value);
  try {
    await api("/api/readings/" + id + "/notes", "POST", {
      author: $("author").value, observation: $("observation").value,
      action_taken: $("actionTaken").value, note: $("note").value });
    $("observation").value = "";
    $("actionTaken").value = "";
    $("note").value = "";
    saveDraft();
    lockedId = null;
    $("noteMsg").textContent = "Saved to reading #" + id + ".";
    $("noteMsg").className = "msg";
    shownKey = "";
    refreshLive();
  } catch (error) {
    $("noteMsg").textContent = error.message;
    $("noteMsg").className = "msg bad";
  }
}

// ----- a reading typed by hand -----
function buildSliders() {
  let html = "";
  for (const s of sensors) {
    const min = s.id === "soil_moisture" || s.id === "light" ? 0 : s.min;
    const max = s.id === "soil_moisture" ? 100 : s.max;
    html += `<label>${s.name}: <b id="in_${s.id}_text"></b>
      <input type="range" id="in_${s.id}" min="${min}" max="${max}" step="1" value="${min + (max - min) / 2}"></label>`;
  }
  $("sliders").innerHTML = html;
  for (const s of sensors) {
    $("in_" + s.id).addEventListener("input", sliderText);
  }
  sliderText();
}
function sliderText() {
  for (const s of sensors) $("in_" + s.id + "_text").textContent = $("in_" + s.id).value + s.unit;
}
async function sendManual() {
  const body = { source: "manual" };
  for (const s of sensors) body[s.id] = Number($("in_" + s.id).value);
  try {
    const r = await api("/api/reading", "POST", body);
    $("manualMsg").textContent = "Saved as reading #" + r.id + " (" + r.status + ").";
    $("manualMsg").className = "msg";
    refreshLive();
  } catch (error) {
    $("manualMsg").textContent = error.message;
    $("manualMsg").className = "msg bad";
  }
}


// =====================================================================
//  TAB 2: SAVED DATA (from the database)
// =====================================================================
const pageSize = 25;
let shownRows = 0;        // how many rows are in the table now
let expandedId = null;    // the row that is open
let knownTotal = null;

function filterQuery() {
  const p = new URLSearchParams();
  if ($("fStatus").value) p.set("status", $("fStatus").value);
  if ($("fSource").value) p.set("source", $("fSource").value);
  if ($("fNotes").checked) p.set("notes", "1");
  return p;
}

function rowHtml(r) {
  const person = r.decision === "approved" ? "Approved" : r.decision === "rejected" ? "Rejected" : "-";
  return `<tr class="row" data-id="${r.id}">
    <td>${r.id}</td><td>${shortTime(r.created_at)}</td><td>${esc(r.source)}</td>
    <td>${r.soil_moisture}%</td><td>${r.temperature} °C</td><td>${r.light}k</td><td>${r.humidity}%</td>
    <td><span class="badge ${r.status}">${r.status}</span></td><td>${person}</td>
    <td class="nc">${r.note_count ? "&#9998; " + r.note_count : ""}</td></tr>`;
}

// load the first rows again (or `count` rows, so "Load more" is not lost)
async function reloadTable(reset) {
  const count = reset ? pageSize : Math.max(shownRows, pageSize);
  const p = filterQuery();
  p.set("limit", count);
  p.set("offset", 0);
  const data = await api("/api/readings?" + p);
  expandedId = null;
  $("rows").innerHTML = data.rows.map(rowHtml).join("");
  shownRows = data.rows.length;
  knownTotal = null;
  $("newBanner").hidden = true;
  tableInfo(data.total);
}

async function loadMore() {
  const p = filterQuery();
  p.set("limit", pageSize);
  p.set("offset", shownRows);
  const data = await api("/api/readings?" + p);
  $("rows").insertAdjacentHTML("beforeend", data.rows.map(rowHtml).join(""));
  shownRows += data.rows.length;
  tableInfo(data.total);
}

function tableInfo(total) {
  $("moreBtn").hidden = shownRows >= total;
  $("emptyText").hidden = total > 0;
  $("shownText").textContent = "Showing " + shownRows + " of " + total + " readings.";
}

async function loadStats() {
  const s = await api("/api/stats");
  const by = s.by_status;
  $("stats").innerHTML =
    `<div class="tile"><span>Saved readings</span><b>${s.total}</b></div>
     <div class="tile"><span>NEEDS_WATER</span><b>${by.NEEDS_WATER || 0}</b></div>
     <div class="tile"><span>OPTIMAL</span><b>${by.OPTIMAL || 0}</b></div>
     <div class="tile"><span>RISK_OF_ROT</span><b>${by.RISK_OF_ROT || 0}</b></div>
     <div class="tile"><span>Approved by a person</span><b>${s.approved}</b></div>
     <div class="tile"><span>With human notes</span><b>${s.with_notes}</b></div>`;
  $("savedCount").textContent = s.total;
  return s;
}

// every 4 seconds while the Saved data tab is open: the table fills with new readings by itself.
// If a row is open (a person is reading or writing), we do not close it - we show a banner instead.
async function autoRefreshSaved() {
  if ($("tab-saved").hidden) return;
  try {
    const s = await loadStats();
    if (knownTotal === null) knownTotal = s.total;
    if (s.total === knownTotal) return;
    if (expandedId === null) {
      reloadTable(false);
    } else {
      const fresh = s.total - knownTotal;
      $("newBanner").innerHTML = fresh + " new reading(s) saved. <button class='small'>Show them</button>";
      $("newBanner").hidden = false;
    }
  } catch (error) {}
}

// open / close a row
async function toggleRow(row) {
  const id = Number(row.dataset.id);
  const old = document.querySelector("tr.detail");
  if (old) { old.previousElementSibling.classList.remove("open"); old.remove(); }
  if (expandedId === id) { expandedId = null; return; }

  expandedId = id;
  row.classList.add("open");
  row.insertAdjacentHTML("afterend", '<tr class="detail"><td colspan="10">Loading...</td></tr>');
  showDetail(id);
}

async function showDetail(id) {
  const cell = document.querySelector("tr.detail td");
  if (!cell) return;
  const r = await api("/api/readings/" + id);
  let passages = "";
  for (const p of r.passages) passages += `<div class="passage"><b>[${esc(p.id)}]</b> <small>${esc(p.src)}</small><br>${esc(p.text)}</div>`;
  let notes = "";
  for (const n of r.notes) notes += noteHtml(n);

  cell.innerHTML = `<div class="detailgrid">
    <div>
      <b>Decision Tree:</b> ${r.status} &rarr; ${esc(r.action)}<br>
      <b>Irrigation when saved:</b> ${r.irrigation} &nbsp; <b>Field:</b> ${esc(r.field_id)}<br><br>
      <b>LLM answer</b> <span class="badge">${esc(r.llm_mode)}</span>
      <p>${esc(r.answer)}</p>${passages}
    </div>
    <div>
      <b>Notes from people</b>
      ${notes || '<p class="hint">No notes yet.</p>'}
      <form class="mini" data-id="${r.id}">
        <b>Add information to reading #${r.id}</b>
        <input type="text" class="mAuthor" maxlength="40" placeholder="Your name" value="${esc(savedName())}">
        <select class="mObs"><option value="">- what do you see? -</option>
          <option>Soil looks dry</option><option>Soil looks OK</option><option>Soil is too wet</option>
          <option>Leaves are wilting</option><option>Pests or disease</option><option>Sensor looks wrong</option>
          <option>Other</option></select>
        <textarea class="mNote" rows="2" maxlength="1000" placeholder="Note"></textarea>
        <button type="submit">Save</button> <span class="msg"></span>
      </form>
    </div></div>`;
}

async function saveMiniNote(form) {
  const id = form.dataset.id;
  const msg = form.querySelector(".msg");
  saveName(form.querySelector(".mAuthor").value);
  try {
    await api("/api/readings/" + id + "/notes", "POST", {
      author: form.querySelector(".mAuthor").value,
      observation: form.querySelector(".mObs").value,
      note: form.querySelector(".mNote").value });
    await showDetail(Number(id));
    const row = document.querySelector('tr.row[data-id="' + id + '"] .nc');
    const count = document.querySelectorAll("tr.detail .note:not(.system)").length;
    if (row) row.innerHTML = count ? "&#9998; " + count : "";
    loadStats();
  } catch (error) {
    msg.textContent = error.message;
    msg.className = "msg bad";
  }
}


// =====================================================================
//  START
// =====================================================================
for (const tab of document.querySelectorAll(".tab")) {
  tab.addEventListener("click", () => showTab(tab.dataset.tab));
}
$("approve").addEventListener("click", () => decide("approved"));
$("reject").addEventListener("click", () => decide("rejected"));
$("scenario").addEventListener("change", changeScenario);
$("pauseBtn").addEventListener("click", togglePause);

$("noteForm").addEventListener("input", () => {
  if (!lockedId && latest) lockedId = latest.id;
  showNoteTarget();
  saveDraft();
});
$("noteForm").addEventListener("submit", saveNote);
$("followLatest").addEventListener("click", () => { lockedId = null; showNoteTarget(); });
$("author").value = savedName();
loadDraft();

buildSliders();
for (const button of document.querySelectorAll(".scenario")) {
  button.addEventListener("click", () => {
    const values = button.dataset.values.split(",");
    sensors.forEach((s, i) => { $("in_" + s.id).value = values[i]; });
    sliderText();
  });
}
$("sendManual").addEventListener("click", sendManual);

for (const id of ["fStatus", "fSource", "fNotes"]) $(id).addEventListener("change", () => reloadTable(true));
$("moreBtn").addEventListener("click", loadMore);
$("newBanner").addEventListener("click", (e) => { if (e.target.tagName === "BUTTON") reloadTable(false); });
$("rows").addEventListener("click", (e) => {
  const row = e.target.closest("tr.row");
  if (row) toggleRow(row);
});
$("rows").addEventListener("submit", (e) => {
  e.preventDefault();
  saveMiniNote(e.target);
});

async function showMetrics() {
  try {
    const m = await api("/api/metrics");
    $("metrics").textContent = "Decision Tree test accuracy " + Math.round(m.accuracy * 100) + "% (" +
      m.test_rows + " unseen rows) · macro F1 " + m.macro_f1;
  } catch (error) {}
}

showMetrics();
refreshLive();
setInterval(refreshLive, 2000);       // new data on the screen every 2 seconds
setInterval(updateClock, 1000);
setInterval(autoRefreshSaved, 4000);
if (location.hash === "#saved") showTab("saved");
