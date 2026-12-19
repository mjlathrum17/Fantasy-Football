#!/usr/bin/env python3
"""Fetch historical CFBD college player stats, usage, and rosters locally.

Requires CFBD_API_KEY in the environment. Raw API responses are written to a
private local directory (ignored by git), never to the browser app or repo.
Uses only Python's standard library.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://api.collegefootballdata.com"
ENDPOINTS = {
    "player_season_stats": "/stats/player/season",
    "player_usage": "/player/usage",
    "rosters": "/roster",
}


def fetch_json(endpoint: str, year: int, api_key: str, retries: int = 4) -> tuple[bytes, int]:
    query = urlencode({"year": year})
    url = f"{BASE_URL}{endpoint}?{query}"
    request = Request(
        url,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            "User-Agent": "FantasyFootball-ProspectIntelligence/0.1",
        },
    )
    for attempt in range(retries + 1):
        try:
            with urlopen(request, timeout=45) as response:
                return response.read(), response.status
        except HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                retry_after = exc.headers.get("Retry-After")
                delay = min(int(retry_after), 60) if retry_after and retry_after.isdigit() else min(2 ** attempt, 30)
                time.sleep(delay)
                continue
            detail = exc.read(500).decode("utf-8", errors="replace")
            raise RuntimeError(f"CFBD request failed ({exc.code}) for {url}: {detail}") from exc
        except (URLError, TimeoutError) as exc:
            if attempt < retries:
                time.sleep(min(2 ** attempt, 30))
                continue
            raise RuntimeError(f"CFBD request failed for {url}: {exc}") from exc
    raise RuntimeError(f"CFBD request exhausted retries for {url}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-season", type=int, default=2011,
                        help="First college season to fetch (default: 2011; four-year lead-in for 2015 draft class)")
    parser.add_argument("--end-season", type=int, default=2025,
                        help="Last completed college season to fetch (default: 2025)")
    parser.add_argument("--output-dir", type=Path,
                        default=Path(__file__).resolve().parents[1] / "private-data" / "cfbd")
    parser.add_argument("--pause", type=float, default=0.25,
                        help="Seconds between successful API calls (default: 0.25)")
    args = parser.parse_args()

    if args.start_season < 2004 or args.end_season < args.start_season:
        parser.error("CFBD player season stats / rosters coverage starts in 2004; end must be >= start.")
    if args.pause < 0:
        parser.error("--pause cannot be negative.")

    api_key = os.environ.get("CFBD_API_KEY")
    if not api_key:
        print("Missing CFBD_API_KEY. Set it in your local shell; do not commit or paste it into chat.", file=sys.stderr)
        return 2

    args.output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source": "CollegeFootballData API",
        "baseUrl": BASE_URL,
        "retrievedAt": datetime.now(timezone.utc).isoformat(),
        "seasonRange": [args.start_season, args.end_season],
        "files": [],
        "notice": "Raw API responses are private local working files. Do not commit or redistribute them as a bulk dataset."
    }

    for year in range(args.start_season, args.end_season + 1):
        for dataset, endpoint in ENDPOINTS.items():
            payload, status = fetch_json(endpoint, year, api_key)
            # Fail closed if an endpoint unexpectedly returns non-JSON.
            parsed = json.loads(payload)
            if not isinstance(parsed, list):
                raise RuntimeError(f"Expected a JSON array from {endpoint} for {year}")
            filename = f"{dataset}_{year}.json"
            target = args.output_dir / filename
            target.write_bytes(payload)
            manifest["files"].append({
                "dataset": dataset,
                "endpoint": endpoint,
                "season": year,
                "file": filename,
                "httpStatus": status,
                "recordCount": len(parsed),
                "sha256": hashlib.sha256(payload).hexdigest()
            })
            print(f"{year} {dataset}: {len(parsed)} records")
            time.sleep(args.pause)

    manifest_path = args.output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved {len(manifest['files'])} response files and manifest to {args.output_dir}")
    print("Review the coverage and null rates before treating any missing record as a zero.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
