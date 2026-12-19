#!/usr/bin/env python3
"""Download only explicitly approved nflverse CSV assets into private local storage."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

DEFAULT_MANIFEST = Path(__file__).resolve().parents[1] / "data" / "nflverse-approved-assets.json"
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "private-data" / "nflverse"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if manifest.get("license") != "CC-BY-4.0":
        raise SystemExit("Only explicitly reviewed CC-BY-4.0 assets are enabled by this downloader.")
    if not manifest.get("licenseUrl") or not manifest.get("releasePages"):
        raise SystemExit("Manifest must identify the license and exact release pages.")
    assets = manifest.get("assets", [])
    if not assets:
        raise SystemExit("Manifest contains no approved assets.")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for asset in assets:
        url = asset.get("url", "")
        if not url.startswith("https://github.com/nflverse/nflverse-data/releases/download/"):
            raise SystemExit(f"Asset URL is outside the approved nflverse release host: {url}")
        if asset.get("releaseTag") not in manifest["releasePages"]:
            raise SystemExit(f"No release page recorded for {asset.get('releaseTag')}")
        filename = url.rsplit("/", 1)[-1]
        if not filename.endswith(".csv"):
            raise SystemExit(f"Only CSV assets are enabled: {filename}")
        request = Request(url, headers={"User-Agent": "FantasyFootball-ProspectIntelligence/0.1"})
        with urlopen(request, timeout=90) as response:
            payload = response.read()
        if not payload or b"\n" not in payload:
            raise SystemExit(f"Downloaded file does not look like a CSV: {filename}")
        target = args.output_dir / filename
        target.write_bytes(payload)
        results.append({
            **asset,
            "file": filename,
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest()
        })
        print(f"Downloaded {filename}: {len(payload):,} bytes")

    receipt = {
        "source": manifest["source"],
        "license": manifest["license"],
        "licenseUrl": manifest["licenseUrl"],
        "releasePages": manifest["releasePages"],
        "attribution": manifest.get("attribution"),
        "downloadedAt": datetime.now(timezone.utc).isoformat(),
        "files": results
    }
    receipt_path = args.output_dir / "download-manifest.json"
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved {len(results)} files and receipt to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
