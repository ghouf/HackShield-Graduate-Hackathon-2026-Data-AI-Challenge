"""Compare model observations with named parts and explicit severity in documents."""

from dataclasses import dataclass
import re
import unicodedata

from .vision import Damage, Severity


# Keep compound terms ahead of their component words.
PART_PATTERN = re.compile(
    r"\b(?P<rocker_panel>rocker panels?|bas de caisse|side skirts?)"
    r"|\b(?P<quarter_panel>quarter panels?|ailes? arrieres?)"
    r"|\b(?P<bumper>bumpers?|pare[\s-]+chocs?)"
    r"|\b(?P<door>doors?|portieres?|portes?)"
    r"|\b(?P<fender>fenders?|ailes?)"
    r"|\b(?P<hood>hood|bonnet|capot)"
    r"|\b(?P<trunk>trunk|boot lid|tailgate|hayon|coffre)"
    r"|\b(?P<roof>roof|toit)"
    r"|\b(?P<mirror>side mirrors?|mirrors?|retroviseurs?)"
    r"|\b(?P<tail_light>tail\s?lights?|feux? arrieres?)"
    r"|\b(?P<headlight>head\s?lights?|phares?|optiques? avant)"
    r"|\b(?P<windshield>windshield|windscreen|pare[\s-]+brise)"
    r"|\b(?P<wheel>wheels?|jantes?|roues?)\b"
)
QUALIFIER = r"(?:left|right|front|rear|gauche|droite?|avant|arrieres?)"
SIDES = {"left": "left", "gauche": "left", "right": "right", "droit": "right", "droite": "right"}
POSITIONS = {"front": "front", "avant": "front", "rear": "rear", "arriere": "rear", "arrieres": "rear"}
CONTEXT_ONLY = re.compile(
    r"(?:\b(?:ahead of|in front of|behind|next to|near|devant|derriere|pres de|a cote de)\b|\bno\b|\baucun[e]?\b)"
    r"(?:\s+(?:the|a|an|of|la|le|les|des|de|du|on|to|damage|sur|dommages?|l'|d'))*\s*$"
)
SEVERITY = {
    "minor": r"minor|shallow|light|superficial|leger(?:e)?s?|superficiel(?:le)?s?",
    "moderate": r"moderate|modere(?:e)?s?",
    "severe": r"severe|major|sever(?:e|es|s)?|majeur(?:e)?s?|important(?:e)?s?",
}
DAMAGE_NOUN = r"damage|dents?|scuffs?|scrapes?|scratches|cracks?|dommages?|degats?|enfoncements?|rayures?|deformations?|fissures?"


@dataclass(frozen=True)
class Part:
    component: str
    side: str = "unknown"
    position: str = "unknown"

    @property
    def label(self) -> str:
        return " ".join(value.replace("_", " ") for value in (self.side, self.position, self.component)
                        if value != "unknown")

    def overlaps(self, other: "Part") -> bool:
        return self.component == other.component and all(
            a == b or "unknown" in (a, b)
            for a, b in [(self.side, other.side), (self.position, other.position)]
        )


def normalized(text: str) -> str:
    return "".join(char for char in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(char))


def parts_in(text: str) -> list[Part]:
    parts = []
    source = normalized(text)
    for match in PART_PATTERN.finditer(source):
        if match.end() < len(source) and source[match.end()].isalnum():
            continue
        prefix = source[:match.start()]
        suffix = source[match.end():]
        qualifiers_before = re.search(rf"((?:\b{QUALIFIER}[\s-]+){{1,2}})$", prefix)
        context = prefix[:qualifiers_before.start()] if qualifiers_before else prefix
        if CONTEXT_ONLY.search(context):
            continue
        qualifiers_after = re.match(rf"((?:[\s-]+{QUALIFIER}\b){{1,2}})", suffix)
        qualifiers = re.findall(rf"\b{QUALIFIER}\b", (qualifiers_before[0] if qualifiers_before else "")
                                + " " + match[0] + " " + (qualifiers_after[0] if qualifiers_after else ""))
        side = next((SIDES[word] for word in qualifiers if word in SIDES), "unknown")
        position = next((POSITIONS[word] for word in qualifiers if word in POSITIONS), "unknown")
        parts.append(Part(match.lastgroup, side, position))
    # A later "the door" often refers to a previously named left rear door.
    return [
        part for part in dict.fromkeys(parts)
        if not any(
            part != other and part.overlaps(other)
            and (part.side == other.side or part.side == "unknown")
            and (part.position == other.position or part.position == "unknown")
            for other in parts
        )
    ]


def explicit_severity(text: str) -> str | None:
    source = normalized(text)
    levels = [
        level for level, words in SEVERITY.items()
        if re.search(rf"\b(?:(?:{words})\s+(?:{DAMAGE_NOUN})|(?:{DAMAGE_NOUN})\s+(?:{words}))\b", source)
    ]
    return levels[0] if len(levels) == 1 else None


def compare_damage(
    photos: list[tuple[str, Damage]], document_text: str, document_id: str,
    severity_text: str,
) -> dict:
    documented = parts_in(document_text)
    observed = [
        (evidence_id, Part(item.component, item.side, item.position), item.severity)
        for evidence_id, item in photos if item.component != "other"
    ]
    matches = [(obs, doc) for _, obs, _ in observed for doc in documented if obs.overlaps(doc)]
    if not observed or not documented:
        status = "insufficient_evidence"
    elif not matches:
        status = "possible_mismatch"
    elif {obs for _, obs, _ in observed} == set(documented):
        status = "match"
    else:
        status = "partial_match"

    document_severity = explicit_severity(severity_text) if len(documented) == 1 else None
    photo_severities: set[Severity] = {
        severity for _, obs, severity in observed
        if severity != "unknown" and any(obs.overlaps(doc) for doc in documented)
    }
    severity_status = "insufficient_evidence"
    if document_severity and photo_severities:
        if photo_severities == {document_severity}:
            severity_status = "match"
        elif document_severity not in photo_severities:
            severity_status = "possible_mismatch"
        else:
            severity_status = "partial_match"

    return {
        "parts_status": status,
        "severity_status": severity_status,
        "photo_parts": sorted({obs.label for _, obs, _ in observed}),
        "document_parts": sorted({doc.label for doc in documented}),
        "photo_severities": sorted(photo_severities),
        "document_severity": document_severity,
        "photo_evidence_ids": sorted({evidence_id for evidence_id, _, _ in observed}),
        "document_evidence_id": document_id,
    }
