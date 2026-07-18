"use strict";

const csrf = document.querySelector('meta[name="a1-csrf"]').content;
const state = {status: "pending", tier: "", search: "", offset: 0, revision: 0, item: null, correctionOpen: false};
const element = (id) => document.getElementById(id);
const controls = {
  search: element("search"), tier: element("tier"), note: element("reviewer-note"),
  account: element("final-account-code"), parent: element("final-parent-code"), name: element("final-name-hy"),
  balance: element("final-normal-balance"), section: element("final-statement-section"),
};
let searchTimer = null;
let toastTimer = null;

function showToast(message, error = false) {
  const toast = element("toast");
  toast.textContent = message;
  toast.className = error ? "toast error" : "toast";
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, 4000);
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin", cache: "no-store", ...options,
    headers: {...(options.body ? {"Content-Type": "application/json", "X-A1-CSRF": csrf} : {}), ...(options.headers || {})},
  });
  let payload = {};
  try { payload = await response.json(); } catch (_error) { payload = {}; }
  if (!response.ok) throw new Error(payload.error || `HTTP ${response.status}`);
  return payload;
}

function query() {
  const params = new URLSearchParams({status: state.status, offset: String(state.offset)});
  if (state.tier) params.set("tier", state.tier);
  if (state.search) params.set("q", state.search);
  return params.toString();
}

function setText(id, value) { element(id).textContent = value || "-"; }

function proposedValues(row) {
  return {
    final_account_code: row.account_code,
    final_parent_code: row.parent_code || "",
    final_name_hy: row.name_hy,
    final_normal_balance: row.normal_balance,
    final_statement_section: row.statement_section,
  };
}

function fillCorrections(row) {
  const values = row.saved || proposedValues(row);
  controls.account.value = values.final_account_code;
  controls.parent.value = values.final_parent_code;
  controls.name.value = values.final_name_hy;
  controls.balance.value = values.final_normal_balance;
  controls.section.value = values.final_statement_section;
  controls.note.value = row.saved?.reviewer_note || "";
}

function renderGroup(item) {
  element("group-surface").hidden = false;
  element("row-surface").hidden = true;
  setText("unit-kind", "Նույնական խումբ");
  setText("tier-badge", item.review_tier);
  element("tier-badge").className = `tier ${item.review_tier.toLowerCase()}`;
  setText("saved-state", "Չվերանայված");
  setText("group-summary", `${item.member_count.toLocaleString()} հաշիվ`);
  setText("group-hash", item.member_set_sha256.slice(0, 12));
  setText("group-basis", item.identity.h3_suggestion_basis);
  setText("group-class", item.identity.class_code);
  setText("group-balance", item.identity.proposed_normal_balance);
  setText("group-section", item.identity.proposed_statement_section);
  const body = element("group-rows");
  body.replaceChildren();
  for (const row of item.rows) {
    const tr = document.createElement("tr");
    for (const value of [row.account_code, row.name_hy, row.parent_code || "-", row.source_locator, row.instruction_ref]) {
      const td = document.createElement("td");
      td.textContent = value || "-";
      tr.append(td);
    }
    body.append(tr);
  }
  element("row-actions").hidden = true;
  element("approve-group").hidden = false;
  element("clear-decision").disabled = true;
}

function renderRow(item) {
  const row = item.row;
  element("group-surface").hidden = true;
  element("row-surface").hidden = false;
  setText("unit-kind", "Առանձին հաշիվ");
  setText("tier-badge", row.review_tier);
  element("tier-badge").className = `tier ${row.review_tier.toLowerCase()}`;
  setText("saved-state", row.saved?.decision || "Չվերանայված");
  setText("account-code", row.account_code);
  setText("account-name", row.name_hy);
  setText("row-id", row.candidate_row_id.slice(0, 12));
  setText("parent-code", row.parent_code);
  setText("account-kind", row.account_kind);
  setText("normal-balance", row.normal_balance);
  setText("statement-section", row.statement_section);
  setText("suggestion-basis", row.suggestion_basis);
  setText("instruction-ref", row.instruction_ref);
  setText("source-locator", row.source_locator);
  setText("source-code", row.source_account_code_raw);
  setText("source-name", row.source_name_raw);
  setText("extraction-issues", row.extraction_issues);
  fillCorrections(row);
  state.correctionOpen = row.saved?.decision === "CORRECT";
  element("correction-panel").hidden = !state.correctionOpen;
  element("row-actions").hidden = false;
  element("approve-group").hidden = true;
  element("clear-decision").disabled = !row.saved;
}

function render(payload) {
  state.revision = payload.revision;
  state.item = payload.item;
  const stats = payload.stats;
  const reviewed = stats.total - stats.pending;
  element("progress-text").textContent = `${reviewed.toLocaleString()} / ${stats.total.toLocaleString()}`;
  element("action-count").textContent = `${stats.pending_actions.toLocaleString()} գործողություն`;
  element("progress-bar").max = Math.max(stats.total, 1);
  element("progress-bar").value = reviewed;
  element("packet-label").textContent = `ARLIS N 39-Ն · ${payload.review_set_sha256.slice(0, 12)} · r${payload.revision}`;
  element("export").disabled = stats.pending !== 0 || stats.rejected !== 0;
  const empty = !payload.item;
  element("empty-state").hidden = !empty;
  element("group-surface").hidden = true;
  element("row-surface").hidden = true;
  element("previous").disabled = payload.position <= 0;
  element("next").disabled = payload.position < 0 || payload.position + 1 >= payload.filtered_count;
  element("record-position").textContent = empty ? "0 / 0" : `${payload.position + 1} / ${payload.filtered_count}`;
  for (const id of ["approve", "correct", "reject", "approve-group"]) element(id).disabled = empty;
  if (empty) return;
  if (payload.item.type === "group") renderGroup(payload.item); else renderRow(payload.item);
}

async function load() {
  try { render(await api(`/api/review?${query()}`)); }
  catch (error) { showToast(error.message, true); }
}

async function saveRow(decision) {
  if (state.item?.type !== "row") return;
  const row = state.item.row;
  if (decision === "CORRECT" && !state.correctionOpen) {
    state.correctionOpen = true;
    element("correction-panel").hidden = false;
    controls.name.focus();
    return;
  }
  const values = decision === "CORRECT"
    ? {
        final_account_code: controls.account.value, final_parent_code: controls.parent.value,
        final_name_hy: controls.name.value, final_normal_balance: controls.balance.value,
        final_statement_section: controls.section.value,
      }
    : proposedValues(row);
  try {
    await api("/api/decision", {
      method: "POST",
      body: JSON.stringify({
        expected_revision: state.revision, candidate_row_id: row.candidate_row_id, decision,
        ...values, reviewer_note: controls.note.value,
      }),
    });
    showToast("Որոշումը պահպանված է");
    await load();
  } catch (error) { showToast(error.message, true); }
}

async function approveGroup() {
  if (state.item?.type !== "group") return;
  try {
    const payload = await api("/api/batch-approve", {
      method: "POST", body: JSON.stringify({expected_revision: state.revision, group_id: state.item.group_id}),
    });
    showToast(`${payload.row_count.toLocaleString()} հաշիվ հաստատված է`);
    await load();
  } catch (error) { showToast(error.message, true); }
}

async function clearDecision() {
  if (state.item?.type !== "row" || !state.item.row.saved) return;
  try {
    await api("/api/clear", {
      method: "POST",
      body: JSON.stringify({expected_revision: state.revision, candidate_row_id: state.item.row.candidate_row_id}),
    });
    showToast("Որոշումը մաքրված է");
    await load();
  } catch (error) { showToast(error.message, true); }
}

async function exportPacket() {
  try {
    const payload = await api("/api/export", {
      method: "POST", body: JSON.stringify({expected_revision: state.revision}),
    });
    showToast(`Փաթեթը պատրաստ է՝ ${payload.paths.workbook}`);
    await load();
  } catch (error) { showToast(error.message, true); }
}

for (const tab of document.querySelectorAll(".tab")) {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((item) => item.classList.remove("active"));
    tab.classList.add("active");
    state.status = tab.dataset.status;
    state.offset = 0;
    load();
  });
}
controls.tier.addEventListener("change", () => { state.tier = controls.tier.value; state.offset = 0; load(); });
controls.search.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { state.search = controls.search.value.trim(); state.offset = 0; load(); }, 250);
});
element("reset-filters").addEventListener("click", () => {
  state.tier = ""; state.search = ""; state.offset = 0; controls.tier.value = ""; controls.search.value = ""; load();
});
element("previous").addEventListener("click", () => { state.offset = Math.max(0, state.offset - 1); load(); });
element("next").addEventListener("click", () => { state.offset += 1; load(); });
element("approve").addEventListener("click", () => saveRow("APPROVE"));
element("correct").addEventListener("click", () => saveRow("CORRECT"));
element("reject").addEventListener("click", () => saveRow("REJECT"));
element("approve-group").addEventListener("click", approveGroup);
element("clear-decision").addEventListener("click", clearDecision);
element("export").addEventListener("click", exportPacket);

document.addEventListener("keydown", (event) => {
  if (event.metaKey || event.ctrlKey || event.altKey || ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
  if (event.key.toLowerCase() === "a") state.item?.type === "group" ? approveGroup() : saveRow("APPROVE");
  if (event.key.toLowerCase() === "c") saveRow("CORRECT");
  if (event.key.toLowerCase() === "r") saveRow("REJECT");
  if (event.key === "ArrowLeft") { state.offset = Math.max(0, state.offset - 1); load(); }
  if (event.key === "ArrowRight") { state.offset += 1; load(); }
});

load();
