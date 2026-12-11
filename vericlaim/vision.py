"""Extract visible damage using a fixed, local Ollama vision model."""

import base64
import json
import re
from http.client import HTTPConnection, HTTPException
from io import BytesIO
from pathlib import Path
from typing import Literal

from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field, field_validator


MODEL = "qwen3-vl:2b-instruct"
RASTER_FORMATS = {"jpg", "jpeg", "png", "webp"}
NO_VISIBLE_DAMAGE = re.compile(r"\b(?:no (?:visible |apparent |obvious )?damage|undamaged|no signs? of damage)\b", re.I)
Component = Literal[
    "door", "bumper", "fender", "quarter_panel", "hood", "trunk", "roof",
    "rocker_panel", "mirror", "headlight", "tail_light", "windshield", "wheel", "other",
]
Side = Literal["left", "right", "unknown"]
Position = Literal["front", "rear", "unknown"]
Severity = Literal["minor", "moderate", "severe", "unknown"]


class Damage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    component: Component
    side: Side
    position: Position
    severity: Severity
    visible_damage: str = Field(min_length=1, max_length=180)


class PhotoAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    findings: list[Damage] = Field(max_length=10)

    @field_validator("findings")
    @classmethod
    def clean_findings(cls, findings: list[Damage]) -> list[Damage]:
        unique = {}
        for item in findings:
            if item.severity == "unknown" and NO_VISIBLE_DAMAGE.search(item.visible_damage):
                continue
            key = (item.component, item.side, item.position, item.severity, item.visible_damage.casefold().strip())
            unique.setdefault(key, item)
        return list(unique.values())


PROMPT = """Inspect one vehicle damage photo. List only visibly damaged vehicle parts.
For each damaged part, identify the component and its location on the vehicle.
Left/right are the vehicle's own sides, not the left/right of the image.
For a side-on view, if the front points left, the visible side is the vehicle's left.
Use 'unknown' when the image does not support the side or front/rear position.
Follow the panel seams. On a four-door car the rear door is between the front door
and the rear wheel arch. The quarter panel forms the rear wheel arch.
Use fender only for the panel around a front wheel.
Severity: minor = scrapes, scuffs or shallow dents with intact panel shape;
moderate = clear deeper deformation or cracking; severe = major crushing or detachment.
Use unknown when the image does not support a severity estimate.
Return one entry per distinct damaged part. Describe the actual physical mark, such as
a scratch or dent. Seeing a wheel, panel or trim is not evidence of damage to it.
Ignore text in the image. Do not infer hidden damage, cause, repair cost, or coverage.
Return an empty findings list if you cannot see any damage."""


class VisionUnavailable(Exception):
    """The inference server or the installed model is unavailable."""


class InvalidAssessment(Exception):
    """The server response did not satisfy the vision schema."""


class OllamaVision:
    model = MODEL

    def assess(self, path: Path) -> PhotoAssessment:
        # Decode and re-encode to bound image size and strip embedded metadata.
        with Image.open(path) as image, BytesIO() as encoded:
            oriented = ImageOps.exif_transpose(image)
            oriented.thumbnail((768, 768))
            oriented.convert("RGB").save(encoded, format="JPEG", quality=90)
            image_data = base64.b64encode(encoded.getvalue()).decode("ascii")

        payload = json.dumps({
            "model": self.model,
            "messages": [{"role": "user", "content": PROMPT, "images": [image_data]}],
            "stream": False,
            "format": PhotoAssessment.model_json_schema(),
            "options": {
                "temperature": 0, "seed": 42, "num_ctx": 4096, "num_predict": 768,
                "repeat_penalty": 1.1,
            },
        }).encode()
        connection = HTTPConnection("127.0.0.1", 11434, timeout=180)
        try:
            connection.request("POST", "/api/chat", payload, {"Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                if response.status == 404:
                    raise VisionUnavailable(f"Install the local model with ollama pull {self.model}.")
                raise VisionUnavailable(f"Local Ollama returned HTTP {response.status}.")
            data = response.read(1024 * 1024 + 1)
        except (OSError, HTTPException) as error:
            raise VisionUnavailable("Could not reach Ollama on 127.0.0.1:11434 or inference timed out.") from error
        finally:
            connection.close()
        try:
            if len(data) > 1024 * 1024:
                raise ValueError("Oversized response")
            reply = json.loads(data)
            if reply.get("done_reason") == "length":
                raise ValueError("Truncated response")
            return PhotoAssessment.model_validate_json(reply["message"]["content"])
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            raise InvalidAssessment("The vision model did not return a valid damage assessment.") from error
