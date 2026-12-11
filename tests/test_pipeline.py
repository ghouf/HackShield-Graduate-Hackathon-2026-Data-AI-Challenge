import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from vericlaim.arbiter import arbitrate
from vericlaim.evidence import SCHEMA_PATH, CitationError, EvidenceStore
from vericlaim.orchestrator import CONTRACT, DATA, PACK, run


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


EXPECTED = read_json(PACK / "expected-results.json")


@pytest.fixture
def standalone(tmp_path):
    """Copy one collision to a new ID so perturbations exercise rules, not labels."""
    form = read_json(PACK / "claims.json")[0]
    form["claim_id"] = "CLM-NEW"
    form["attachments"] = ["quote.txt"]
    path = tmp_path / "claim.json"
    path.write_text(json.dumps(form), encoding="utf-8")
    (tmp_path / "policies.json").write_bytes((PACK / "policies.json").read_bytes())
    (tmp_path / "quote.txt").write_bytes((DATA / "sample-claim/repair-estimate.txt").read_bytes())
    return path


@pytest.fixture(scope="module")
def results():
    rows = run()
    assert len(rows) == len(EXPECTED) == 4
    return {row["decision"]["claim_id"]: row for row in rows}


@pytest.mark.parametrize("expected", EXPECTED, ids=[row["claim_id"] for row in EXPECTED])
def test_synthetic_outcomes(results, expected):
    row = results[expected["claim_id"]]
    decision, store = row["decision"], row["evidence_store"]
    Draft202012Validator(read_json(SCHEMA_PATH)).validate(store)
    assert store["claim_id"] == expected["claim_id"]
    assert decision["decision"] == expected["coverage_decision"]
    assert decision["route"] == expected["route"]
    assert decision["fraud_risk"] == expected["fraud_risk"]
    assert decision["fraud_score"] == store["fraud"]["score"]
    assert decision["needs_human_review"] == (expected["route"] != "automatic")
    assert set(expected["required_citations"]) <= set(decision["citations"])
    evidence_ids = {item["evidence_id"] for item in store["evidences"]}
    contract = CONTRACT.read_text(encoding="utf-8")
    assert "ev-form" in decision["citations"]
    for key in decision["citations"]:
        if key.startswith("C-"):
            item = next(
                item for item in store["evidences"] if item["attributes"].get("clause_id") == key
            )
            assert item["source_type"] == "contract"
            assert item["claim"] in contract.split(f"## Clause {key} ")[1].split("## Clause")[0]
        else:
            assert key in evidence_ids


def test_calculations_and_shared_quote(results):
    assert results["CLM-SYN-001"]["decision"]["eligible_amount_eur"] == 1550
    suspicious = results["CLM-SYN-003"]["decision"]
    assert suspicious["eligible_amount_eur"] is None
    assert len(suspicious["fraud_signals"]) == 2
    assert "2026-11-18" in suspicious["explanation"]
    assert "9800" in suspicious["explanation"]
    excluded = results["CLM-SYN-004"]
    assert len(excluded["evidence_store"]["consistency"]["issues"]) == 2
    assert excluded["decision"]["fraud_signals"] == []


@pytest.mark.parametrize(
    ("contents", "state"),
    [
        (None, "missing_estimate"),
        (b"\xff\xfe", "low_quality"),
        (b"Montant total TTC: 1850 EUR", "extraction_failed"),
    ],
)
def test_degraded_estimate(standalone, contents, state):
    path = standalone.with_name("quote.txt")
    if contents is None:
        path.unlink()
    else:
        path.write_bytes(contents)
    row = run(standalone)[0]
    assert row["decision"]["route"] == "human_review"
    assert row["decision"]["fraud_risk"] == "unknown"
    assert "C-03" in row["decision"]["citations"]
    assert (
        EvidenceStore(row["evidence_store"]).by_id["ev-estimate-status"]["attributes"]["state"]
        == state
    )


def test_quote_changes_are_used(standalone):
    path = standalone.with_name("quote.txt")
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("1850 EUR", "1840,75 EUR"), encoding="utf-8")
    assert run(standalone)[0]["decision"]["eligible_amount_eur"] == 1540.75
    path.write_text(text.replace("2026-11-18", "2026-11-16"), encoding="utf-8")
    decision = run(standalone)[0]["decision"]
    assert decision["route"] == "fraud_review"
    assert len(decision["fraud_signals"]) == 1


def test_replay_without_source_access(standalone, monkeypatch):
    row = run(standalone)[0]
    snapshot = json.loads(json.dumps(row["evidence_store"]))

    def reject_read(*args, **kwargs):
        pytest.fail("Arbitration tried to read a file")

    monkeypatch.setattr(Path, "open", reject_read)
    monkeypatch.setattr("builtins.open", reject_read)
    assert arbitrate(EvidenceStore(snapshot)) == row["decision"]


def test_invalid_citations_and_schema(standalone):
    snapshot = run(standalone)[0]["evidence_store"]
    store = EvidenceStore(snapshot)
    for invalid in ("ev-invented", "C-99"):
        with pytest.raises(CitationError, match=invalid):
            store.validate_citations(["ev-form", "C-01", invalid])
    snapshot["evidences"][0]["confidence"] = 1.1
    with pytest.raises(ValueError, match="Invalid EvidenceStore"):
        EvidenceStore(snapshot)


def test_missing_contract_clause_rejects_only_dependent_decisions(tmp_path):
    contract = tmp_path / "contract.md"
    text = CONTRACT.read_text(encoding="utf-8").split("## Clause C-05")[0]
    contract.write_text(text, encoding="utf-8")
    first, second, third, fourth = run(contract_path=contract)
    assert first["error"] == "citation_invalid"
    assert "C-05" in first["reason"]
    assert all("decision" in row for row in (second, third, fourth))


def test_policy_period_and_deductible(standalone):
    path = standalone.with_name("policies.json")
    policies = read_json(path)
    policies[0]["deductible_eur"] = 2000
    path.write_text(json.dumps(policies), encoding="utf-8")
    assert run(standalone)[0]["decision"]["eligible_amount_eur"] == 0
    policies[0]["effective_to"] = "2026-11-16"
    path.write_text(json.dumps(policies), encoding="utf-8")
    decision = run(standalone)[0]["decision"]
    assert decision["decision"] == "not_covered"
    assert "C-01" in decision["citations"]


def test_invalid_form_does_not_stop_batch(standalone):
    form = read_json(standalone)
    invalid = dict(form, claim_id="INVALID", estimated_amount_eur=-1)
    standalone.write_text(json.dumps([invalid, form]), encoding="utf-8")
    rejected, valid = run(standalone)
    assert rejected["error"] == "invalid_input"
    assert valid["decision"]["decision"] == "covered"


def test_standalone_sample_layout():
    row = run(DATA / "sample-claim/claim.json")[0]
    facts = EvidenceStore(row["evidence_store"]).by_id
    assert facts["ev-estimate"]["attributes"]["reference"] == "DEV-001"
    assert facts["ev-policy"]["attributes"]["coverage"] == ["collision_damage"]
    assert row["decision"]["route"] == "human_review"
