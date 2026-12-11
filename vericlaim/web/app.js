"use strict";

const $ = selector => document.querySelector(selector);
const icons = {
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 5 2.2c-1.5 1-2 1.3-2 2.8M12 17h.01",
  layers: "M12 3 2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5",
  down: "m6 9 6 6 6-6",
  next: "m9 6 6 6-6 6",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  upload: "M12 16V3m-5 5 5-5 5 5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4",
  database: "M21 5c0 4-18 4-18 0s18-4 18 0v14c0 4-18 4-18 0V5M3 12c0 4 18 4 18 0",
  route: "M8 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M22 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0M8 6h10a3 3 0 0 1 0 6H6a3 3 0 0 0 0 6h10",
  folder: "M2 7V5a2 2 0 0 1 2-2h5l3 3h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2ZM2 9h20",
  x: "M6 6l12 12M18 6 6 18",
  tick: "m5 12 4 4L19 6",
  checked: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0m-14 0 3 3 5-6",
  info: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 11v5M12 7.5v.2",
  warning: "M12 3 2 21h20L12 3ZM12 10v4m0 3v.1",
  shield: "M12 2 3 5v6c0 6 4.5 9 9 11 4.5-2 9-5 9-11V5zM8 12l3 3 5-6",
  calendar: "M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2M7 3v4m10-4v4M3 10h18",
  car: "M4 10 6 5h12l2 5 2 2v6H2v-6l2-2Zm0 0h16M5 14h2m10 0h2M4 18v2m16-2v2",
  file: "M6 2h8l5 5v15H5V2h1Zm8 0v6h5M8 12h8m-8 4h6",
  json: "M8 3H7a2 2 0 0 0-2 2v4q0 3-3 3 3 0 3 3v4a2 2 0 0 0 2 2h1M16 3h1a2 2 0 0 1 2 2v4q0 3 3 3-3 0-3 3v4a2 2 0 0 1-2 2h-1",
  photo: "M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM3 17l5-5 4 4 3-3 6 6M16 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0",
  sound: "M4 9v6M8 5v14m4-17v20m4-15v10m4-8v6",
};
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const path = document.createElementNS(svg.namespaceURI, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", icons[name]);
  svg.append(path);
  return svg;
}
document.querySelectorAll("[data-icon]").forEach(el => el.replaceWith(icon(el.dataset.icon)));

function h(tag, cls, ...children) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  el.append(...children.flat().filter(v => v != null));
  return el;
}
function button(cls, action, ...content) {
  const b = h("button", cls, ...content);
  b.onclick = action;
  return b;
}
const roles = {
  claim_form: ["Claim form", "extract_form", "json", "violet"],
  insurance_policy: ["Insurance policy", "read_policies", "shield", "blue"],
  repair_estimate: ["Repair estimate", "extract_estimate", "file", "red"],
  contract: ["Policy terms", "read_clauses", "file", "amber"],
  damage_photo: ["Damage photo", "photo_metadata", "photo", "blue"],
  audio_statement: ["Audio statement", "audio_metadata", "sound", "violet"],
  evaluation_reference: ["Evaluation reference", "Excluded", "file", "gray"],
};
const titles = {
  "ev-form": "Claim form", "ev-estimate": "Repair estimate", "ev-policy": "Insurance policy",
  "ev-policy-status": "Policy status", "ev-estimate-status": "Estimate status",
  "C-01": "Collision damage", "C-02": "Mechanical failure", "C-03": "Evidence requirement",
  "C-04": "Fraud review", "C-05": "Deductible",
};
const money = value => new Intl.NumberFormat("en-IE", {style: "currency", currency: "EUR"}).format(value);
const day = iso => new Date(iso + "T00:00:00Z").toLocaleDateString("en-GB", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC"
});
const human = s => s.charAt(0).toUpperCase() + s.slice(1).replaceAll("_", " ");
const base = path => path.split("/").pop();
const key = fact => fact.attributes.clause_id || fact.evidence_id;
const title = fact => titles[key(fact)] || (fact.source_type === "image" ? base(fact.source_ref) : key(fact));
const state = {rows: [], index: 0, sample: false, images: new Map(), loading: false, failure: null, request: null};
const row = () => state.rows[state.index];
const facts = () => row().evidence_store?.evidences || [];
const factByID = id => facts().find(f => key(f) === id);
const cited = f => row().decision?.citations.includes(key(f));
const sourceIs = (f, doc) => {
  const ref = f.source_ref;
  const path = doc.path;
  if (ref === path || ref.startsWith(path + "#")) return true;
  // The pipeline uses just the file name for nested contracts and policies.
  return (doc.role === "contract" || doc.role === "insurance_policy") &&
         ref.startsWith(base(path) + "#");
};

function field(label, value) {
  return h("div", "field", h("span", "", label), h("strong", "", value));
}
function attributes(data) {
  const list = h("div", "attributes");
  for (const [name, value] of Object.entries(data)) {
    if (name === "findings") {
      for (const item of value) {
        const part = [item.side, item.position, item.component].filter(word => word !== "unknown").join(" ");
        list.append(h("div", "photo-finding", h("b", "", human(part)), field("Severity", human(item.severity)),
          h("p", "", item.visible_damage),
          item.side === "unknown" || item.position === "unknown" ? h("small", "", "Some location details are uncertain.") : null));
      }
    } else if (value && typeof value === "object" && !Array.isArray(value)) {
      list.append(attributes(value));
    } else {
      const text = Array.isArray(value) ? value.join(", ") : String(value ?? "Unknown");
      list.append(field(human(name).replace(/ eur$/, " (EUR)"), text));
    }
  }
  return list;
}
function show(title, ...content) {
  $("#detailTitle").textContent = title;
  $("#detailBody").replaceChildren(...content);
  $("#detail").showModal();
  $("#detail").scrollTop = 0;
}
function factDetails(f) {
  return h("section", "fact-detail",
    h("div", "fact-label", h("code", "", f.evidence_id), cited(f) ? h("span", "used", "Cited in decision") : null),
    h("p", "", f.claim),
    field("Source", f.source_ref),
    attributes(f.attributes));
}
function openFact(f) {
  show(title(f), factDetails(f));
}
function fileDetails(doc, role, extractor) {
  const matches = facts().filter(f => sourceIs(f, doc));
  const content = [field("File path", doc.path), field("Format", doc.format.toUpperCase() || "Unknown"),
    field("Business role", role), field("Extractor", extractor), field("Status", human(doc.status))];
  if (state.images.has(doc.path)) content.unshift(photo(doc.path));
  if (doc.metadata) content.push(attributes(doc.metadata));
  if (doc.detail) content.push(h("p", "note", doc.detail));
  content.push(h("h3", "", "EvidenceStore"));
  if (matches.length) {
    content.push(...matches.map(factDetails));
  } else if (doc.status === "metadata_only") {
    content.push(h("p", "", "Only file metadata was recorded. The arbiter did not use this file to decide coverage."));
  } else {
    const problem = doc.role === "repair_estimate" && factByID("ev-estimate-status");
    content.push(h("p", "", problem?.claim || "No evidence record came from this file."));
  }
  show(base(doc.path), ...content);
}
function photo(path) {
  const img = h("img", "preview");
  img.src = state.images.get(path);
  img.alt = base(path);
  return img;
}
function statusPill(status) {
  const ok = status === "extracted", meta = status === "metadata_only";
  const tone = ok ? "ok" : meta ? "meta" : ["ignored","overridden"].includes(status) ? "neutral" : "warn";
  return h("span", "pill " + tone, icon(ok ? "checked" : tone === "warn" ? "warning" : "info"), human(status));
}
function fileRow(doc) {
  const [name, handler, symbol, tone] = Object.hasOwn(roles, doc.role) ?
    roles[doc.role] : [human(doc.role), "No extractor", "file", "gray"];
  const extractor = ["ignored", "unsupported", "overridden"].includes(doc.status) ? "No extractor" : doc.extractor || handler;
  const thumb = state.images.has(doc.path) ? photo(doc.path) : h("span", "tile " + tone, icon(symbol));
  const file = h("span", "file", thumb, h("span", "filename", base(doc.path)));
  file.title = doc.path;
  return button("file-row grid", () => fileDetails(doc, name, extractor), file,
    h("span", "direction", icon("arrow")),
    h("span", "destination", h("span", "", name), h("code", "", extractor)),
    statusPill(doc.status), icon("next"));
}
function renderFiles(docs) {
  const order = Object.keys(roles);
  const rank = role => order.includes(role) ? order.indexOf(role) : order.length;
  const sorted = [...docs].sort((a, b) => rank(a.role) - rank(b.role));
  $("#filesView").replaceChildren(
    h("div", "grid column-labels", h("span", "", "File"), h("span"), h("span", "", "Routed to"), h("span", "", "Status")),
    ...sorted.map(fileRow));
}
function renderEvidence() {
  const list = $("#factsView");
  list.replaceChildren();
  if (!facts().length) list.append(h("p", "note", "No validated evidence was produced for this claim."));
  if (facts().some(f => f.attributes.clause_id) && !row().documents.some(d => d.role === "contract")) {
    list.append(h("p", "note", "The folder has no contract. The bundled synthetic policy terms supplied the clauses."));
  }
  for (const f of facts()) {
    const summary = h("div", "fact-summary",
      h("div", "fact-label", h("b", "", title(f)), h("code", "", f.evidence_id),
        cited(f) ? h("span", "used", "Cited") : null),
      h("p", "", f.claim), h("small", "", f.source_ref));
    list.append(button("fact-row", () => openFact(f), summary, icon("next")));
  }
}
function switchTab(active) {
  for (const tab of ["files", "facts", "compare"]) {
    $(`#${tab}Tab`).setAttribute("aria-pressed", String(tab === active));
    $(`#${tab}View`).hidden = tab !== active;
  }
}
$("#filesTab").onclick = () => switchTab("files");
$("#factsTab").onclick = () => switchTab("facts");
$("#compareTab").onclick = () => switchTab("compare");

function renderComparison() {
  const comparison = row().evidence_store?.damage_comparison;
  $("#compareTab").hidden = !comparison;
  const view = $("#compareView");
  view.replaceChildren();
  if (!comparison) return;
  view.append(h("p", "note", "Photo findings are an advisory check. The coverage and fraud rules use the claim and policy evidence."));
  const values = (items, empty) => items.length ? items.map(human).join(", ") : empty;
  for (const [name, result] of [["Claim form", comparison.claim_form], ["Repair estimate", comparison.repair_estimate]]) {
    const refs = [result.document_evidence_id, ...result.photo_evidence_ids].map(factByID).filter(Boolean);
    view.append(h("div", "comparison",
      h("h3", "", name),
      field("Parts comparison", human(result.parts_status)),
      field("Parts seen in photos", values(result.photo_parts, "None identified")),
      field("Parts named in document", values(result.document_parts, "None identified")),
      field("Severity comparison", human(result.severity_status)),
      field("Photo severity for matching parts", values(result.photo_severities, "Unknown")),
      field("Documented severity", result.document_severity ? human(result.document_severity) : "Unspecified"),
      h("div", "citations", refs.map(f => button("cite", () => openFact(f), f.evidence_id)))
    ));
  }
  if (comparison.issues.length) view.append(h("ul", "issues", comparison.issues.map(issue => h("li", "", issue))));
}

function exportJSON() {
  const link = h("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify([row()], null, 2)], {type: "application/json"}));
  link.download = (row().decision?.claim_id || "claim") + "-report.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
function renderHeader(docs) {
  const incident = factByID("ev-form")?.attributes.incident;
  const name = row().decision?.claim_id || row().source_ref || "Invalid claim";
  let heading = h("h2", "claim-id", name);
  if (state.rows.length > 1) {
    heading = h("select", "claim-id");
    heading.setAttribute("aria-label", "Select claim");
    state.rows.forEach((item, i) => {
      heading.add(new Option(item.decision?.claim_id || item.source_ref, i));
    });
    heading.selectedIndex = state.index;
    heading.onchange = () => {
      state.index = heading.selectedIndex;
      if (state.request) state.request[1] = state.index;
      render();
    };
  }
  const summary = h("div", "claim-meta",
    incident?.type ? h("span", "", icon("car"), human(incident.type)) : null,
    incident?.date ? h("span", "", icon("calendar"), day(incident.date)) : null,
    h("span", "", icon("folder"), docs.length + (docs.length === 1 ? " file" : " files")));
  const image = docs.find(d => d.path.includes("overview") && state.images.has(d.path)) ||
                docs.find(d => state.images.has(d.path));
  const pic = image ? button("cover", () => fileDetails(image, "Damage photo", image.extractor || "photo_metadata"), photo(image.path))
                    : h("div", "cover placeholder", icon("folder"));
  if (image) pic.setAttribute("aria-label", "View photo details");
  const download = button("btn export", exportJSON, icon("download"), h("span", "", "Export JSON"));
  download.setAttribute("aria-label", "Export JSON");
  $("#claim").replaceChildren(pic, h("div", "claim-info",
    h("div", "claim-title", heading, state.sample ? h("span", "sample", "Sample") : null), summary), download);
}
function renderDecision() {
  const panel = $("#decision");
  const d = row().decision;
  if (!d) {
    panel.replaceChildren(h("div", "verdict negative", h("div", "eyebrow", "Final decision"),
      h("h2", "", icon("warning"), "Input error")),
      h("div", "decision-content", h("p", "error-text", row().reason),
        h("p", "note", row().reason.includes("../sample-claim/") ?
          "The hackathon batch uses files outside this folder. Choose Sample cases to run it with its attachments." :
          "No decision was produced. Correct the input and upload the folder again.")));
    return;
  }
  const store = row().evidence_store;
  const quote = factByID("ev-estimate")?.attributes.amount_eur;
  const deductible = factByID("ev-policy")?.attributes.deductible_eur;
  const covered = d.decision === "covered";
  const denied = d.decision === "not_covered";
  const tone = covered ? "positive" : denied ? "negative" : "attention";
  const header = h("div", "verdict " + tone, h("div", "eyebrow", "Final decision"),
    h("h2", "", h("span", "round-icon", icon(covered ? "tick" : denied ? "x" : "help")), human(d.decision)));
  const content = h("div", "decision-content");
  const payment = h("div", "payment");
  if (d.eligible_amount_eur != null) {
    payment.append(field("Repair estimate", money(quote)), field("Deductible", "−" + money(deductible)),
      h("div", "total", h("span", "", "Eligible amount"), h("strong", "", money(d.eligible_amount_eur))));
  } else {
    payment.append(field("Eligible amount", "Not determined"));
  }
  const risk = h("span", "risk " + d.fraud_risk, h("i"), human(d.fraud_risk));
  const checks = h("div", "checks", field("Decision route", human(d.route)), field("Fraud risk", risk),
    field("Fraud score", d.fraud_score.toFixed(1)), field("Consistency", human(store.consistency.status)));
  const citations = h("div", "citations");
  for (const id of d.citations) {
    const fact = factByID(id);
    const chip = button("cite", () => openFact(fact), id);
    chip.title = "View " + title(fact);
    citations.append(chip);
  }
  content.append(payment, checks, h("h3", "", "Decision rationale"), h("p", "explanation", d.explanation));
  const issues = [...new Set([...store.consistency.issues, ...d.fraud_signals])].filter(s => !d.explanation.includes(s));
  if (issues.length) content.append(h("ul", "issues", issues.map(s => h("li", "", s))));
  content.append(h("h3", "", "Cited evidence"), citations);
  panel.replaceChildren(header, content);
}
function render() {
  const docs = row().documents || [];
  renderHeader(docs);
  renderFiles(docs);
  renderEvidence();
  renderComparison();
  renderDecision();
  const d = row().decision;
  const summary = d ? human(d.decision) + " · " + (d.eligible_amount_eur == null ? human(d.route) : money(d.eligible_amount_eur)) : "Input error";
  $("#jump").replaceChildren(h("strong", "", summary), h("span", "", "View decision", icon("down")));
  $("#filesTab .count").textContent = docs.length;
  $("#factsTab .count").textContent = facts().length;
  switchTab("files");
  $("#workspace").hidden = false;
  window.dispatchEvent(new Event("vericlaim:run"));
}

function errorMessage(message) {
  state.failure = message;
  $("#notice").replaceChildren(icon("warning"), h("span", "", message));
  $("#notice").hidden = false;
  $("#workspace").hidden = true;
  window.dispatchEvent(new Event("vericlaim:run"));
}
async function analyze(url, index = 0, files = null) {
  if (state.loading) return;
  state.loading = true;
  state.failure = null;
  state.request = [url, index, files];
  $("#samples").open = false;
  $("#upload").disabled = true;
  $("#workspace").hidden = true;
  $("#notice").hidden = true;
  $("#busy").hidden = false;
  window.dispatchEvent(new Event("vericlaim:run"));
  try {
    let options;
    if (files) {
      const entries = files.map(({path, file}) => ({path, size: file.size}));
      const body = new Blob([JSON.stringify(entries) + "\n", ...files.map(f => f.file)], {
        type: "application/vnd.vericlaim.folder"
      });
      if (body.size > 64 * 1024 * 1024) throw Error("Choose a folder under 64 MB.");
      options = {method: "POST", body};
    }
    const response = await fetch(url + "?trace=1", options);
    const data = await response.json();
    if (!response.ok) throw Error(data.error);
    for (const src of state.images.values()) URL.revokeObjectURL(src);
    state.images.clear();
    state.rows = data;
    state.index = index;
    state.sample = !files;
    if (url === "/api/demo") {
      for (const type of ["overview", "detail"]) state.images.set("photos/left-rear-" + type + ".png", "/" + type + ".png");
    }
    if (files) {
      const images = new Set(data.flatMap(r => r.documents || []).filter(d =>
        d.role === "damage_photo" && d.metadata && ["png","jpg","jpeg","webp"].includes(d.format)
      ).map(d => d.path));
      for (const {path, file} of files) {
        if (images.has(path)) state.images.set(path, URL.createObjectURL(file));
      }
    }
    render();
  } catch (error) {
    errorMessage(error.message === "Failed to fetch" ? "Cannot reach the local VeriClaim server. Restart it and try again." : error.message);
  } finally {
    state.loading = false;
    $("#busy").hidden = true;
    $("#upload").disabled = false;
    window.dispatchEvent(new Event("vericlaim:run"));
  }
}
function upload(files) {
  const visible = files.filter(item => !item.path.split("/").some(part => part.startsWith(".")));
  if (!visible.length || visible.length > 150) return errorMessage("Choose a folder with 1 to 150 visible files.");
  analyze("/api/analyze", 0, visible);
}
$("#upload").onclick = () => $("#folder").click();
$("#folder").onchange = event => {
  const files = Array.from(event.target.files, file => ({
    path: file.webkitRelativePath.split("/").slice(1).join("/") || file.name, file
  }));
  event.target.value = "";
  if (files.length) upload(files);
};
async function collect(entry, prefix, files) {
  if (entry.name.startsWith(".")) return;
  if (entry.isFile) {
    if (files.length >= 150) throw Error("Choose a folder with at most 150 files.");
    const file = await new Promise((resolve, reject) => entry.file(resolve, reject));
    files.push({file, path: prefix + file.name});
    return;
  }
  const reader = entry.createReader();
  while (true) {
    const chunk = await new Promise((resolve, reject) => reader.readEntries(resolve, reject));
    if (!chunk.length) break;
    for (const item of chunk) await collect(item, prefix + entry.name + "/", files);
  }
}
window.ondragover = event => {
  if (event.dataTransfer.types.includes("Files")) {
    event.preventDefault();
    if (!state.loading) $("#drop").hidden = false;
  }
};
window.ondragleave = event => { if (!event.relatedTarget) $("#drop").hidden = true; };
window.ondrop = async event => {
  event.preventDefault();
  $("#drop").hidden = true;
  if (state.loading) return;
  const items = event.dataTransfer.items;
  const root = items.length === 1 && items[0].webkitGetAsEntry?.();
  if (!root?.isDirectory) return errorMessage("Drop one folder at a time, or use Upload folder.");
  try {
    const files = [];
    await collect(root, "", files);
    upload(files.map(item => ({...item, path: item.path.slice(root.name.length + 1)})));
  } catch (error) { errorMessage(error.message || "Could not open the folder."); }
};
$("#samples").onclick = event => {
  const sample = event.target.closest("button")?.dataset.sample;
  if (sample === "demo") analyze("/api/demo");
  else if (sample != null) analyze("/api/cases", Number(sample));
};
document.addEventListener("click", event => {
  if (!$("#samples").contains(event.target)) $("#samples").open = false;
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape") $("#samples").open = false;
});
$("#close").onclick = () => $("#detail").close();
$("#detail").onclick = event => { if (event.target === $("#detail")) $("#detail").close(); };
$("#help").onclick = () => show("How to test a claim",
  h("h3", "", "1. Choose a starting point"),
  h("p", "", "Use Sample cases for the four hackathon scenarios, or choose Upload folder and select data/CLM-SYN-057. Each selection runs immediately on this computer."),
  h("h3", "", "2. Inspect the result"),
  h("p", "", "Select a file to see its extractor and fields. Open EvidenceStore for all records, or Photo comparison to check what the local model saw against the form and estimate."),
  h("h3", "", "3. Try a discrepancy"),
  h("p", "", "Copy the sample folder. In the copy of claim.json, change estimated_amount_eur to 1500, keep the €876 estimate, and upload the copy. The claim should go to fraud review."),
  h("p", "note", "Use synthetic data only. Keep attachments inside the folder. Up to 150 files and 64 MB per run. The first photo analysis may take a moment while Ollama loads the model."));
