"""Exercise the local UI request handlers without opening a network port."""

import json
from io import BytesIO
from types import SimpleNamespace

import pytest

from vericlaim.demo import benchmark_photo
from vericlaim.orchestrator import PACK, run
from vericlaim.ui import DEMO, MAX_BYTES, UPLOAD_TYPE, ClaimHandler


def request(url="/api/analyze", files=None, *, origin="http://127.0.0.1:8765", length=None):
    method = "GET" if files is None else "POST"
    body = b""
    if files is not None:
        entries = [{"path": name, "size": len(content)} for name, content in files]
        body = json.dumps(entries).encode() + b"\n" + b"".join(data for _, data in files)
    headers = (
        f"{method} {url} HTTP/1.0\r\nHost: 127.0.0.1:8765\r\nOrigin: {origin}\r\n"
        f"Content-Type: {UPLOAD_TYPE}\r\nContent-Length: {length or len(body)}\r\n\r\n"
    )
    handler = ClaimHandler.__new__(ClaimHandler)
    handler.server = SimpleNamespace(server_port=8765)
    handler.client_address = ("127.0.0.1", 1234)
    handler.rfile = BytesIO(headers.encode() + body)
    handler.wfile = BytesIO()
    handler.handle()
    head, result = handler.wfile.getvalue().split(b"\r\n\r\n", 1)
    return int(head.split()[1]), json.loads(result)


def test_upload_matches_cli_and_preserves_nested_photo_paths():
    files = [(p.relative_to(DEMO).as_posix(), p.read_bytes()) for p in DEMO.rglob("*") if p.is_file()]
    status, rows = request(files=files)
    assert status == 200
    assert rows == run(DEMO)
    assert rows[0]["decision"]["eligible_amount_eur"] == 626
    assert len(rows[0]["evidence_store"]["evidences"]) == 7
    assert sum(d["status"] == "metadata_only" for d in rows[0]["documents"]) == 2


def test_samples_are_processed_by_the_orchestrator():
    assert request("/api/demo") == (200, run(DEMO))
    assert request("/api/cases") == (200, run(PACK))


def test_demo_exposes_measured_stages_and_fraud_rule_results():
    status, rows = request("/api/cases?trace=1")
    assert status == 200
    for row in rows:
        trace = row["execution"]
        assert trace["elapsed_ms"] >= 0 and trace["shared_ms"] >= 0
        assert all(step["ms"] >= 0 for step in trace["stages"])
    assert [step["id"] for step in rows[0]["execution"]["stages"]][-2:] == ["evidence", "decision"]
    assert rows[1]["decision"]["route"] == "human_review"
    assert all(check["status"] == "skipped" for check in rows[1]["execution"]["fraud_checks"])
    assert sum(check["points"] for check in rows[2]["execution"]["fraud_checks"]) == 1
    assert rows[2]["decision"]["route"] == "fraud_review"


def test_rejection_and_evaluation_are_executable_examples():
    status, [row] = request("/api/error")
    assert status == 200 and row["error"] == "invalid_input"
    assert row["execution"]["stages"][-1]["id"] == "form"
    assert row["execution"]["stages"][-1]["status"] == "error"
    status, evaluation = request("/api/evaluation")
    assert status == 200 and evaluation["error_probe"]["ok"]
    assert len(evaluation["checks"]) == evaluation["latency"]["n"] == 4
    for check in evaluation["checks"]:
        assert check["decision_ok"] and check["route_ok"] and check["required_citations_ok"]
        assert check["citations_resolved"] == check["citation_count"] > 0


def test_vision_benchmark_exposes_saved_predictions_without_requiring_local_images():
    status, benchmark = request("/api/vision-benchmark")
    assert status == 200
    assert [(model["exact_matches"], model["paired"]) for model in benchmark["models"]] == [(22, 99), (9, 99)]
    samples = {sample["id"]: sample for sample in benchmark["samples"]}
    assert samples["model-error"]["outputs"]["Qwen"]["error"]
    assert benchmark_photo("agreement").stem == samples["agreement"]["sha256"]
    assert request("/benchmark-photo/../README.md")[0] == 404


def test_missing_estimate_stays_visible_in_the_report():
    files = [(name, (DEMO / name).read_bytes()) for name in ("claim.json", "policy.json")]
    status, (row,) = request(files=files)
    assert status == 200
    assert row["decision"]["route"] == "human_review"
    assert any(d["status"] == "missing_estimate" for d in row["documents"])


@pytest.mark.parametrize("name", ["../escape", "/absolute", "C:/file", r"nested\file", "a/../b", ".env", "CON"])
def test_unsafe_upload_paths_are_rejected(name):
    assert request(files=[(name, b"")])[0] == 400


def test_rejects_duplicate_files_invalid_forms_oversize_and_cross_origin():
    assert request(files=[("a", b""), ("a", b"")])[0] == 400
    assert request(files=[("claim.json", b"{")])[0] == 400
    assert request(files=[("notes.txt", b"")])[0] == 400
    assert request(files=[], length=MAX_BYTES + 1)[0] == 413
    assert request(files=[], origin="https://example.org")[0] == 403
    assert request("/../README.md")[0] == 404


def test_attachment_cannot_trigger_an_external_network_lookup():
    form = json.loads((DEMO / "claim.json").read_text(encoding="utf-8"))
    form["attachments"] = [r"\\external.invalid\share\estimate.pdf"]
    status, (row,) = request(files=[("claim.json", json.dumps(form).encode())])
    assert status == 200
    assert row["error"] == "invalid_input"
    assert "relative path" in row["reason"]
