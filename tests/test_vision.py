"""Regression tests for advisory photo evidence, independent of the local model."""

import json

import pytest

from vericlaim.damage_comparison import compare_damage, parts_in
from vericlaim.evidence import EvidenceStore
from vericlaim.orchestrator import run
from vericlaim.ui import DEMO
from vericlaim.vision import Damage, PhotoAssessment, VisionUnavailable


DOOR = Damage(component="door", side="left", position="rear", severity="minor",
              visible_damage="Shallow dent and two pale scratches")


class DoorVision:
    model = "test-vision"

    def assess(self, path):
        return PhotoAssessment(findings=[DOOR])


@pytest.mark.parametrize(("text", "parts", "severity"), [
    ("Porte arrière gauche, léger enfoncement", "match", "match"),
    ("Rear door with severe scratches", "partial_match", "possible_mismatch"),
    ("Front right bumper", "possible_mismatch", "insufficient_evidence"),
    ("Collision during parking", "insufficient_evidence", "insufficient_evidence"),
    ("Left rear door near the rear wheel. The door still opens.", "match", "insufficient_evidence"),
    ("No damage to the rear bumper.", "insufficient_evidence", "insufficient_evidence"),
])
def test_comparison_uses_only_explicit_parts_and_severity(text, parts, severity):
    check = compare_damage([("ev-photo-1", DOOR)], text, "ev-form", text)
    assert (check["parts_status"], check["severity_status"]) == (parts, severity)


def test_real_files_get_schema_validated_photo_evidence_without_affecting_arbiter():
    [baseline] = run(DEMO)
    [result] = run(DEMO, vision=DoorVision())
    store = EvidenceStore(result["evidence_store"])
    assert result["decision"] == baseline["decision"]
    assert result["evidence_store"]["fraud"] == baseline["evidence_store"]["fraud"]
    photos = [e for e in store.by_id.values() if e["source_type"] == "image"]
    assert len(photos) == 2
    assert all((DEMO / fact["source_ref"]).is_file() for fact in photos)
    assert all(fact["attributes"]["findings"] == [DOOR.model_dump()] for fact in photos)
    comparison = store.document["damage_comparison"]
    for report in (comparison["claim_form"], comparison["repair_estimate"]):
        assert report["parts_status"] == "match"
        assert report["severity_status"] == "match"
        assert report["document_evidence_id"] in store.by_id
        assert all(item in store.by_id for item in report["photo_evidence_ids"])
    assert all(d["status"] == "extracted" for d in result["documents"] if d["role"] == "damage_photo")


def test_unavailable_model_preserves_photo_metadata_and_explains_missing_comparison():
    class OfflineVision:
        model = "test-vision"
        calls = 0

        def assess(self, path):
            self.calls += 1
            raise VisionUnavailable("Offline")

    vision = OfflineVision()
    [result] = run(DEMO, vision=vision)
    comparison = result["evidence_store"]["damage_comparison"]
    assert vision.calls == 1
    assert comparison["claim_form"]["parts_status"] == "insufficient_evidence"
    assert len(comparison["issues"]) == 2
    assert all(d["status"] == "vision_unavailable" and d["metadata"]
               for d in result["documents"] if d["role"] == "damage_photo")
    assert result["decision"]["eligible_amount_eur"] == 626


def test_ambiguous_or_empty_observations_do_not_claim_a_mismatch():
    blank = compare_damage([], "Damaged front bumper", "ev-form", "")
    assert blank["parts_status"] == "insufficient_evidence"
    assert parts_in("Right headlight and left rear door")
    reply = {"findings": [dict(DOOR.model_dump(), severity="total loss")]}
    with pytest.raises(ValueError):
        PhotoAssessment.model_validate_json(json.dumps(reply))


def test_normalization_drops_repeated_findings_and_explicitly_undamaged_parts():
    wheel = Damage(component="wheel", side="left", position="rear", severity="unknown",
                   visible_damage="The wheel is visible but no damage to it is evident")
    assessment = PhotoAssessment(findings=[DOOR, DOOR, wheel])
    assert assessment.findings == [DOOR]
