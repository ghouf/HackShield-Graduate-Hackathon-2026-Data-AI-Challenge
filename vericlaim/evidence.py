"""The JSON contract is the boundary between extraction and arbitration."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError


SCHEMA_PATH = Path(__file__).resolve().parents[1] / "contracts/evidence-store.schema.json"
VALIDATOR = Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))


class CitationError(ValueError):
    """The proposed decision lacks verifiable evidence or contract support."""


def evidence(identifier: str, source: str, source_ref: str, claim: str, **attributes) -> dict:
    return {
        "evidence_id": identifier,
        "source_type": source,
        "source_ref": source_ref,
        "claim": claim,
        "confidence": 1.0,
        "attributes": attributes,
    }


class EvidenceStore:
    """A validated snapshot that can also be reconstructed from a saved JSON run."""

    def __init__(self, document: dict):
        try:
            VALIDATOR.validate(document)
        except ValidationError as error:
            raise ValueError(
                f"Invalid EvidenceStore at {error.json_path}: {error.message}"
            ) from error

        self.document = document
        self.by_id = {}
        self.clauses = {}
        for item in document["evidences"]:
            identifier = item["evidence_id"]
            if identifier in self.by_id:
                raise ValueError(f"Duplicate evidence ID {identifier}")
            self.by_id[identifier] = item
            clause_id = item.get("attributes", {}).get("clause_id")
            if clause_id is None:
                continue
            if (
                not isinstance(clause_id, str)
                or item["source_type"] != "contract"
                or not item["claim"].strip()
                or identifier != f"ev-clause-{clause_id.lower()}"
                or clause_id in self.clauses
            ):
                raise CitationError(f"Invalid clause evidence {identifier}")
            self.clauses[clause_id] = item

    def validate_citations(self, citations: list[str]) -> None:
        """Resolve fact IDs and the contract's C-xx IDs in this claim only."""
        for key in citations:
            if key not in self.by_id and key not in self.clauses:
                raise CitationError(f"Unknown citation {key}")
        if not any(key in self.by_id for key in citations):
            raise CitationError("Missing supporting evidence")
        if not any(key in self.clauses for key in citations):
            raise CitationError("Missing contract clause")
