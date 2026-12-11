"use strict";

const demoPage = $("#demo-page");
const pages = new Set(["claim", "decision", "test-cases", "evaluation", "models", "photo-tests", "limits", "execution"]);
const numbers = new Intl.NumberFormat("en-GB", {maximumFractionDigits: 2});
const f1Format = new Intl.NumberFormat("en-GB", {minimumFractionDigits: 3, maximumFractionDigits: 3});
const euros = (value, decimals = 2) => new Intl.NumberFormat("en-GB", {
  style: "currency", currency: "EUR", minimumFractionDigits: decimals, maximumFractionDigits: decimals
}).format(value);
const percent = value => value == null ? "—" : numbers.format(value * 100) + "%";
const duration = ms => ms == null ? "—" : ms >= 1000 ? numbers.format(ms / 1000) + " s" : numbers.format(ms) + " ms";
const decisionLabels = {covered: "Covered", not_covered: "Not covered", undetermined: "Undetermined"};
const routeLabels = {automatic: "Automatic", human_review: "Human review", fraud_review: "Fraud review"};
const riskLabels = {low: "Low", high: "High", unknown: "Unknown"};
const consistencyLabels = {consistent: "Consistent", inconsistent: "Conflicting", ambiguous: "Insufficient evidence"};

let evaluationData = null;
let evaluationError = "";
let evaluationLoading = false;
let selectedStage = null;

function link(label, href, cls = "btn") {
  const element = h("a", cls, label);
  element.href = href;
  return element;
}
function pageHeader(title, description, action) {
  return h("header", "demo-heading", h("div", "", h("h1", "", title), h("p", "", description)), action);
}
function tag(label, tone = "meta") {
  return h("span", "pill " + tone, label);
}
function panel(title, ...contents) {
  return h("section", "card demo-panel", h("h2", "", title), ...contents);
}
function noRun(title) {
  return [pageHeader(title, "Run a claim to see its results."),
    panel("No run yet", link("Choose a test case", "#test-cases", "btn primary"))];
}
function runLabel() {
  return row()?.decision?.claim_id || (row()?.error ? "Claim rejected" : "No claim");
}
function refChip(id) {
  const fact = row() && factByID(id);
  return fact ? button("cite", () => openFact(fact), id) : h("code", "unresolved", id);
}
function metric(label, value, detail, tone = "") {
  return h("div", "card demo-stat " + tone, h("span", "", label), h("strong", "", value),
    detail ? h("small", "", detail) : null);
}

function fraudDetails() {
  const d = row().decision;
  const checks = row().execution?.fraud_checks || [];
  const rules = row().execution?.rules;
  const contract = factByID("C-04");
  const quote = factByID("ev-estimate")?.attributes;
  const form = factByID("ev-form")?.attributes;
  const progress = h("progress", "fraud-progress");
  progress.max = 1;
  progress.value = d.fraud_score;
  progress.setAttribute("aria-label", "Fraud score of " + numbers.format(d.fraud_score) + " out of 1");
  const rows = checks.map(check => {
    const amountCheck = check.id === "amount";
    const label = amountCheck ? "Amount discrepancy" : "Estimate date";
    const triggered = check.status === "triggered";
    const skipped = check.status === "skipped";
    const rule = amountCheck ? "The declared amount differs by at least " + percent(rules?.amount_ratio) + " from the estimate."
      : "The estimate predates the incident.";
    let observed = "Values unavailable.";
    if (form && quote) {
      observed = amountCheck
        ? "Declared " + euros(Number(form.estimated_amount_eur)) + " · estimate " + euros(Number(quote.amount_eur))
        : "Incident on " + form.incident.date + " · estimate on " + quote.quote_date;
    }
    const reason = check.reason === "missing_estimate" ? "The estimate is missing, so this check could not run."
      : check.reason === "not_collision" ? "This fraud rule applies to collisions." : observed;
    return h("div", "signal-row",
      h("div", "signal-heading", h("strong", "", label),
        tag(skipped ? "Skipped" : triggered ? "+" + numbers.format(check.points) + " pt" : "No signal", triggered ? "warn" : skipped ? "neutral" : "ok")),
      h("p", "", rule), h("p", "observed", reason), h("div", "citations", check.evidence_ids.map(refChip)));
  });
  return panel("Fraud score and signals",
    h("div", "score-heading", h("strong", "", numbers.format(d.fraud_score) + " / 1"),
      tag(riskLabels[d.fraud_risk] || human(d.fraud_risk), d.fraud_risk === "high" ? "warn" : "neutral")),
    progress,
    rules ? h("p", "demo-muted", "Each triggered rule adds " + numbers.format(rules.weight) + " point. "
      + "Fraud review starts at " + numbers.format(rules.threshold) + ". The score counts rule-based signals.") : null,
    rows.length ? rows : h("p", "demo-muted", "Detailed checks are unavailable for this run."),
    contract ? h("div", "rule-link", "Review clause ", refChip("C-04")) : null);
}

function decisionPage() {
  if (!row() || state.failure) return noRun("Decision and evidence");
  const d = row().decision;
  if (!d) {
    const formError = row().execution?.stages.some(stage => stage.id === "form" && stage.status === "error");
    return [
      pageHeader("Claim rejected", formError ? "Form validation stopped the run."
        : "A validation error stopped the run.", link("View execution", "#execution")),
      panel("Validation error", tag(row().error, "warn"), h("pre", "trace-reason", row().reason),
        formError ? h("p", "demo-muted", "Correct the indicated field in the form and upload the folder again.") : null),
    ];
  }
  const tone = d.decision === "covered" ? "positive" : d.decision === "not_covered" ? "negative" : "attention";
  const ids = d.citations;
  const found = ids.filter(id => factByID(id)).length;
  const store = row().evidence_store;
  const issue = d.needs_human_review && d.route === "human_review"
    ? "Check the required documents or fields before deciding."
    : d.route === "fraud_review" ? "An adjuster should verify the discrepancies before deciding." : null;
  const outcome = h("div", "card decision-banner " + tone,
    h("div", "", h("span", "eyebrow", d.claim_id),
      h("h2", "", icon(tone === "positive" ? "checked" : "warning"), decisionLabels[d.decision]),
      h("p", "", d.explanation)),
    h("div", "banner-value", h("b", "", d.eligible_amount_eur == null ? routeLabels[d.route] : euros(d.eligible_amount_eur)),
      h("span", "", d.eligible_amount_eur == null ? "Claim route" : "Eligible amount")));
  const evidenceCards = ids.map(id => {
    const fact = factByID(id);
    if (!fact) return h("div", "citation-card", h("code", "", id), tag("Unresolved", "warn"));
    return button("citation-card", () => openFact(fact),
      h("span", "citation-title", h("code", "", id), h("strong", "", title(fact)), icon("next")),
      h("span", "source-reference", fact.source_ref), h("span", "citation-excerpt", fact.claim));
  });
  if (!evaluationData && !evaluationError) loadEvaluation();
  return [
    pageHeader("Decision and evidence", "Inspect the claim’s supporting sources and fraud checks.", link("View execution", "#execution")),
    outcome,
    h("div", "demo-stats",
      metric("Routing", routeLabels[d.route], issue),
      metric("Citations resolved", found + " / " + ids.length, "References found in the EvidenceStore"),
      metric("Document consistency", consistencyLabels[store.consistency.status], "Rules applied to the documents and their fields")),
    h("div", "demo-columns", panel("Verifiable citations",
      h("p", "demo-muted", "Open a citation to read the excerpt and locate its source."),
      h("div", "citation-list", evidenceCards)), fraudDetails()),
    decisionBenchmark()
  ];
}

function decisionBenchmark() {
  const checks = evaluationData?.checks;
  if (!checks?.length) return null;
  const correct = checks.filter(check => check.decision_ok).length;
  const routing = checks.filter(check => check.route_ok).length;
  return h("section", "card decision-benchmark", h("div", "",
    h("h2", "", "Decision benchmark"), h("p", "demo-muted", "Measured on the synthetic hackathon reference suite.")),
    h("dl", "decision-benchmark-stats",
      modelStat("Coverage accuracy", percent(correct / checks.length), correct + " of " + checks.length + " decisions"),
      modelStat("Routing accuracy", percent(routing / checks.length), routing + " of " + checks.length + " routes")),
    link("See the decision tests", "#evaluation", "btn"));
}

const demoCases = [
  {id: "CLM-SYN-057", title: "Collision with photos", detail: "Claim form, PDF estimate, policy and two photos.", tone: "ok", expected: "Covered", url: "/api/demo", index: 0, icon: "photo"},
  {id: "CLM-SYN-001", title: "Matching evidence", detail: "The policy covers the collision. The estimate and claim form agree.", tone: "ok", expected: "Covered", url: "/api/cases", index: 0, icon: "checked"},
  {id: "CLM-SYN-002", title: "Missing estimate", detail: "A document required for coverage is missing.", tone: "warn", expected: "Human review", url: "/api/cases", index: 1, icon: "file"},
  {id: "CLM-SYN-003", title: "Conflicting date and amount", detail: "The estimate predates the incident and differs from the declared amount.", tone: "warn", expected: "Fraud review", url: "/api/cases", index: 2, icon: "warning"},
  {id: "CLM-SYN-004", title: "Excluded mechanical failure", detail: "The synthetic policy excludes mechanical failure.", tone: "neutral", expected: "Not covered", url: "/api/cases", index: 3, icon: "shield"},
  {id: "CLM-ERR-001", title: "Invalid form", detail: "February 31 fails form validation.", tone: "danger", expected: "Claim rejected", url: "/api/error", index: 0, icon: "x"},
];
function openCase(sample) {
  if (state.loading) return;
  location.hash = "decision";
  analyze(sample.url, sample.index);
}
function casesPage() {
  return [
    pageHeader("Test cases", "Run a synthetic claim to inspect how it is handled.", link("Decision evaluation", "#evaluation")),
    h("div", "case-grid", demoCases.map(sample => {
      const action = button("btn", () => openCase(sample), "Run this case", icon("arrow"));
      action.disabled = state.loading;
      action.setAttribute("aria-label", "Run " + sample.title);
      return h("article", "card case-card",
        h("div", "case-top", h("span", "tile violet", icon(sample.icon)), tag(sample.expected, sample.tone)),
        h("code", "case-id", sample.id), h("h2", "", sample.title), h("p", "", sample.detail), action);
    }))
  ];
}
function demoTable(columns, rows) {
  const table = h("table", "demo-table",
    h("thead", "", h("tr", "", columns.map(label => {
      const th = h("th", "", label);
      th.scope = "col";
      return th;
    }))),
    h("tbody", "", rows.map(row => h("tr", "", row.map(value => h("td", "", value))))));
  return h("div", "table-scroll", table);
}
async function loadEvaluation(force = false) {
  if (evaluationLoading || (evaluationData && !force)) return;
  evaluationLoading = true;
  evaluationError = "";
  if (force) renderPage();
  try {
    const res = await fetch("/api/evaluation");
    const data = await res.json();
    if (!res.ok) throw Error(data.error);
    evaluationData = data;
  } catch (error) {
    evaluationError = error.message;
  } finally {
    evaluationLoading = false;
    if (["evaluation", "decision"].includes(currentView())) renderPage();
  }
}
function evaluationPage() {
  const rerun = button("btn", () => loadEvaluation(true), "Rerun all 4 cases", icon("route"));
  rerun.disabled = evaluationLoading;
  const head = pageHeader("Decision evaluation", "Compare live decisions against the four hackathon reference cases.", rerun);
  if (evaluationError) return [head, panel("Evaluation unavailable", h("p", "", evaluationError))];
  if (!evaluationData || evaluationLoading) {
    if (!evaluationLoading) loadEvaluation();
    return [head, h("div", "page-loading", h("span", "spinner"), "Running the reference cases…")];
  }
  const {checks, latency, error_probe: error} = evaluationData;
  const correct = key => checks.filter(item => item[key]).length;
  const sum = key => checks.reduce((total, item) => total + item[key], 0);
  const checkResult = item => item.decision_ok && item.route_ok && item.risk_ok && item.required_citations_ok;
  return [
    head,
    h("div", "demo-stats",
      metric("Coverage accuracy", percent(correct("decision_ok") / checks.length), correct("decision_ok") + " / " + checks.length + " synthetic cases"),
      metric("Routing accuracy", percent(correct("route_ok") / checks.length), correct("route_ok") + " / " + checks.length + " routes matched"),
      metric("Citations resolved", sum("citations_resolved") + " / " + sum("citation_count"), "References present in the evidence"),
      metric("Invalid form", error.ok ? "Rejected" : "Failed", "Additional case with an impossible date")),
    panel("Decision test protocol",
      h("p", "demo-muted", "The four synthetic claims run with photo inference disabled. The evaluator compares coverage, routing, fraud risk and required clauses against expected-results.json."),
      demoTable(["Claim", "Expected → actual decision", "Expected → actual route", "Result"],
        checks.map((item, index) => [
          button("case-link", () => openCase(demoCases[index + 1]), item.claim_id),
          (decisionLabels[item.expected.coverage_decision] || item.expected.coverage_decision) + " → " +
            (decisionLabels[item.actual.decision] || item.error || "—"),
          (routeLabels[item.expected.route] || item.expected.route) + " → " +
            (routeLabels[item.actual.route] || "—"),
          tag(checkResult(item) ? "Pass" : "Mismatch", checkResult(item) ? "ok" : "warn")
        ])),
      h("p", "demo-muted table-note", "Processing latency across " + latency.n + " claims · mean " +
        duration(latency.mean_ms) + " · p95 " + duration(latency.p95_ms) +
        " · shared preparation " + duration(latency.shared_ms) + ". This is a small reference suite.")),
    link("View photo model scores", "#models", "text-link")
  ];
}

function costCalculator(elapsed) {
  const power = h("input", "demo-input");
  const tariff = h("input", "demo-input");
  for (const [input, value, step] of [[power, "100", "1"], [tariff, "0.25", "0.01"]]) {
    input.type = "number";
    input.min = "0";
    input.value = value;
    input.step = step;
  }
  const result = h("strong", "cost-result");
  const update = () => {
    if (elapsed == null || !power.validity.valid || !tariff.validity.valid || !power.value || !tariff.value) {
      result.textContent = "—";
      return;
    }
    result.textContent = euros(power.valueAsNumber * elapsed * tariff.valueAsNumber / 3.6e9, 6);
  };
  power.oninput = tariff.oninput = update;
  update();
  return h("div", "cost-calculator",
    h("div", "cost-inputs", h("label", "", "Average power (W)", power),
      h("label", "", "Energy price (€/kWh)", tariff)),
    h("div", "field", h("span", "", "Estimated electricity cost for this run"), result),
    h("p", "demo-muted", "The estimate uses your inputs and the measured run time. Hardware power draw was not measured."));
}
function limitsPage() {
  const trace = state.failure ? null : row()?.execution;
  const currentMs = trace?.elapsed_ms;
  const riskItems = [
    ["Ambiguous photos", "Incomplete angles, glare and occlusion can lead to incorrect part or severity labels.", "Compare multiple views and ask an adjuster to confirm discrepancies."],
    ["Incomplete documents", "A scanned estimate or missing fields can prevent a decision.", "Identify the affected document and request a readable copy."],
    ["Fraud signals", "The rules detect date and amount discrepancies using the available documents.", "Review the sources and let the adjuster make the determination."],
    ["Generalization", "The reference claims are synthetic. All 100 test photos had annotated damage.", "Test unseen claims and photos of undamaged vehicles."],
  ];
  return [
    pageHeader("Limits, cost and latency", "Review local performance, operating assumptions and risks."),
    h("div", "demo-stats",
      metric("API cost per claim", "€0", "Rules and photo model run locally"),
      metric("Current claim latency", duration(currentMs), trace ? "Measured on the server · " + runLabel() : "Run a case to measure latency", "latency-stat"),
      metric("Source preparation", duration(trace?.shared_ms), trace ? "Shared across the batch and shown separately" : "Includes file discovery")),
    h("div", "demo-columns limits",
      panel("Cost assumptions", h("p", "demo-muted", "Hardware, maintenance and adjuster costs depend on deployment."),
        costCalculator(currentMs)),
      panel("Risks and controls", h("div", "risk-list", riskItems.map(([title, description, response]) =>
        h("div", "risk-item", h("strong", "", title), h("p", "", description), h("p", "observed", response)))))),
    link("See the photo benchmark and latency", "#models", "text-link")
  ];
}
const flow = [
  {id: "discover", label: "Discover files", icon: "folder", x: 25, y: 169, detail: "Identify the files and their business roles."},
  {id: "sources", label: "Sources", icon: "layers", x: 187, y: 53, detail: "Read the claim JSON, policies and contract."},
  {id: "form", label: "Claim form", icon: "json", x: 187, y: 169, detail: "Validate the form schema and incident fields."},
  {id: "dispatch", label: "Route files", icon: "route", x: 349, y: 169, detail: "Match attachments to the selected claim."},
  {id: "documents", label: "Extract files", icon: "file", x: 511, y: 53, detail: "Extract the estimate and file metadata."},
  {id: "vision", label: "Photo analysis", icon: "photo", x: 511, y: 285, detail: "The local model examines supported photos."},
  {id: "fraud", label: "Fraud checks", icon: "warning", x: 673, y: 53, detail: "Compare dates and amounts from the form and estimate."},
  {id: "evidence", label: "EvidenceStore", icon: "database", x: 673, y: 169, detail: "Validate the evidence and index policy clauses."},
  {id: "decision", label: "Decision rules", icon: "shield", x: 835, y: 169, detail: "Apply coverage rules and verify citations."},
];
const edges = [
  ["discover", "sources"], ["sources", "form"], ["form", "dispatch"], ["dispatch", "documents"],
  ["dispatch", "vision"], ["documents", "fraud"], ["fraud", "evidence"], ["vision", "evidence"], ["evidence", "decision"],
];
const stageStatus = {
  ok: ["Completed", "ok"], warning: ["Needs attention", "warn"],
  error: ["Failed", "danger"], skipped: ["Not run", "neutral"],
};
const nodeWidth = 134;
const nodeHeight = 72;
const canvasWidth = 998;
const canvasHeight = 390;

function drawEdges(canvas, timings) {
  const scale = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = canvasWidth * scale;
  canvas.height = canvasHeight * scale;
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  const nodes = new Map(flow.map(node => [node.id, node]));
  for (const [from, to] of edges) {
    const a = nodes.get(from), b = nodes.get(to);
    const vertical = a.x === b.x;
    const direction = b.y > a.y ? 1 : -1;
    const active = timings.has(from) && timings.has(to);
    const x1 = vertical ? a.x + nodeWidth / 2 : a.x + nodeWidth;
    const y1 = vertical ? a.y + (direction > 0 ? nodeHeight : 0) : a.y + nodeHeight / 2;
    const x2 = vertical ? b.x + nodeWidth / 2 : b.x;
    const y2 = vertical ? b.y + (direction < 0 ? nodeHeight : 0) : b.y + nodeHeight / 2;
    const middle = (x1 + x2) / 2;
    ctx.strokeStyle = active ? (timings.get(to).status === "warning" ? "#bd873e" : "#8579dc") : "#bec5d5";
    ctx.fillStyle = ctx.strokeStyle;
    ctx.lineWidth = active ? 2.2 : 1.5;
    ctx.setLineDash(active ? [] : [4, 5]);
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    if (vertical) ctx.lineTo(x2, y2);
    else ctx.bezierCurveTo(middle, y1, middle, y2, x2, y2);
    ctx.stroke();
    ctx.setLineDash([]);
    for (const [x, y] of [[x1, y1], [x2, y2]]) {
      ctx.beginPath();
      ctx.arc(x, y, 3, 0, Math.PI * 2);
      ctx.fill();
    }
  }
}
function executionPage() {
  const current = row();
  const trace = current?.execution;
  if (!trace || state.failure) return [pageHeader("Claim execution", "Run a claim with photos to inspect the image pipeline.", photoRunButton()),
    panel("No run yet", link("Choose a test case", "#test-cases"))];
  const timings = new Map(trace.stages.map(timing => [timing.id, timing]));
  if (!selectedStage || !timings.has(selectedStage)) {
    selectedStage = trace.stages.find(stage => stage.status === "error")?.id ||
      (state.request?.[0] === "/api/demo" && timings.has("vision") ? "vision" : "decision");
  }
  const details = h("div", "card stage-details");
  const nodes = new Map();

  function selectStage(node) {
    selectedStage = node.id;
    for (const [id, control] of nodes) control.setAttribute("aria-pressed", String(id === selectedStage));
    const timing = timings.get(node.id);
    const [label, tone] = stageStatus[timing?.status || "skipped"];
    const lines = [h("div", "stage-title", h("span", "tile violet", icon(node.icon)), h("h2", "", node.label)),
      tag(label, tone), h("p", "demo-muted", node.detail)];
    if (!timing) {
      lines.push(h("p", "note", node.id === "vision" ? "This branch runs when the claim contains a photo and vision is enabled."
        : "The run did not reach this step."));
    } else {
      lines.push(field("Measured duration", duration(timing.ms)));
      if (timing.shared) lines.push(h("p", "demo-muted", "Shared across the batch."));
      if (timing.status === "error") lines.push(h("pre", "trace-reason", current.reason || current.error));
      const sourceIDs = {
        form: ["ev-form"], documents: timing.evidence_id ? [timing.evidence_id] : [],
        vision: facts().filter(item => item.source_type === "image").map(item => item.evidence_id),
        sources: ["ev-policy", "ev-policy-status", ...facts().flatMap(item => item.attributes.clause_id || [])],
        fraud: [...new Set(trace.fraud_checks.flatMap(item => item.evidence_ids))],
        evidence: facts().map(item => item.evidence_id), decision: current.decision?.citations || [],
      };
      const refs = (sourceIDs[node.id] || []).filter(id => factByID(id));
      if (refs.length) lines.push(h("h3", "", "Related evidence"), h("div", "citations", refs.map(refChip)));
      if (node.id === "discover" || node.id === "dispatch") {
        const docs = current.documents || [];
        lines.push(field("Discovered files", String(docs.length)), h("ul", "stage-files", docs.map(doc =>
          h("li", "", h("span", "", doc.path), h("small", "", human(doc.status))))));
      }
      if (node.id === "vision") lines.push(...photoStageDetails(current));
      if (node.id === "fraud" && current.decision) {
        lines.push(field("Score", numbers.format(current.decision.fraud_score) + " / 1"),
          link("Inspect fraud checks", "#decision", "text-link"));
      }
      if (node.id === "decision" && current.decision) {
        lines.push(field("Decision", decisionLabels[current.decision.decision]),
          field("Routing", routeLabels[current.decision.route]),
          link("Open the decision report", "#decision", "text-link"));
      }
    }
    details.replaceChildren(...lines);
  }

  const canvas = h("canvas", "flow-connections");
  canvas.setAttribute("aria-hidden", "true");
  const stage = h("div", "flow-stage", canvas);
  const ground = h("div", "flow-ground", stage);
  const viewport = h("div", "flow-viewport", ground);
  viewport.setAttribute("aria-label", "Claim execution graph");
  viewport.tabIndex = 0;
  let zoom = 1;
  const zoomText = h("span", "zoom-value");
  const zoomTo = value => {
    zoom = Math.max(0.67, Math.min(1.65, value));
    stage.style.transform = "scale(" + zoom + ")";
    ground.style.width = canvasWidth * zoom + "px";
    ground.style.height = canvasHeight * zoom + "px";
    zoomText.textContent = Math.round(zoom * 100) + "%";
  };
  const fit = () => {
    zoomTo((viewport.clientWidth - 14) / canvasWidth);
    viewport.scrollLeft = viewport.scrollTop = 0;
  };
  const zoomOut = button("square zoom-btn", () => zoomTo(zoom - 0.12), "−");
  const zoomIn = button("square zoom-btn", () => zoomTo(zoom + 0.12), "+");
  zoomOut.setAttribute("aria-label", "Zoom out");
  zoomIn.setAttribute("aria-label", "Zoom in");
  const frame = h("div", "card flow-frame",
    h("div", "flow-toolbar", h("div", "flow-legend", tag("Completed", "ok"), tag("Needs attention", "warn"),
      tag("Failed", "danger"), tag("Not run", "neutral")),
      h("div", "flow-tools", zoomOut, zoomText, zoomIn, button("btn small-btn", fit, "Fit"))),
    viewport, h("div", "flow-foot", "Select a node to inspect its output. Drag the background to pan."));

  for (const node of flow) {
    const timing = timings.get(node.id);
    const [label, tone] = stageStatus[timing?.status || "skipped"];
    const control = button("flow-node " + tone, () => selectStage(node),
      h("span", "node-top", icon(node.icon), h("strong", "", node.label)),
      h("span", "node-bottom", h("span", "", label), h("small", "", duration(timing?.ms))));
    control.style.left = node.x + "px";
    control.style.top = node.y + "px";
    nodes.set(node.id, control);
    stage.append(control);
  }
  drawEdges(canvas, timings);
  selectStage(flow.find(node => node.id === selectedStage) || flow[0]);
  zoomTo(zoom);
  requestAnimationFrame(fit);

  let drag;
  viewport.onpointerdown = event => {
    if (event.button !== 0 || event.pointerType !== "mouse" || event.target.closest("button")) return;
    drag = [event.clientX, event.clientY, viewport.scrollLeft, viewport.scrollTop];
    viewport.setPointerCapture(event.pointerId);
    viewport.classList.add("dragging");
  };
  viewport.onpointermove = event => {
    if (!drag) return;
    viewport.scrollLeft = drag[2] - (event.clientX - drag[0]);
    viewport.scrollTop = drag[3] - (event.clientY - drag[1]);
  };
  viewport.onlostpointercapture = () => {
    drag = null;
    viewport.classList.remove("dragging");
  };
  const rerun = button("btn", () => {
    if (state.request) analyze(...state.request);
  }, icon("route"), "Rerun claim");
  return [
    pageHeader("Claim execution", "Recorded stages and evidence · " + runLabel(),
      h("div", "execution-actions", rerun, photoRunButton())),
    h("div", "demo-stats compact-stats",
      metric("Claim processing", duration(trace.elapsed_ms), "Measured separately from source preparation"),
      metric("Stages recorded", String(trace.stages.length), "Steps captured in the trace"),
      metric("Routing", current.decision ? routeLabels[current.decision.route] : "Validation error", runLabel())),
    h("div", "execution-grid", frame, details)
  ];
}

function currentView() {
  const name = location.hash.slice(1);
  const view = {dossier: "claim", cas: "test-cases", limites: "limits"}[name] || name;
  return pages.has(view) ? view : "claim";
}
function renderPage() {
  const view = currentView();
  for (const entry of document.querySelectorAll(".demo-nav a")) {
    if (entry.dataset.view === view) entry.setAttribute("aria-current", "page");
    else entry.removeAttribute("aria-current");
  }
  const isClaim = view === "claim";
  $("#dossier-intro").hidden = !isClaim;
  $("#workspace").hidden = !isClaim || state.loading || Boolean(state.failure) || !row();
  $("#notice").hidden = !isClaim || !state.failure;
  demoPage.hidden = isClaim;
  if (isClaim) return;
  if (state.loading && ["decision", "execution"].includes(view)) {
    demoPage.replaceChildren(pageHeader(view === "decision" ? "Decision and evidence" : "Claim execution", "The trace will appear when the run completes."));
    return;
  }
  if (state.failure && ["decision", "execution"].includes(view)) {
    demoPage.replaceChildren(
      pageHeader("Run interrupted", "The server rejected the claim before reaching a decision."),
      panel("Processing error", h("pre", "trace-reason", state.failure), link("Back to claim", "#claim")));
    return;
  }
  const renderers = {decision: decisionPage, "test-cases": casesPage, evaluation: evaluationPage,
    models: modelsPage, "photo-tests": photoTestsPage, limits: limitsPage, execution: executionPage};
  demoPage.replaceChildren(...renderers[view]().filter(Boolean));
}
function openView() {
  renderPage();
  if (!state.request && !state.failure && ["claim", "decision", "execution"].includes(currentView())) {
    analyze("/api/demo");
  }
}
window.addEventListener("vericlaim:run", () => {
  if (state.loading) selectedStage = null;
  renderPage();
});
window.addEventListener("hashchange", () => {
  openView();
  window.scrollTo(0, 0);
});
openView();
