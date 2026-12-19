#!/usr/bin/env python3
"""Inspect locally downloaded nflverse CSVs before any data is normalized.

This utility intentionally does not download datasets or assume a license.
Supply the exact release URL and license reference in a sidecar manifest.
"""
from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

REQUIRED_METADATA = {"dataset", "release_url", "license_url", "license", "attribution"}


def inspect_csv(path: Path) -> dict:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames or []
        sample = []
        for _, row in zip(range(5), reader):
            sample.append(row)
    return {"file": path.name, "columns": headers, "sampleRowsInspected": len(sample)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_files", nargs="+", type=Path)
    parser.add_argument("--metadata", required=True, type=Path,
                        help="JSON sidecar recording the exact release and dataset license")
    parser.add_argument("--output", type=Path, default=Path("nflverse-input-audit.json"))
    args = parser.parse_args()

    metadata = json.loads(args.metadata.read_text(encoding="utf-8"))
    missing = sorted(REQUIRED_METADATA - set(metadata))
    if missing:
        raise SystemExit(f"Metadata missing required fields: {', '.join(missing)}")
    if metadata["license"] not in {"CC-BY-4.0", "CC-BY-SA-4.0", "OTHER-REVIEWED"}:
        raise SystemExit("Unknown license label. Record the exact license and review it before ingestion.")
    if metadata["license"] == "CC-BY-SA-4.0":
        raise SystemExit("CC BY-SA data requires an explicit project-level share-alike decision; excluded by default.")
    if not metadata["release_url"].startswith("https://") or not metadata["license_url"].startswith("https://"):
        raise SystemExit("Release and license references must be HTTPS URLs.")

    report = {
        "auditedAt": datetime.now(timezone.utc).isoformat(),
        "metadata": metadata,
        "files": [inspect_csv(path) for path in args.csv_files]
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print("\nThis is a schema/metadata intake check, not legal advice or proof of source-data completeness.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
