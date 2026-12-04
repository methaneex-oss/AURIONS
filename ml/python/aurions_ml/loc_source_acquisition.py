"""Acquire one pre-screened Library of Congress OCR text as a quarantined staging artifact.

The script enforces the known item-level metadata and collection rights statement,
downloads only the metadata-declared full-text URL, fingerprints the bytes, and
writes a manifest explicitly marked not admitted and not training-authorized.
It does not create AURIONS source authorization or a sealed dataset manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from typing import Any

LCCN = "unk83015035"
EXPECTED_TITLE = "Thomas Jefferson,"
EXPECTED_CREATOR = "Morse, John Torrey, 1840-1937."
EXPECTED_DATE = "1884"
EXPECTED_TEXT_URL = (
    "https://tile.loc.gov/storage-services/public/gdcmassbookdig/"
    "thomasjefferson03mors/thomasjefferson03mors.text.txt"
)
MAX_METADATA_BYTES = 8 * 1024 * 1024
MAX_TEXT_BYTES = 20 * 1024 * 1024


class LOCSourceAcquisitionError(RuntimeError):
    """The LOC item failed its pre-acquisition checks or download integrity."""


def _rights_text(values: Any) -> str:
    if not isinstance(values, list):
        raise LOCSourceAcquisitionError("item rights statement is missing")
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", str(value))) for value in values)


def validate_metadata(metadata: dict[str, Any]) -> tuple[dict[str, Any], str]:
    if metadata.get("schema_version") != "aurions.loc-item-preflight.v1":
        raise LOCSourceAcquisitionError("unsupported LOC metadata preflight schema")
    if metadata.get("requested_lccn") != LCCN:
        raise LOCSourceAcquisitionError("preflight LCCN mismatch")
    if metadata.get("content_downloaded") is not False or metadata.get("training_authorized") is not False:
        raise LOCSourceAcquisitionError("preflight metadata flags are inconsistent")
    item = metadata.get("item_record")
    if not isinstance(item, dict):
        raise LOCSourceAcquisitionError("bibliographic item record is missing")
    if LCCN not in str(item.get("id", "")).lower() and item.get("library_of_congress_control_number") != LCCN:
        raise LOCSourceAcquisitionError("bibliographic item identifier mismatch")
    if item.get("title") != EXPECTED_TITLE or item.get("date") != EXPECTED_DATE:
        raise LOCSourceAcquisitionError("item title or publication date differs from the reviewed candidate")
    creators = item.get("contributor_names")
    if creators != [EXPECTED_CREATOR]:
        raise LOCSourceAcquisitionError("creator list differs from the single-author screening record")
    languages = {str(value).casefold() for value in item.get("language", [])}
    if not ({"english", "eng"} & languages):
        raise LOCSourceAcquisitionError("item is not identified as English")
    memberships = item.get("partof", [])
    if not isinstance(memberships, list) or not any(
        "selected digitized books" in str(entry.get("title", "")).casefold()
        for entry in memberships if isinstance(entry, dict)
    ):
        raise LOCSourceAcquisitionError("item is not confirmed as part of Selected Digitized Books")
    rights = _rights_text(item.get("rights"))
    if "public domain" not in rights.casefold() or "free to use and reuse" not in rights.casefold():
        raise LOCSourceAcquisitionError("item's LOC rights statement is not the reviewed public-domain statement")
    resources = metadata.get("resources")
    if not isinstance(resources, list) or not resources or not isinstance(resources[0], dict):
        raise LOCSourceAcquisitionError("item has no resource record")
    text_url = resources[0].get("fulltext_file")
    if text_url != EXPECTED_TEXT_URL:
        raise LOCSourceAcquisitionError("OCR URL differs from the reviewed item resource")
    parsed = urlparse(text_url)
    if parsed.scheme != "https" or parsed.hostname != "tile.loc.gov":
        raise LOCSourceAcquisitionError("OCR URL host or scheme is not approved")
    return item, rights


def download_text(url: str, *, timeout: float = 90.0) -> bytes:
    request = Request(
        url,
        headers={
            "Accept": "text/plain",
            "User-Agent": "AURIONS-Foundation-Corpus-Source-Staging/1.0",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            data = response.read(MAX_TEXT_BYTES + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        raise LOCSourceAcquisitionError(f"LOC OCR download failed: {error}") from error
    if len(data) > MAX_TEXT_BYTES:
        raise LOCSourceAcquisitionError("OCR text exceeds the 20 MiB staging limit")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise LOCSourceAcquisitionError("OCR text is not valid UTF-8") from error
    if len(text.strip()) < 10_000:
        raise LOCSourceAcquisitionError("OCR text is unexpectedly short for the 353-page source")
    if "\ufffd" in text:
        raise LOCSourceAcquisitionError("OCR text contains Unicode replacement characters")
    return data


def build_staging_manifest(metadata: dict[str, Any], item: dict[str, Any], rights: str, data: bytes) -> dict[str, Any]:
    text = data.decode("utf-8-sig")
    words = re.findall(r"\b[\w’'-]+\b", text, flags=re.UNICODE)
    printable = sum(character.isprintable() or character in "\n\r\t" for character in text)
    return {
        "schema_version": "aurions.loc-source-staging.v1",
        "acquired_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "source_ref": "https://www.loc.gov/item/unk83015035/",
            "source_item_id": LCCN,
            "source_title": item.get("title"),
            "creator": EXPECTED_CREATOR,
            "creator_death_year": 1937,
            "publication_date": EXPECTED_DATE,
            "language": "en",
            "collection": "Selected Digitized Books",
            "rights_statement_text": rights,
            "rights_statement_sha256": hashlib.sha256(rights.encode("utf-8")).hexdigest(),
            "rights_evidence_url": "https://www.loc.gov/item/unk83015035/",
            "creator_authority_evidence_url": "https://aspace.library.jhu.edu/agents/people/2745",
            "jurisdiction_evidence_url": "https://www.copyright.gov.ng/CopyrightAct/CopyrightAct2023FinalPublication1.pdf",
            "text_url": EXPECTED_TEXT_URL,
            "metadata_response_sha256": metadata["response_sha256"],
            "text_sha256": hashlib.sha256(data).hexdigest(),
            "text_size_bytes": len(data),
        },
        "content_metrics": {
            "character_count": len(text),
            "word_count": len(words),
            "line_count": text.count("\n") + 1,
            "printable_character_ratio": printable / max(1, len(text)),
            "replacement_character_count": text.count("\ufffd"),
        },
        "review_state": {
            "rights_screen": "preliminary_pass_pending_independent_legal_review",
            "ocr_quality": "pending",
            "factual_quality": "pending",
            "historical_bias_review": "pending",
            "privacy_sensitive_content_scan": "pending",
            "deduplication": "pending",
            "source_authorization": "not_created",
            "dataset_admission": "not_admitted",
            "training_authorized": False,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", required=True, type=Path)
    parser.add_argument("--text-output", required=True, type=Path)
    parser.add_argument("--manifest-output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        raw_metadata = args.metadata.read_bytes()
        if len(raw_metadata) > MAX_METADATA_BYTES:
            raise LOCSourceAcquisitionError("preflight metadata exceeds the 8 MiB limit")
        metadata = json.loads(raw_metadata.decode("utf-8"))
        if not isinstance(metadata, dict):
            raise LOCSourceAcquisitionError("preflight metadata must be a JSON object")
        item, rights = validate_metadata(metadata)
        text_url = metadata["resources"][0]["fulltext_file"]
        data = download_text(text_url)
        manifest = build_staging_manifest(metadata, item, rights, data)
        args.text_output.parent.mkdir(parents=True, exist_ok=True)
        args.manifest_output.parent.mkdir(parents=True, exist_ok=True)
        text_tmp = args.text_output.with_suffix(args.text_output.suffix + ".tmp")
        manifest_tmp = args.manifest_output.with_suffix(args.manifest_output.suffix + ".tmp")
        text_tmp.write_bytes(data)
        manifest_tmp.write_text(
            json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        text_tmp.replace(args.text_output)
        manifest_tmp.replace(args.manifest_output)
    except (LOCSourceAcquisitionError, OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        print(f"LOC staging acquisition failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "lccn": LCCN,
        "text_sha256": manifest["source"]["text_sha256"],
        "text_size_bytes": manifest["source"]["text_size_bytes"],
        "word_count": manifest["content_metrics"]["word_count"],
        "dataset_admission": "not_admitted",
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
