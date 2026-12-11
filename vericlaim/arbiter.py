"""Coverage rules for the supplied synthetic contract. No access to raw files."""

from decimal import Decimal

from .evidence import EvidenceStore
from .extractors import Estimate, Incident, Policy


FRAUD_REVIEW_THRESHOLD = 0.5


def arbitrate(store: EvidenceStore) -> dict:
    facts = store.by_id
    form = facts["ev-form"]["attributes"]
    incident = Incident.model_validate(form["incident"])
    fraud = store.document["fraud"]
    citations = ["ev-form"]

    def result(
        coverage: str,
        route: str,
        risk: str,
        clauses: list[str],
        explanation: str,
        amount: Decimal | None = None,
    ) -> dict:
        references = citations + clauses
        store.validate_citations(references)
        return {
            "claim_id": store.document["claim_id"],
            "decision": coverage,
            "route": route,
            "fraud_risk": risk,
            "fraud_score": fraud["score"],
            "fraud_signals": fraud["signals"],
            "eligible_amount_eur": float(amount) if amount is not None else None,
            "citations": references,
            "confidence": 0.0 if coverage == "undetermined" else 1.0,
            "needs_human_review": route != "automatic",
            "explanation": explanation,
        }

    def review(reason: str) -> dict:
        return result("undetermined", "human_review", "unknown", ["C-03"], reason)

    if "ev-policy" not in facts:
        citations.append("ev-policy-status")
        return review(facts["ev-policy-status"]["claim"])

    citations.append("ev-policy")
    policy = Policy.model_validate(facts["ev-policy"]["attributes"])
    if policy.policy_id != form["policy_id"]:
        raise ValueError("Policy evidence belongs to a different policy")
    if not incident.description or incident.type not in {"collision", "mechanical_failure"}:
        return review("An incident description and a supported incident type are required.")
    if incident.type == "mechanical_failure":
        return result(
            "not_covered",
            "automatic",
            "low",
            ["C-02"],
            "Mechanical failure without a collision is excluded under C-02.",
        )

    if "ev-estimate" not in facts:
        citations.append("ev-estimate-status")
        return review(facts["ev-estimate-status"]["claim"])
    citations.append("ev-estimate")
    quote = Estimate.model_validate(facts["ev-estimate"]["attributes"])
    if fraud["score"] >= FRAUD_REVIEW_THRESHOLD:
        return result(
            "undetermined",
            "fraud_review",
            "high",
            ["C-01", "C-04"],
            "Material discrepancies require investigation under C-04. "
            + " ".join(fraud["signals"]),
        )
    if not policy.effective_from or not policy.effective_to:
        return review("The policy period could not be verified.")
    if not policy.effective_from <= incident.date <= policy.effective_to:
        return result(
            "not_covered",
            "automatic",
            "low",
            ["C-01"],
            "The collision occurred outside the policy period.",
        )
    if "collision_damage" not in policy.coverage:
        return result(
            "not_covered",
            "automatic",
            "low",
            ["C-01"],
            "The policy does not include collision damage coverage.",
        )

    eligible = max(Decimal("0"), quote.amount_eur - policy.deductible_eur)
    return result(
        "covered",
        "automatic",
        "low",
        ["C-01", "C-05"],
        f"Covered collision under C-01. Estimate {quote.amount_eur} EUR, "
        f"deductible {policy.deductible_eur} EUR under C-05, eligible {eligible} EUR.",
        eligible,
    )
