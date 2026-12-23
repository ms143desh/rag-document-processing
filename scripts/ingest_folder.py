"""Workflow automation demo: ingest every document in a folder and extract structured data via the API.

Usage:
    python -m scripts.ingest_folder samples/ --schema invoice --out output/ [--pattern "invoice_*.pdf"]
Writes one JSON file per document plus a CSV with one row per document.
"""

import argparse
import csv
import json
import os
import sys
from pathlib import Path

import httpx

SUPPORTED = {".pdf", ".txt", ".md"}


def flatten(data: dict, prefix: str = "") -> dict[str, str]:
    row: dict[str, str] = {}
    for key, value in data.items():
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            row.update(flatten(value, f"{name}."))
        elif isinstance(value, list):
            row[name] = json.dumps(value, ensure_ascii=False)
        else:
            row[name] = "" if value is None else str(value)
    return row


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--schema", default="generic", choices=["generic", "invoice", "contract"])
    parser.add_argument("--out", type=Path, default=Path("output"))
    parser.add_argument("--pattern", default="*")
    parser.add_argument("--base-url", default=os.getenv("API_BASE_URL", "http://localhost:8000"))
    parser.add_argument("--api-key", default=os.getenv("API_KEY"))
    args = parser.parse_args()

    files = sorted(p for p in args.folder.glob(args.pattern) if p.suffix.lower() in SUPPORTED)
    if not files:
        print(f"No supported files found in {args.folder}", file=sys.stderr)
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    headers = {"X-API-Key": args.api_key} if args.api_key else {}
    rows, failures = [], 0

    with httpx.Client(base_url=args.base_url, headers=headers, timeout=180) as client:
        for path in files:
            try:
                with path.open("rb") as fh:
                    upload = client.post("/documents", files={"files": (path.name, fh)})
                upload.raise_for_status()
                doc = upload.json()[0]
                result = client.post("/extract", json={"document_id": doc["document_id"], "schema_name": args.schema})
                result.raise_for_status()
                payload = result.json()
            except httpx.HTTPError as e:
                detail = getattr(getattr(e, "response", None), "text", "")
                print(f"FAILED {path.name}: {e} {detail}", file=sys.stderr)
                failures += 1
                continue
            (args.out / f"{path.stem}.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False))
            rows.append({"file": path.name, "document_id": doc["document_id"], **flatten(payload["data"])})
            warn = f" (warnings: {'; '.join(payload['warnings'])})" if payload["warnings"] else ""
            print(f"OK     {path.name} -> {doc['document_id']}{warn}")

    if rows:
        columns = list(dict.fromkeys(k for row in rows for k in row))
        csv_path = args.out / f"{args.schema}_results.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        print(f"\nWrote {len(rows)} JSON file(s) and {csv_path}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
