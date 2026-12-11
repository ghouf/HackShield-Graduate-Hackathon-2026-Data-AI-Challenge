"""Identify dossier files before dispatch. A file extension alone cannot identify a claim."""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from .extractors import Claim, read_text


PHOTO_FORMATS = {"svg", "jpg", "jpeg", "png", "webp"}
AUDIO_FORMATS = {"wav", "mp3", "flac", "ogg", "m4a"}
REFERENCE_FILES = {"expected-results.json", "expected-evidence-store.json"}
SHARED_ROLES = {"claim_form", "insurance_policy", "contract", "evaluation_reference"}


@dataclass(frozen=True)
class Document:
    path: Path
    role: str

    @property
    def format(self) -> str:
        return self.path.suffix.lower().lstrip(".")

    def relative_name(self, folder: Path) -> str:
        try:
            return Path(os.path.relpath(self.path, folder)).as_posix()
        except ValueError:  # Explicit policy or contract on another Windows drive.
            return self.path.as_posix()

    def report(self, folder: Path, status: str, **details) -> dict:
        return {
            "path": self.relative_name(folder),
            "role": self.role,
            "format": self.format,
            "status": status,
            **details,
        }


def json_role(path: Path) -> str:
    """Inspect business fields, ignoring reports and evaluation labels."""
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError, OSError):
        value = None
    records = value if isinstance(value, list) else [value]
    if records and all(
        isinstance(item, dict)
        and (
            {"decision", "evidence_store"} <= item.keys()
            or {"source_ref", "error", "reason"} <= item.keys()
        )
        for item in records
    ):
        return "generated_report"
    for item in records:
        if not isinstance(item, dict):
            continue
        if "incident" in item and "claim_id" in item:
            return "claim_form"
        if "policy_id" in item and "coverage" in item and "claim_id" not in item:
            return "insurance_policy"
    # Let the dedicated validator report malformed files with standard names.
    if path.stem.lower() in {"claim", "claims", "claim-form", "claim_form"}:
        return "claim_form"
    if path.stem.lower() in {"policy", "policies"}:
        return "insurance_policy"
    return "unknown"


def identify(path: Path) -> Document:
    if path.name.lower() in REFERENCE_FILES:
        return Document(path, "evaluation_reference")
    fmt = path.suffix.lower().lstrip(".")
    if fmt == "json":
        return Document(path, json_role(path))
    if fmt in PHOTO_FORMATS:
        return Document(path, "damage_photo")
    if fmt in AUDIO_FORMATS:
        return Document(path, "audio_statement")

    words = set(re.findall(r"[a-z]+", path.stem.lower()))
    if fmt in {"txt", "pdf", "md"}:
        try:
            text = read_text(path)
        except (OSError, UnicodeError):
            text = ""
        if re.search(r"^(?:##\s+)?Clause C-\d+\b", text, re.MULTILINE):
            return Document(path, "contract")
        if re.search(r"^(?:Montant total TTC|Date du devis)\s*:", text, re.I | re.M):
            return Document(path, "repair_estimate")
    if words & {"devis", "estimate", "quote"}:
        return Document(path, "repair_estimate")
    if fmt in {"txt", "md", "pdf"} and words & {"contract", "contrat", "policy"}:
        return Document(path, "contract")
    return Document(path, "unknown")


def scan_folder(folder: Path) -> dict[Path, Document]:
    """Walk one dossier in stable order, without following links outside it."""
    documents = {}
    for current, dirs, files in os.walk(folder):
        base = Path(current)
        dirs[:] = sorted(
            name
            for name in dirs
            if not name.startswith(".") and (base / name).resolve().is_relative_to(folder)
        )
        for name in sorted(files):
            path = base / name
            if name.startswith(".") or not path.resolve().is_relative_to(folder):
                continue
            if path.is_file():
                doc = identify(path)
                if doc.role != "generated_report":
                    documents[path] = doc
    return documents


def select_file(documents: dict[Path, Document], role: str) -> Path | None:
    candidates = [doc.path for doc in documents.values() if doc.role == role]
    if len(candidates) > 1:
        names = ", ".join(str(path) for path in candidates)
        raise ValueError(f"Multiple files for {role}: {names}")
    return candidates[0] if candidates else None


@dataclass
class Dossier:
    """Folder inventory and input paths shared by the claims in a single run."""

    form: Path
    policies: Path | None
    contract: Path
    folder: Path
    allowed_root: Path
    files: dict[Path, Document] | None

    def attachments(self, claim: Claim, batch: bool) -> dict[Path, Document]:
        # A batch must never inherit another claim's unlisted documents.
        available = self.files or {}
        selected = {
            path: doc
            for path, doc in available.items()
            if not batch and doc.role not in SHARED_ROLES
        }
        for attachment in claim.attachments:
            # Reject network shares and drive paths before resolving them on Windows.
            candidate = PureWindowsPath(attachment.path)
            if candidate.anchor or ":" in attachment.path or candidate.is_reserved():
                raise ValueError(f"Use a relative path inside the claim folder: {attachment.path}")
            path = (self.form.parent / attachment.path).resolve()
            if not path.is_relative_to(self.allowed_root):
                raise ValueError(f"Attachment outside the input directory: {attachment.path}")
            doc = available.get(path) or identify(path)
            if doc.role in SHARED_ROLES or doc.role == "generated_report":
                continue
            if attachment.role:
                doc = Document(path, attachment.role)
            elif doc.role == "unknown" and doc.format in {"txt", "pdf"} and not path.is_file():
                doc = Document(path, "repair_estimate")
            selected[path] = doc
        return selected

    def inventory(self) -> list[dict] | None:
        if self.files is None:
            return None
        selected = {self.form, self.policies, self.contract}
        entries = []
        for path, doc in self.files.items():
            if doc.role not in SHARED_ROLES:
                continue
            if doc.role == "evaluation_reference":
                status = "ignored"
            else:
                status = "extracted" if path in selected else "overridden"
            entries.append(doc.report(self.folder, status))
        return entries
