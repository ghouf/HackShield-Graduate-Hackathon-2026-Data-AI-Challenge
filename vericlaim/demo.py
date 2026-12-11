"""Evaluation data and a deterministic malformed-input example for the demo."""

import json
import re
from math import ceil
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

from .evidence import EvidenceStore
from .orchestrator import DATA, PACK, run


VISION_METRICS = DATA.parent / "results" / "vision-benchmark.json"


def vision_benchmark():
    if VISION_METRICS.is_file():
        return json.loads(VISION_METRICS.read_text(encoding="utf-8"))
    return None


def benchmark_photo(sample_id: str) -> Path | None:
    """Resolve only the locally staged test photos listed in the benchmark snapshot."""
    benchmark = vision_benchmark()
    if not benchmark or not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{6}", benchmark["run_id"]):
        return None
    for sample in benchmark["samples"]:
        if sample["id"] == sample_id and re.fullmatch(r"[0-9a-f]{64}", sample["sha256"]):
            return (DATA / "raw/vericlaim-vision" / benchmark["run_id"] / "dataset/images/test"
                    / (sample["sha256"] + ".jpg"))
    return None


def rejected_example():
    form = json.loads((DATA / "CLM-SYN-057/claim.json").read_text(encoding="utf-8"))
    form["claim_id"] = "CLM-ERR-001"
    form["incident"]["date"] = "2026-02-31"
    form["attachments"] = []
    with TemporaryDirectory(prefix="vericlaim-demo-") as temporary:
        directory = Path(temporary)
        (directory / "claim.json").write_text(json.dumps(form), encoding="utf-8")
        return run(directory, trace=True)


def evaluation():
    expected = json.loads((PACK / "expected-results.json").read_text(encoding="utf-8"))
    truth = {item["claim_id"]: item for item in expected}
    checks = []
    runs = run(PACK, trace=True)
    for index, row in enumerate(runs):
        decision = row.get("decision", {})
        claim_id = decision.get("claim_id") or expected[index]["claim_id"]
        wanted = truth[claim_id]
        resolved = 0
        references = decision.get("citations", [])
        if references:
            store = EvidenceStore(row["evidence_store"])
            resolved = sum(key in store.by_id or key in store.clauses for key in references)
        checks.append({
            "claim_id": claim_id,
            "actual": decision,
            "expected": wanted,
            "error": row.get("error"),
            "decision_ok": decision.get("decision") == wanted["coverage_decision"],
            "route_ok": decision.get("route") == wanted["route"],
            "risk_ok": decision.get("fraud_risk") == wanted["fraud_risk"],
            "required_citations_ok": set(wanted["required_citations"]) <= set(references),
            "citations_resolved": resolved,
            "citation_count": len(references),
            "elapsed_ms": row["execution"]["elapsed_ms"],
        })
    rejection = rejected_example()[0]
    durations = sorted(check["elapsed_ms"] for check in checks)
    return {
        "checks": checks,
        "error_probe": {"ok": rejection.get("error") == "invalid_input", "error": rejection.get("error")},
        "latency": {"mean_ms": mean(durations), "p95_ms": durations[ceil(0.95 * len(durations)) - 1],
                    "shared_ms": runs[0]["execution"]["shared_ms"], "n": len(durations)},
        "vision": vision_benchmark(),
    }
