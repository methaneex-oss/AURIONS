"""Inspect and fingerprint one Library of Congress item metadata record.

This is a metadata-only rights/availability preflight. It never downloads OCR,
PDF, image, or other content bytes and never authorizes source use.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

_LCCN = re.compile(r"^[A-Za-z0-9]{4,20}$")
_MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class LOCInspectionError(RuntimeError):
    """The LOC metadata record could not be retrieved or validated."""


def inspect_item_payload(
    payload: Any,
    raw: bytes,
    lccn: str,
    *,
    api_url: str | None = None,
) -> dict[str, Any]:
    if not isinstance(lccn, str) or not _LCCN.fullmatch(lccn):
        raise LOCInspectionError("invalid LCCN/item identifier")
    if not isinstance(payload, dict):
        raise LOCInspectionError("LOC item response must be a JSON object")
    item_record = payload.get("item")
    if not isinstance(item_record, dict):
        raise LOCInspectionError("LOC item response is missing its bibliographic item object")

    # The item endpoint's bibliographic record is nested under "item";
    # the top-level object contains resources and presentation metadata.
    item_id = str(item_record.get("id") or payload.get("url") or payload.get("id") or "")
    record_lccn = str(
        item_record.get("library_of_congress_control_number")
        or item_record.get("raw_lccn")
        or ""
    )
    if lccn.lower() not in item_id.lower() and record_lccn.lower() != lccn.lower():
        raise LOCInspectionError(
            "LOC response item identifier does not match requested LCCN "
            f"(item_id={item_id!r}, record_lccn={record_lccn!r})"
        )

    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "schema_version": "aurions.loc-item-preflight.v1",
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "requested_lccn": lccn,
        "api_url": api_url or payload.get("url"),
        "response_sha256": hashlib.sha256(raw).hexdigest(),
        "canonical_record_sha256": hashlib.sha256(canonical).hexdigest(),
        "metadata_only": True,
        "content_downloaded": False,
        "training_authorized": False,
        "item_record": item_record,
        "resources": payload.get("resources", []),
    }


def fetch_item_metadata(lccn: str, *, timeout: float = 90.0) -> dict[str, Any]:
    if not isinstance(lccn, str) or not _LCCN.fullmatch(lccn):
        raise LOCInspectionError("invalid LCCN/item identifier")
    url = f"https://www.loc.gov/item/{lccn}/?fo=json"
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "AURIONS-Foundation-Corpus-Source-Preflight/1.0 (metadata-only)",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        raise LOCInspectionError(f"LOC metadata request failed: {error}") from error
    if len(raw) > _MAX_RESPONSE_BYTES:
        raise LOCInspectionError("LOC item metadata exceeds the 8 MiB response limit")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise LOCInspectionError("LOC item endpoint did not return valid UTF-8 JSON") from error
    return inspect_item_payload(payload, raw, lccn, api_url=url)


def inspect_local_metadata(path: Path, lccn: str) -> dict[str, Any]:
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise LOCInspectionError(f"cannot read local LOC metadata file: {error}") from error
    if len(raw) > _MAX_RESPONSE_BYTES:
        raise LOCInspectionError("local LOC item metadata exceeds the 8 MiB response limit")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise LOCInspectionError("local metadata file is not valid UTF-8 JSON") from error
    return inspect_item_payload(payload, raw, lccn, api_url=f"local-file:{path.name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lccn", required=True)
    parser.add_argument("--input-json", type=Path, help="Use a previously downloaded LOC item JSON response")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        result = (
            inspect_local_metadata(args.input_json, args.lccn)
            if args.input_json
            else fetch_item_metadata(args.lccn)
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(
            json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(args.output)
    except (LOCInspectionError, OSError) as error:
        print(f"LOC preflight failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "lccn": args.lccn,
        "output": str(args.output),
        "response_sha256": result["response_sha256"],
        "content_downloaded": False,
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
