"""Extract structured facts and metadata from the supported claim documents."""

import re
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


class Policy(BaseModel):
    policy_id: Text
    coverage: list[Text]
    deductible_eur: Money
    effective_from: date | None = None
    effective_to: date | None = None

    @field_validator("coverage", mode="before")
    @classmethod
    def normalize_coverage(cls, value):
        if isinstance(value, str):
            return ["collision_damage" if value == "dommages collision" else value]
        return value

    @model_validator(mode="after")
    def check_period(self):
        if self.effective_from and self.effective_to and self.effective_from > self.effective_to:
            raise ValueError("Policy start date follows its end date")
        return self


class Incident(BaseModel):
    date: date
    type: Text | None = None
    description: Text | None = None


class Attachment(BaseModel):
    path: Text
    role: Text | None = None


class Claim(BaseModel):
    claim_id: Text
    domain: Literal["auto"] = "auto"
    policy_id: Text
    incident: Incident
    estimated_amount_eur: Money
    attachments: list[Attachment]


class Estimate(BaseModel):
    reference: Text
    zone: Text
    amount_eur: Money
    quote_date: date


def extract_form(raw: dict) -> tuple[Claim, Policy | None]:
    """Normalize the standalone sample and the batch without modifying the inputs."""
    form = dict(raw)
    embedded = form.get("policy")
    policy = None
    if embedded is not None:
        if not isinstance(embedded, dict):
            raise ValueError("Expected a policy object")
        policy = Policy.model_validate(embedded)
        if form.setdefault("policy_id", policy.policy_id) != policy.policy_id:
            raise ValueError("Conflicting policy identifiers")

    if "estimated_amount_eur" not in form and isinstance(form.get("incident"), dict):
        form["estimated_amount_eur"] = form["incident"].get("estimated_amount_eur")
    attachments = form.get("attachments", form.get("documents", []))
    if not isinstance(attachments, list):
        raise ValueError("Expected an attachment list")
    form["attachments"] = [
        {"path": item} if isinstance(item, str) else item for item in attachments
    ]
    return Claim.model_validate(form), policy


def read_text(path: Path) -> str:
    """Extract embedded PDF text or read a UTF-8 document."""
    if path.suffix.lower() != ".pdf":
        return path.read_text(encoding="utf-8-sig")
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        with path.open("rb") as stream:
            reader = PdfReader(stream)
            return "\n".join(page.extract_text() or "" for page in reader.pages)
    except (PyPdfError, ValueError, TypeError, KeyError, IndexError) as error:
        raise OSError(f"Unreadable PDF {path.name}") from error


def photo_metadata(path: Path) -> dict:
    """Record image dimensions only. Damage assessment requires a separate model."""
    if path.suffix.lower() == ".svg":
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError as error:
            raise ValueError("Invalid SVG") from error
        if root.tag.split("}")[-1] != "svg":
            raise ValueError("Invalid SVG")
        return {key: root.get(key) for key in ("width", "height") if root.get(key)}

    from PIL import Image

    try:
        with Image.open(path) as image:
            image.verify()
            return {"width": image.width, "height": image.height}
    except Image.DecompressionBombError as error:
        raise ValueError("Invalid image dimensions") from error


def audio_metadata(path: Path) -> dict:
    """Extract duration without transcribing a statement."""
    from mutagen import File, MutagenError

    try:
        audio = File(path)
    except MutagenError as error:
        raise ValueError("Invalid audio") from error
    if audio is None or audio.info is None:
        raise ValueError("Unrecognized audio")
    return {"duration_seconds": round(audio.info.length, 3)}


def extract_estimate(text: str) -> Estimate:
    fields = {}
    for line in text.splitlines():
        label, separator, value = line.partition(":")
        key = label.strip().casefold()
        if separator and key in {
            "reference",
            "référence",
            "zone",
            "montant total ttc",
            "date du devis",
        }:
            if key == "référence":
                key = "reference"
            if key in fields:
                raise ValueError(f"Duplicate estimate field {key}")
            fields[key] = value.strip()

    total = fields.get("montant total ttc", "")
    match = re.fullmatch(r"(\d+(?:[.,]\d{1,2})?)\s*(?:EUR|€)", total, re.IGNORECASE)
    if not match:
        raise ValueError("Invalid or missing EUR total")
    return Estimate(
        reference=fields.get("reference", ""),
        zone=fields.get("zone", ""),
        amount_eur=Decimal(match[1].replace(",", ".")),
        quote_date=date.fromisoformat(fields.get("date du devis", "")),
    )


def read_clauses(path: Path) -> dict[str, str]:
    """Index sections headed by 'Clause C-xx' in the synthetic contract."""
    text = read_text(path)
    clauses = {}
    for section in re.split(r"^(?:##[ \t]+|(?=Clause C-\d+\b))", text, flags=re.MULTILINE):
        title, _, body = section.partition("\n")
        match = re.match(r"Clause (C-\d+)\b", title)
        if not match:
            continue
        clause_id = match[1]
        if not body.strip() or clause_id in clauses:
            raise ValueError(f"Empty or duplicate clause {clause_id}")
        clauses[clause_id] = body.strip()
    return clauses
