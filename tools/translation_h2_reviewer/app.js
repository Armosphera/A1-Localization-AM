"use strict";

const csrf = document.querySelector('meta[name="a1-csrf"]').content;
const state = {
  status: "pending",
  priority: "",
  risk: "",
  module: "",
  search: "",
  offset: 0,
  revision: 0,
  item: null,
  correctionOpen: false,
};

const element = (id) => document.getElementById(id);
const controls = {
  search: element("search"),
  priority: element("priority"),
  risk: element("risk"),
  module: element("module"),
  source: element("source-text"),
  sourcePlural: element("source-plural"),
  candidate: element("candidate-text"),
  candidatePlural: element("candidate-plural"),
  correction: element("corrected-armenian"),
  correction0: element("corrected-plural-0"),
  correction1: element("corrected-plural-1"),
  note: element("reviewer-note"),
};

let searchTimer = null;
let toastTimer = null;

function showToast(message, error = false) {
  const toast = element("toast");
  toast.textContent = message;
  toast.style.background = error ? "#8f1f1f" : "#172322";
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, 3500);
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    cache: "no-store",
    ...options,
    headers: {
      ...(options.body ? {"Content-Type": "application/json", "X-A1-CSRF": csrf} : {}),
      ...(options.headers || {}),
    },
  });
  let payload = {};
  try { payload = await response.json(); } catch (_error) { payload = {}; }
  if (!response.ok) {
    throw new Error(payload.error || `HTTP ${response.status}`);
  }
  return payload;
}

function query() {
  const values = new URLSearchParams({status: state.status, offset: String(state.offset)});
  if (state.priority) values.set("priority", state.priority);
  if (state.risk) values.set("risk", state.risk);
  if (state.module) values.set("module", state.module);
  if (state.search) values.set("q", state.search);
  return values.toString();
}

function fillSelect(select, values) {
  const current = select.value;
  const first = select.firstElementChild.cloneNode(true);
  select.replaceChildren(first);
  for (const value of values) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    select.append(option);
  }
  select.value = values.includes(current) ? current : "";
}

function setText(id, value) {
  element(id).textContent = value || "-";
}

function renderOccurrences(occurrences) {
  const body = element("occurrence-rows");
  body.replaceChildren();
  for (const occurrence of occurrences) {
    const row = document.createElement("tr");
    for (const value of [occurrence.module, occurrence.references || "-", occurrence.provenance]) {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.append(cell);
    }
    body.append(row);
  }
}

function render(payload) {
  state.revision = payload.revision;
  state.item = payload.item;
  const stats = payload.stats;
  const reviewed = stats.total - stats.pending;
  element("progress-text").textContent = `${reviewed.toLocaleString()} / ${stats.total.toLocaleString()}`;
  element("progress-bar").max = Math.max(stats.total, 1);
  element("progress-bar").value = reviewed;
  element("graph-label").textContent = `Գրաֆ ${payload.graph_sha256.slice(0, 12)} · վերանայում ${payload.revision}`;
  fillSelect(controls.risk, payload.filters.risks);
  fillSelect(controls.module, payload.filters.modules);
  element("export").disabled = stats.pending !== 0;

  const empty = !payload.item;
  element("empty-state").hidden = !empty;
  element("review-surface").hidden = empty;
  element("previous").disabled = payload.position <= 0;
  element("next").disabled = payload.position < 0 || payload.position + 1 >= payload.filtered_count;
  element("record-position").textContent = empty ? "0 / 0" : `${payload.position + 1} / ${payload.filtered_count}`;
  for (const button of [element("approve"), element("correct"), element("reject"), element("clear-decision")]) {
    button.disabled = empty;
  }
  if (empty) return;

  const item = payload.item;
  setText("priority-badge", item.priority);
  element("priority-badge").className = `priority ${item.priority.toLowerCase()}`;
  setText("saved-state", item.saved ? item.saved.decision : "Չվերանայված");
  controls.source.textContent = item.source;
  controls.candidate.textContent = item.candidate_armenian;
  setText("source-hash", item.source_sha256.slice(0, 12));
  setText("candidate-hash", item.candidate_sha256.slice(0, 12));
  setText("context", item.context);
  setText("modules", item.modules);
  setText("occurrence-count", String(item.occurrence_count));
  setText("review-states", item.review_states);

  const hasPlural = Boolean(item.source_plural);
  element("source-plural-wrap").hidden = !hasPlural;
  element("candidate-plural-wrap").hidden = !hasPlural;
  element("plural-correction-wrap").hidden = !hasPlural;
  element("singular-correction-wrap").hidden = hasPlural;
  controls.sourcePlural.textContent = item.source_plural;
  controls.candidatePlural.textContent = hasPlural
    ? `0: ${item.candidate_plural_0}\n\n1: ${item.candidate_plural_1}`
    : "";

  const flags = element("risk-flags");
  flags.replaceChildren();
  for (const flag of item.risk_flags) {
    const chip = document.createElement("span");
    chip.textContent = flag;
    flags.append(chip);
  }
  controls.correction.value = item.saved?.corrected_armenian || "";
  controls.correction0.value = item.saved?.corrected_plural_0 || "";
  controls.correction1.value = item.saved?.corrected_plural_1 || "";
  controls.note.value = item.saved?.reviewer_note || "";
  state.correctionOpen = item.saved?.decision === "CORRECT";
  element("correction-panel").hidden = !state.correctionOpen;
  renderOccurrences(item.occurrences);
  setText("occurrence-summary", `${item.occurrences.length} գրառում`);
}

async function load() {
  try {
    const payload = await api(`/api/review?${query()}`);
    render(payload);
  } catch (error) {
    showToast(error.message, true);
  }
}

async function saveDecision(decision) {
  if (!state.item) return;
  if (decision === "CORRECT" && !state.correctionOpen) {
    state.correctionOpen = true;
    element("correction-panel").hidden = false;
    (state.item.source_plural ? controls.correction0 : controls.correction).focus();
    return;
  }
  try {
    const payload = await api("/api/decision", {
      method: "POST",
      body: JSON.stringify({
        expected_revision: state.revision,
        decision_id: state.item.decision_id,
        decision,
        corrected_armenian: decision === "CORRECT" ? controls.correction.value : "",
        corrected_plural_0: decision === "CORRECT" ? controls.correction0.value : "",
        corrected_plural_1: decision === "CORRECT" ? controls.correction1.value : "",
        reviewer_note: controls.note.value,
      }),
    });
    state.revision = payload.revision;
    state.offset = state.status === "pending" ? state.offset : state.offset + 1;
    showToast("Որոշումը պահպանված է");
    await load();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function clearDecision() {
  if (!state.item?.saved) return;
  try {
    const payload = await api("/api/clear", {
      method: "POST",
      body: JSON.stringify({expected_revision: state.revision, decision_id: state.item.decision_id}),
    });
    state.revision = payload.revision;
    showToast("Որոշումը մաքրված է");
    await load();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function exportPacket() {
  try {
    const payload = await api("/api/export", {
      method: "POST",
      body: JSON.stringify({expected_revision: state.revision}),
    });
    state.revision = payload.revision;
    showToast(`Արտահանված է՝ ${payload.path}`);
    await load();
  } catch (error) {
    showToast(error.message, true);
  }
}

for (const tab of document.querySelectorAll(".tab")) {
  tab.addEventListener("click", () => {
    for (const item of document.querySelectorAll(".tab")) item.classList.remove("active");
    tab.classList.add("active");
    state.status = tab.dataset.status;
    state.offset = 0;
    load();
  });
}

controls.priority.addEventListener("change", () => { state.priority = controls.priority.value; state.offset = 0; load(); });
controls.risk.addEventListener("change", () => { state.risk = controls.risk.value; state.offset = 0; load(); });
controls.module.addEventListener("change", () => { state.module = controls.module.value; state.offset = 0; load(); });
controls.search.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { state.search = controls.search.value.trim(); state.offset = 0; load(); }, 250);
});
element("reset-filters").addEventListener("click", () => {
  state.priority = ""; state.risk = ""; state.module = ""; state.search = ""; state.offset = 0;
  controls.priority.value = ""; controls.risk.value = ""; controls.module.value = ""; controls.search.value = "";
  load();
});
element("previous").addEventListener("click", () => { state.offset = Math.max(0, state.offset - 1); load(); });
element("next").addEventListener("click", () => { state.offset += 1; load(); });
element("approve").addEventListener("click", () => saveDecision("APPROVE"));
element("correct").addEventListener("click", () => saveDecision("CORRECT"));
element("reject").addEventListener("click", () => saveDecision("REJECT"));
element("clear-decision").addEventListener("click", clearDecision);
element("export").addEventListener("click", exportPacket);

document.addEventListener("keydown", (event) => {
  if (event.metaKey || event.ctrlKey || event.altKey || ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
  if (event.key.toLowerCase() === "a") saveDecision("APPROVE");
  if (event.key.toLowerCase() === "c") saveDecision("CORRECT");
  if (event.key.toLowerCase() === "r") saveDecision("REJECT");
  if (event.key === "ArrowLeft") { state.offset = Math.max(0, state.offset - 1); load(); }
  if (event.key === "ArrowRight") { state.offset += 1; load(); }
});

load();
