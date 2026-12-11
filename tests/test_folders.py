import json
import sys
import wave
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfWriter

from vericlaim.__main__ import main
from vericlaim.orchestrator import CONTRACT, DATA, PACK, run


QUOTE = DATA / "sample-claim/repair-estimate.txt"


def documents(row):
    paths = {doc["path"]: doc for doc in row["documents"]}
    assert len(paths) == len(row["documents"])
    return paths


@pytest.fixture
def dossier(tmp_path):
    claim = json.loads((PACK / "claims.json").read_text(encoding="utf-8"))[0]
    claim.pop("attachments")
    policy = json.loads((PACK / "policies.json").read_text(encoding="utf-8"))[0]
    (tmp_path / "declaration.JSON").write_text(json.dumps(claim), encoding="utf-8")
    (tmp_path / "coverage.json").write_text(json.dumps(policy), encoding="utf-8")
    (tmp_path / "garage.TXT").write_bytes(QUOTE.read_bytes())
    return tmp_path


@pytest.mark.parametrize(
    "folder, filename", [(DATA / "sample-claim", "claim.json"), (PACK, "claims.json")]
)
def test_folder_and_legacy_file_agree(folder, filename, monkeypatch):
    original = Path.read_text

    def forbid_labels(path, *args, **kwargs):
        assert not path.name.startswith("expected-")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", forbid_labels)
    rows = run(folder)
    assert [{k: row[k] for k in ("decision", "evidence_store")} for row in rows] == run(
        folder / filename
    )
    first = documents(rows[0])
    assert first[filename]["role"] == "claim_form"
    assert all(
        doc["status"] == "ignored" for name, doc in first.items() if name.startswith("expected-")
    )
    if folder == PACK:
        assert first["contracts/auto-policy-synthetic.md"]["role"] == "contract"
        assert all(doc["role"] != "repair_estimate" for doc in rows[1]["documents"])
    else:
        assert first["repair-estimate.txt"]["format"] == "txt"
        assert first["damage-front-bumper.svg"]["status"] == "metadata_only"


def test_automatic_discovery_and_cli(dossier, monkeypatch):
    (dossier / "notes.txt").write_text("Call the garage.", encoding="utf-8")
    (dossier / "misc.json").write_text('{"id": "note"}', encoding="utf-8")
    (dossier / "conditions.md").write_bytes(CONTRACT.read_bytes())
    media = dossier / "media"
    media.mkdir()
    Image.new("RGB", (8, 12)).save(media / "left.JPG")
    with wave.open(str(media / "statement.wav"), "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", ""))
        audio.writeframes(bytes(1600))
    output = dossier / "report.json"
    monkeypatch.setattr(sys, "argv", ["vericlaim", str(dossier), "--output", str(output)])
    assert main() == 0
    row = json.loads(output.read_text(encoding="utf-8"))[0]
    inventory = documents(row)
    assert inventory["coverage.json"]["role"] == "insurance_policy"
    assert inventory["garage.TXT"]["role"] == "repair_estimate"
    assert inventory["conditions.md"]["role"] == "contract"
    assert inventory["misc.json"]["status"] == inventory["notes.txt"]["status"] == "ignored"
    assert inventory["media/left.JPG"]["metadata"] == {"width": 8, "height": 12}
    assert inventory["media/statement.wav"]["metadata"]["duration_seconds"] == 0.1
    assert row["decision"]["eligible_amount_eur"] == 1550
    assert main() == 0
    assert json.loads(output.read_text(encoding="utf-8"))[0] == row


def test_two_estimates_require_review(dossier):
    (dossier / "quote.txt").write_bytes(QUOTE.read_bytes())
    row = run(dossier)[0]
    assert row["decision"]["route"] == "human_review"
    assert "Multiple" in row["decision"]["explanation"]
    assert documents(row)["quote.txt"]["status"] == "invalid_input"


def test_folder_requires_one_form(dossier):
    form = dossier / "declaration.JSON"
    (dossier / "empty").mkdir()
    with pytest.raises(ValueError, match="No JSON claim form"):
        run(dossier / "empty")
    (dossier / "claim.json").write_bytes(form.read_bytes())
    with pytest.raises(ValueError, match="Multiple files for claim_form"):
        run(dossier)


def test_batch_never_inherits_an_unlisted_quote(dossier):
    path = dossier / "declaration.JSON"
    first = json.loads(path.read_text(encoding="utf-8"))
    second = dict(first, claim_id="SECOND")
    first["attachments"] = ["garage.TXT", "./garage.TXT"]
    path.write_text(json.dumps([first, second]), encoding="utf-8")
    approved, incomplete = run(dossier)
    assert approved["decision"]["decision"] == "covered"
    assert incomplete["decision"]["route"] == "human_review"
    assert "garage.TXT" not in documents(incomplete)


def test_cannot_overwrite_discovered_source(dossier, monkeypatch):
    source = dossier / "garage.TXT"
    monkeypatch.setattr(sys, "argv", ["vericlaim", str(dossier), "--output", str(source)])
    with pytest.raises(SystemExit, match="2"):
        main()
    assert source.read_bytes() == QUOTE.read_bytes()


def test_contract_override(dossier):
    (dossier / "policy.md").write_text("No clauses", encoding="utf-8")
    assert run(dossier)[0]["error"] == "citation_invalid"
    row = run(dossier, contract_path=CONTRACT)[0]
    assert row["decision"]["decision"] == "covered"
    assert documents(row)["policy.md"]["status"] == "overridden"


def test_declared_role_and_unreadable_pdf(dossier):
    (dossier / "garage.TXT").rename(dossier / "notes.txt")
    (dossier / "scan.pdf").write_bytes(b"broken")
    path = dossier / "declaration.JSON"
    form = json.loads(path.read_text(encoding="utf-8"))
    form["attachments"] = [
        {"role": "supporting_note", "path": "notes.txt"},
        {"role": "repair_estimate", "path": "scan.pdf"},
    ]
    path.write_text(json.dumps(form), encoding="utf-8")
    row = run(dossier)[0]
    assert row["decision"]["route"] == "human_review"
    assert documents(row)["scan.pdf"]["status"] == "low_quality"


def test_image_only_estimate_requires_review(dossier):
    (dossier / "garage.TXT").unlink()
    pdf = PdfWriter()
    pdf.add_blank_page(width=300, height=300)
    pdf.write(dossier / "devis.pdf")
    row = run(dossier)[0]
    assert documents(row)["devis.pdf"]["status"] == "low_quality"
    assert row["decision"]["route"] == "human_review"


def test_nested_form_cannot_read_outside_dossier(dossier):
    nested = dossier / "forms"
    nested.mkdir()
    path = (dossier / "declaration.JSON").rename(nested / "claim.json")
    form = json.loads(path.read_text(encoding="utf-8"))
    form["attachments"] = ["../garage.TXT"]
    path.write_text(json.dumps(form), encoding="utf-8")
    result = run(dossier)[0]
    assert result["decision"]["decision"] == "covered"
    assert documents(result)["forms/claim.json"]["role"] == "claim_form"
    form["attachments"] = ["../../unrelated.txt"]
    path.write_text(json.dumps(form), encoding="utf-8")
    assert run(dossier)[0]["error"] == "invalid_input"
