"use strict";

let benchmark = null;
let benchmarkState = "idle";
let activePhoto = null;

function loadBenchmark() {
  if (benchmarkState === "loading") return;
  benchmarkState = "loading";
  fetch("/api/vision-benchmark").then(async response => {
    if (!response.ok) throw Error("Could not load the benchmark.");
    benchmark = await response.json();
    benchmarkState = benchmark ? "ready" : "unavailable";
  }).catch(() => {
    benchmarkState = "unavailable";
  }).finally(() => {
    if (["models", "photo-tests"].includes(currentView())) renderPage();
  });
}

function benchmarkStatus(head) {
  if (benchmarkState === "idle") loadBenchmark();
  return [head, benchmarkState === "loading"
    ? h("div", "page-loading", h("span", "spinner"), "Loading saved VehiDE results…")
    : panel("Benchmark unavailable", h("p", "demo-muted", "The saved benchmark summary is missing or could not be read."))];
}

function scoreBar(label, fraction) {
  const meter = h("progress", "model-meter");
  meter.max = 1;
  meter.value = fraction;
  meter.setAttribute("aria-label", label);
  return h("div", "model-bar", h("div", "", h("span", "", label), h("strong", "", percent(fraction))), meter);
}

function modelsPage() {
  const head = pageHeader("Photo model benchmarks", "Recorded results for YOLO and Qwen on the same VehiDE test photos.",
    link("Inspect test photos", "#photo-tests", "btn primary"));
  if (!benchmark) return benchmarkStatus(head);
  const {models, prepared_counts: counts, mask_metrics: masks, per_class: classes} = benchmark;
  const paired = models[0].paired;
  return [
    head,
    h("div", "model-grid", models.map((model, index) => h("article", "card model-card " + (index ? "qwen" : "yolo"),
      h("div", "model-top", h("span", "tile violet", icon(index ? "photo" : "layers")),
        h("h2", "", model.model), tag(index ? "Vision-language" : "Segmentation")),
      h("div", "model-headline", h("strong", "", f1Format.format(model.f1)), h("span", "", "Micro-F1")),
      scoreBar("Precision", model.precision), scoreBar("Recall", model.recall),
      h("dl", "model-stats",
        modelStat("Exact label-set accuracy", percent(model.exact_matches / paired), model.exact_matches + " of " + paired + " matched"),
        modelStat("Median per photo", duration(model.median_seconds * 1000), "P95 " + duration(model.p95_seconds * 1000)),
        modelStat("Completed", model.completed + " / " + model.attempted, "Photos attempted"))))),
    panel("Damage class breakdown",
      demoTable(["Label", "Annotated photos", "YOLO micro-F1 by label", "Qwen micro-F1 by label"],
        benchmark.classes.map(label => {
          const y = classes.find(item => item.damage_type === label && item.model === "YOLO");
          const q = classes.find(item => item.damage_type === label && item.model === "Qwen");
          return [human(label), y.positive_photos, f1Format.format(y.f1), f1Format.format(q.f1)];
        }))),
    panel("Test protocol",
      h("p", "demo-muted", numbers.format(counts.train) + " training photos · " + counts.val + " development photos · " +
        counts.test + " held-out photos · " + benchmark.epochs + " YOLO epochs · " + benchmark.device),
      h("p", "demo-muted table-note", "The classification scores use " + paired +
        " photos completed by both models. Micro-F1 combines precision and recall across damage labels. Exact label-set accuracy requires every label on a photo to match the annotation."),
      h("p", "demo-muted table-note", "YOLO mask mAP@50 was " + percent(masks.mask_mAP50) +
        " and mAP@50–95 was " + percent(masks.mask_mAP50_95) +
        ". All test photos had annotated damage. This run measured damage type and YOLO masks. Part and severity accuracy remain unmeasured."),
      h("p", "source-reference", "VehiDE run " + benchmark.run_id))
  ];
}

function modelStat(label, value, detail) {
  return h("div", "", h("dt", "", label), h("dd", "", value), h("small", "", detail));
}

function runPhotoExample() {
  if (state.loading) return;
  location.hash = "execution";
  analyze("/api/demo");
}

function photoRunButton() {
  const action = button("btn primary", runPhotoExample, icon("route"), "Run photo example");
  action.disabled = state.loading;
  return action;
}

function comparisonTags(labels, reference) {
  return h("div", "photo-tags", labels.length ? labels.map(label =>
    tag(human(label), reference.includes(label) ? "ok" : "warn")) : tag("No labels returned", "neutral"));
}

function sampleResult(name, output, reference) {
  const labels = output.classes || [];
  const missed = reference.filter(label => !labels.includes(label));
  const exact = !output.error && missed.length === 0 && labels.every(label => reference.includes(label));
  return h("div", "photo-result",
    h("div", "photo-result-head", h("h3", "", name),
      tag(output.error ? "Model error" : exact ? "Exact match" : "Mismatch", output.error ? "danger" : exact ? "ok" : "warn")),
    h("div", "source-reference", duration(output.seconds * 1000) + " recorded"),
    output.error ? h("p", "note", output.error) : comparisonTags(labels, reference),
    !output.error && missed.length ? h("p", "demo-muted missed-labels", "Missed " + missed.map(human).join(", ")) : null);
}

function photoTestsPage() {
  const head = pageHeader("Held-out photo tests", "Browse real examples from the saved VehiDE run. Compare each model’s labels with the annotation.", photoRunButton());
  if (!benchmark) return benchmarkStatus(head);
  const selected = benchmark.samples.find(sample => sample.id === activePhoto) || benchmark.samples[0];
  const controls = h("div", "photo-selector", benchmark.samples.map(sample => {
    const item = button("case-link", () => {
      activePhoto = sample.id;
      renderPage();
      demoPage.querySelector('[aria-pressed="true"]')?.focus();
    }, sample.title);
    item.setAttribute("aria-pressed", String(sample === selected));
    return item;
  }));
  const image = h("img", "benchmark-photo");
  image.alt = "Held-out VehiDE photo annotated with " + selected.truth.map(human).join(" and ");
  image.addEventListener("error", () => image.replaceWith(h("p", "photo-unavailable", "Local photo unavailable. Saved annotations and predictions are shown beside it.")));
  image.src = "/benchmark-photo/" + selected.id;
  return [
    head, controls,
    h("div", "photo-showcase",
      h("figure", "card photo-figure", image,
        h("figcaption", "", h("strong", "", selected.title), h("span", "", selected.source))),
      panel("Recorded model outputs",
        h("div", "photo-result", h("div", "photo-result-head", h("h3", "", "VehiDE annotation")),
          comparisonTags(selected.truth, selected.truth)),
        sampleResult("YOLO11n-seg", selected.outputs.YOLO, selected.truth),
        sampleResult("Qwen3-VL 2B", selected.outputs.Qwen, selected.truth))),
    h("div", "showcase-footer", h("p", "demo-muted", "These selected examples illustrate different outcomes. The Models tab reports results for the full paired test set."),
      link("View model benchmark", "#models", "btn"))
  ];
}

function photoStageDetails(current) {
  const vision = current.evidence_store?.damage_comparison;
  const docs = (current.documents || []).filter(doc => doc.role === "damage_photo");
  return [
    vision ? field("Model", vision.model) : null,
    ...docs.map(doc => {
      const fact = facts().find(item => item.source_type === "image" && item.source_ref === doc.path);
      return h("div", "stage-photo",
        state.images.has(doc.path) ? photo(doc.path) : null,
        h("strong", "", base(doc.path)), tag(human(doc.status), fact ? "ok" : "warn"),
        fact ? h("p", "demo-muted", fact.claim) : null);
    }),
    vision?.issues.length ? h("ul", "issues", vision.issues.map(issue => h("li", "", issue))) : null,
    vision ? h("p", "demo-muted", "Photo evidence is advisory. Inspect the EvidenceStore node to see which records it contains.") : null
  ].filter(Boolean);
}
