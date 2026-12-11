"""Deterministic dispatch, cross-checks, and collection of contract evidence."""

import json
from decimal import Decimal
from pathlib import Path

from .arbiter import FRAUD_REVIEW_THRESHOLD, arbitrate
from .damage_comparison import compare_damage
from .evidence import CitationError, EvidenceStore, evidence
from .execution import Execution
from .extractors import (
    Claim,
    Estimate,
    Policy,
    audio_metadata,
    extract_estimate,
    extract_form,
    photo_metadata,
    read_clauses,
    read_text,
)
from .routing import AUDIO_FORMATS, PHOTO_FORMATS, Document, Dossier, scan_folder, select_file
from .vision import Damage, InvalidAssessment, OllamaVision, RASTER_FORMATS, VisionUnavailable


DATA = Path(__file__).resolve().parents[1] / "data"
PACK = DATA / "synthetic-dataset"
CONTRACT = PACK / "contracts/auto-policy-synthetic.md"
MATERIAL_DIFFERENCE = Decimal("0.25")
SIGNAL_WEIGHT = 0.5


def fraud_rules() -> dict[str, float]:
    return {
        "amount_ratio": float(MATERIAL_DIFFERENCE),
        "weight": SIGNAL_WEIGHT,
        "threshold": FRAUD_REVIEW_THRESHOLD,
    }


def locate_inputs(path: Path, policies: Path | None, contract: Path | None) -> Dossier:
    path = path.resolve()
    files = None
    if path.is_dir():
        folder = path
        files = scan_folder(folder)
        form = select_file(files, "claim_form")
        if form is None:
            raise ValueError(f"No JSON claim form found in {folder}")
        policies = policies or select_file(files, "insurance_policy")
        contract = contract or select_file(files, "contract")
    else:
        if path.suffix.lower() != ".json":
            raise ValueError("Expected a claim directory, JSON form or array")
        form = path
        folder = path.parent
        local = folder / "policies.json"
        if policies is None and local.is_file():
            policies = local

    contract = (contract or CONTRACT).resolve()
    if contract.suffix.lower() not in {".md", ".pdf", ".txt"}:
        raise ValueError(f"Unsupported contract format: {contract.name}")
    # The original dataset references ../sample-claim/ from its claims array.
    allowed_root = DATA if folder == PACK else folder
    return Dossier(
        form, policies.resolve() if policies else None, contract, folder, allowed_root, files
    )


def read_policies(path: Path) -> dict[str, tuple[Policy, str]]:
    records = json.loads(path.read_text(encoding="utf-8-sig"))
    batch = isinstance(records, list)
    if not batch:
        records = [records]
    policies = {}
    for index, record in enumerate(records):
        policy = Policy.model_validate(record)
        if policy.policy_id in policies:
            raise ValueError(f"Duplicate policy {policy.policy_id}")
        reference = f"{path.name}#/{index}" if batch else f"{path.name}#"
        policies[policy.policy_id] = policy, reference
    return policies


def read_estimate(
    documents: list[Document], folder: Path, form_ref: str
) -> tuple[Estimate | None, dict, str]:
    """Consume only documents routed to the estimate extractor."""

    def failure(state: str, reason: str) -> tuple[None, dict, str]:
        return None, evidence(
            "ev-estimate-status", "form", form_ref + "/attachments", reason, state=state
        ), ""

    if not documents:
        return failure("missing_estimate", "The repair estimate is missing.")
    if len(documents) > 1:
        return failure("invalid_input", "Multiple repair estimates require manual selection.")

    document = documents[0]
    if document.format not in {"txt", "pdf"}:
        return failure("invalid_input", "Unsupported repair document format.")
    try:
        text = read_text(document.path)
    except FileNotFoundError:
        return failure("missing_estimate", "The listed repair estimate is missing.")
    except (OSError, UnicodeError):
        return failure("low_quality", "The repair estimate could not be read.")
    if not text.strip():
        return failure("low_quality", "The repair estimate has no readable text.")
    try:
        quote = extract_estimate(text)
    except ValueError:
        return failure("extraction_failed", "The repair estimate has invalid or incomplete fields.")

    # The starter schema uses 'pdf' for document evidence, including the TXT stand-in.
    return quote, evidence(
        "ev-estimate",
        "pdf",
        document.relative_name(folder),
        f"Estimate {quote.reference} dated {quote.quote_date} totals {quote.amount_eur} EUR.",
        **quote.model_dump(mode="json"),
    ), text


def route_attachments(
    files: dict[Path, Document],
    folder: Path,
    form_ref: str,
    report: list[dict] | None,
) -> tuple[Estimate | None, dict, str]:
    """Collect ancillary metadata in the report and pass quote facts to the arbiter."""
    estimates = [doc for doc in files.values() if doc.role == "repair_estimate"]
    quote, fact, text = read_estimate(estimates, folder, form_ref)
    if report is not None:
        for doc in files.values():
            if doc.role == "repair_estimate":
                status = "extracted" if quote else fact["attributes"]["state"]
                report.append(doc.report(folder, status))
            elif doc.role == "damage_photo" and doc.format in PHOTO_FORMATS:
                report.append(media_report(doc, folder, photo_metadata))
            elif doc.role == "audio_statement" and doc.format in AUDIO_FORMATS:
                report.append(media_report(doc, folder, audio_metadata))
            else:
                status = (
                    "ignored" if doc.role in {"evaluation_reference", "unknown"} else "unsupported"
                )
                report.append(doc.report(folder, status))
    return quote, fact, text


def media_report(doc: Document, folder: Path, extractor) -> dict:
    try:
        metadata = extractor(doc.path)
    except FileNotFoundError:
        return doc.report(folder, "missing")
    except (OSError, ValueError, SyntaxError):
        return doc.report(folder, "low_quality")
    return doc.report(folder, "metadata_only", metadata=metadata)


def analyze_photos(
    files: dict[Path, Document], folder: Path, report: list[dict] | None, vision: OllamaVision,
) -> tuple[list[dict], list[tuple[str, Damage]], list[str]]:
    rows = {row["path"]: row for row in report or []}
    facts = []
    observations = []
    issues = []
    unavailable = None
    photos = sorted((doc for doc in files.values() if doc.role == "damage_photo"), key=lambda doc: doc.path)
    for index, doc in enumerate(photos, start=1):
        path = doc.relative_name(folder)
        row = rows.get(path)
        if row is None:
            row = media_report(doc, folder, photo_metadata)
        if row["status"] != "metadata_only":
            issues.append(f"{path}: photo missing or unreadable.")
            continue
        if doc.format not in RASTER_FORMATS:
            issues.append(f"{path}: visual analysis requires a JPG, PNG or WebP photo.")
            continue
        row["extractor"] = vision.model
        try:
            if unavailable:
                raise VisionUnavailable(unavailable)
            assessment = vision.assess(doc.path)
        except VisionUnavailable as error:
            unavailable = str(error)
            row.update(status="vision_unavailable", detail=unavailable)
            issues.append(f"{path}: {unavailable}")
            continue
        except (InvalidAssessment, OSError, ValueError, SyntaxError):
            detail = "The photo could not be assessed or the model returned invalid fields."
            row.update(status="vision_failed", detail=detail)
            issues.append(f"{path}: {detail}")
            continue
        evidence_id = f"ev-photo-{index}"
        row["status"] = "extracted"
        observation = "; ".join(item.visible_damage for item in assessment.findings)
        fact = evidence(
            evidence_id, "image", path, observation or "The model identified no visible damage in this view.",
            model=vision.model, findings=assessment.model_dump(mode="json")["findings"],
        )
        # Required by the EvidenceStore schema. This is an advisory weight, not a probability.
        fact["confidence"] = 0.5
        facts.append(fact)
        observations.extend((evidence_id, item) for item in assessment.findings)
    return facts, observations, issues


def cross_check(claim: Claim, quote: Estimate | None) -> tuple[list[str], list[dict]]:
    discrepancy_by_rule = {}
    if quote is not None:
        if quote.quote_date < claim.incident.date:
            discrepancy_by_rule["date"] = f"Quote date {quote.quote_date} precedes incident date {claim.incident.date}."
        difference = abs(claim.estimated_amount_eur - quote.amount_eur)
        if difference and difference >= quote.amount_eur * MATERIAL_DIFFERENCE:
            discrepancy_by_rule["amount"] = (
                f"Declared {claim.estimated_amount_eur} EUR versus quoted {quote.amount_eur} EUR."
            )
    reason = None
    if claim.incident.type != "collision":
        reason = "not_collision"
    elif quote is None:
        reason = "missing_estimate"
    checks = []
    for key in ("date", "amount"):
        discrepancy = discrepancy_by_rule.get(key)
        trigger = bool(discrepancy and not reason)
        checks.append({
            "id": key,
            "status": "skipped" if reason else "triggered" if trigger else "clear",
            "points": SIGNAL_WEIGHT if trigger else 0,
            "reason": reason,
            "detail": discrepancy,
            "evidence_ids": ["ev-form", "ev-estimate" if quote else "ev-estimate-status"],
        })
    return list(discrepancy_by_rule.values()), checks


def build_store(
    raw: dict,
    form_ref: str,
    dossier: Dossier,
    policies: dict,
    clauses: dict,
    batch: bool,
    report: list[dict] | None,
    vision: OllamaVision | None = None,
    execution: Execution | None = None,
) -> EvidenceStore:
    execution = execution or Execution(False)

    def validated_form():
        if not isinstance(raw, dict):
            raise ValueError("Expected a claim object")
        return extract_form(raw)

    claim, embedded = execution.measure("form", validated_form)
    incident = claim.incident
    facts = [
        evidence(
            "ev-form",
            "form",
            form_ref,
            f"{incident.type or 'Unspecified incident'} on {incident.date}, "
            f"declared amount {claim.estimated_amount_eur} EUR. "
            f"{incident.description or ''}".strip(),
            incident=incident.model_dump(mode="json"),
            policy_id=claim.policy_id,
            estimated_amount_eur=str(claim.estimated_amount_eur),
        )
    ]
    policy, policy_ref = policies.get(claim.policy_id, (None, form_ref + "/policy_id"))
    if embedded is not None:
        policy, policy_ref = embedded, form_ref + "/policy"
    if policy:
        facts.append(
            evidence(
                "ev-policy",
                "contract",
                policy_ref,
                f"Policy {policy.policy_id} covers {', '.join(policy.coverage)} "
                f"from {policy.effective_from or 'unknown'} to {policy.effective_to or 'unknown'}, "
                f"deductible {policy.deductible_eur} EUR.",
                **policy.model_dump(mode="json"),
            )
        )
    else:
        facts.append(
            evidence(
                "ev-policy-status", "form", policy_ref, f"No policy found for {claim.policy_id}."
            )
        )

    files = execution.measure("dispatch", dossier.attachments, claim, batch)
    quote, document, quote_text = execution.measure(
        "documents", route_attachments, files, dossier.folder, form_ref, report
    )
    execution.annotate("documents", "ok" if quote else "warning", evidence_id=document["evidence_id"])
    facts.append(document)
    discrepancies, execution.fraud_checks = execution.measure("fraud", cross_check, claim, quote)
    execution.annotate("fraud", "warning" if any(check["points"] for check in execution.fraud_checks) else "ok")
    issues = discrepancies.copy()
    # C-02 excludes a non-collision mechanical failure independently of a repair quote.
    # Retain any quote discrepancies for audit, but only score them for collisions.
    signals = discrepancies if incident.type == "collision" else []
    if quote is None:
        issues.append(document["claim"])
    if not incident.type or not incident.description:
        issues.append("Incident type or description is missing.")
    if policy is None or not policy.effective_from or not policy.effective_to:
        issues.append("The policy period could not be verified.")

    relevant = ["C-03"]
    if incident.type == "mechanical_failure":
        relevant.append("C-02")
    elif incident.type == "collision":
        relevant.extend(["C-01", "C-04", "C-05"])
    for key in relevant:
        if key in clauses:
            facts.append(
                evidence(
                    f"ev-clause-{key.lower()}",
                    "contract",
                    f"{dossier.contract.name}#{key}",
                    clauses[key],
                    clause_id=key,
                )
            )

    status = "ambiguous" if issues else "consistent"
    if discrepancies:
        status = "inconsistent"
    store = {
        "claim_id": claim.claim_id,
        "domain": claim.domain,
        "evidences": facts,
        "fraud": {"score": SIGNAL_WEIGHT * len(signals), "signals": signals},
        "consistency": {"status": status, "issues": issues},
    }
    if vision and any(doc.role == "damage_photo" for doc in files.values()):
        photo_facts, observations, photo_issues = execution.measure(
            "vision", analyze_photos, files, dossier.folder, report, vision
        )
        execution.annotate("vision", "warning" if photo_issues else "ok")
        facts.extend(photo_facts)
        description = incident.description or ""
        store["damage_comparison"] = {
            "model": vision.model,
            "claim_form": compare_damage(observations, description, "ev-form", description),
            "repair_estimate": compare_damage(
                observations, quote.zone if quote else "", document["evidence_id"], quote_text
            ),
            "issues": photo_issues,
        }
    return execution.measure("evidence", EvidenceStore, store)


def run(
    claims_path: Path = PACK / "claims.json",
    policies_path: Path | None = None,
    contract_path: Path | None = None,
    *,
    vision: OllamaVision | None = None,
    trace: bool = False,
) -> list[dict]:
    """Process a dossier directory, a JSON form, or the existing JSON batch."""
    shared = Execution(trace)
    dossier = shared.measure("discover", locate_inputs, claims_path, policies_path, contract_path)
    return process(dossier, vision=vision, trace=trace, shared=shared)


def process(
    dossier: Dossier, *, vision: OllamaVision | None = None, trace: bool = False, shared: Execution | None = None,
) -> list[dict]:
    shared = shared or Execution(trace)

    def load_sources():
        return (
            json.loads(dossier.form.read_text(encoding="utf-8-sig")),
            read_policies(dossier.policies) if dossier.policies else {},
            read_clauses(dossier.contract),
        )

    records, policies, clauses = shared.measure("sources", load_sources)
    batch = isinstance(records, list)
    if not batch:
        records = [records]
    if not records:
        raise ValueError("Empty claim batch")
    for stage in shared.stages:
        stage["shared"] = True

    results = []
    form_name = dossier.form.relative_to(dossier.folder).as_posix()
    for index, raw in enumerate(records):
        execution = Execution(trace, shared.stages)
        form_ref = form_name + (f"#/{index}" if batch else "#")
        report = dossier.inventory()
        try:
            store = build_store(raw, form_ref, dossier, policies, clauses, len(records) > 1, report, vision, execution)
            decision = execution.measure("decision", arbitrate, store)
            result = {"decision": decision, "evidence_store": store.document}
        except ValueError as error:
            state = "citation_invalid" if isinstance(error, CitationError) else "invalid_input"
            result = {"source_ref": form_ref, "error": state, "reason": str(error)}
        if report is not None:
            result["documents"] = sorted(report, key=lambda item: item["path"])
        if trace:
            result["execution"] = execution.report()
            result["execution"]["rules"] = fraud_rules()
        results.append(result)
    return results
