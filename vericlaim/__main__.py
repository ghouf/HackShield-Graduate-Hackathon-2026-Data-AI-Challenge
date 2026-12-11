"""Run VeriClaim on a claim folder, one JSON form, or a JSON batch."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .orchestrator import PACK, locate_inputs, process
from .vision import OllamaVision


def write_report(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as directory:
        temporary = Path(directory) / "report.json"
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "claims",
        nargs="?",
        type=Path,
        default=PACK / "claims.json",
        help="Dossier directory or JSON form/batch",
    )
    parser.add_argument("--policies", type=Path, help="Defaults to policies.json beside the forms")
    parser.add_argument("--contract", type=Path, help="Override the discovered or default contract")
    parser.add_argument("--output", type=Path, help="Save the full JSON report and print a summary")
    parser.add_argument("--vision", action="store_true", help="Analyze damage photos with local Ollama")
    args = parser.parse_args()
    try:
        dossier = locate_inputs(args.claims, args.policies, args.contract)
        results = process(dossier, vision=OllamaVision() if args.vision else None)
        report = json.dumps(results, indent=2, allow_nan=False) + "\n"
        if args.output:
            inputs = {dossier.form, dossier.policies, dossier.contract}
            if dossier.files is not None:
                inputs.update(path.resolve() for path in dossier.files)
                inputs.update(
                    (dossier.folder / doc["path"]).resolve()
                    for row in results
                    for doc in row["documents"]
                )
            if args.output.resolve() in inputs:
                parser.error("Choose an output path distinct from the input files")
            write_report(args.output, report)
            for case in results:
                if "error" in case:
                    print(case["source_ref"], case["error"], case["reason"], file=sys.stderr)
                    continue
                decision = case["decision"]
                print(
                    decision["claim_id"],
                    decision["decision"],
                    decision["route"],
                    decision["fraud_risk"],
                    decision["explanation"],
                    sep=" | ",
                )
        else:
            sys.stdout.write(report)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    return int(any("error" in case for case in results))


if __name__ == "__main__":
    sys.exit(main())
