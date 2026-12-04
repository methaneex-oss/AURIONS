"""Discover LOC digitized-book candidates using metadata only.

No OCR/full-text files are downloaded. Candidates require English language,
a single creator with a recorded death year by 1955, a public-domain rights
statement and a metadata-declared full-text URL. This is a preflight filter,
not an item-level legal clearance.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

BASE_URL = "https://data.labs.loc.gov/digitized-books"
METADATA_URL = f"{BASE_URL}/sample-data/metadata.json"
MANIFEST_URL = f"{BASE_URL}/sample-data/manifest.json"
README_URL = f"{BASE_URL}/README.html"
USER_AGENT = "AURIONS-Foundation-Corpus-Staging/1.0 (LOC metadata discovery)"
MAX_BYTES = 32 * 1024 * 1024
DEATH_YEAR_CUTOFF = 1955
BIRTH_DEATH = re.compile(r"(?<!\d)(1[6-9]\d{2}|20\d{2})\s*[-–]\s*(1[6-9]\d{2}|20\d{2})(?!\d)")


class LOCDiscoveryError(RuntimeError):
    """LOC metadata discovery failed closed."""


def _fetch(url: str, accept: str) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept}, method="GET")
    try:
        with urlopen(request, timeout=120.0) as response:
            raw = response.read(MAX_BYTES + 1)
    except Exception as error:
        raise LOCDiscoveryError(f"failed to fetch {url}: {error}") from error
    if len(raw) > MAX_BYTES:
        raise LOCDiscoveryError(f"response exceeds {MAX_BYTES} bytes: {url}")
    return raw


def _json(raw: bytes, label: str) -> Any:
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise LOCDiscoveryError(f"{label} is not valid UTF-8 JSON") from error


def _records(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("results", "items", "records", "metadata"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        if "item" in payload and isinstance(payload["item"], dict):
            return [payload]
    raise LOCDiscoveryError("unrecognized LOC metadata JSON structure")


def _values(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(item) for item in value if isinstance(item, (str, int, float))]
    return []


def _creator_values(row: dict[str, Any], item: dict[str, Any]) -> list[str]:
    raw = (
        item.get("contributors")
        or item.get("contributor_names")
        or row.get("contributor_names")
        or row.get("contributor")
    )
    if isinstance(raw, str):
        return [raw]
    values = []
    if isinstance(raw, list):
        for entry in raw:
            if isinstance(entry, str):
                values.append(entry)
            elif isinstance(entry, dict):
                name = entry.get("label") or entry.get("name") or entry.get("display_name")
                dates = entry.get("dates") or entry.get("life_dates")
                if isinstance(name, str):
                    values.append(name + (f", {dates}" if isinstance(dates, str) else ""))
    return values


def _creator_dates(names: list[str]) -> tuple[str, int, int] | None:
    if len(names) != 1:
        return None
    name = names[0]
    if re.search(r"\b(translator|translated by|editor|edited by|illustrator|compiler)\b", name, re.I):
        return None
    match = BIRTH_DEATH.search(name)
    if not match:
        return None
    birth, death = int(match.group(1)), int(match.group(2))
    if birth > death:
        return None
    return name, birth, death


def _fulltext_url(resources: Any) -> str | None:
    if not isinstance(resources, list):
        return None
    candidates = []
    for resource in resources:
        if not isinstance(resource, dict):
            continue
        for key in ("djvu_text_file", "text_file", "fulltext_file"):
            url = resource.get(key)
            if isinstance(url, str) and url.startswith("https://") and url.lower().split("?", 1)[0].endswith(".txt"):
                candidates.append(url)
    candidates = list(dict.fromkeys(candidates))
    candidates.sort(key=lambda url: (0 if "djvu_text_file" in url else 1, len(url)))
    return candidates[0] if candidates else None


def _candidate(row: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    item = row.get("item") if isinstance(row.get("item"), dict) else row
    lccn = row.get("number_lccn") or row.get("id") or item.get("id") or item.get("url") or item.get("call_number")
    if isinstance(lccn, list):
        lccn = lccn[0] if lccn else None
    title = item.get("title") or row.get("title")
    creators = _creator_values(row, item)
    raw_dates = (
        row.get("date")
        or row.get("dates")
        or item.get("created_published")
        or item.get("date")
    )
    dates = _values(raw_dates)
    if not dates and isinstance(raw_dates, dict):
        dates = _values(raw_dates.get("label") or raw_dates.get("date") or raw_dates.get("value"))
    languages = _values(row.get("language") or item.get("language"))
    rights = _values(row.get("rights") or item.get("rights"))
    if not isinstance(lccn, str) or not lccn.strip():
        return None, "missing_item_id"
    if not isinstance(title, str) or not title.strip():
        return None, "missing_title"
    if len(creators) != 1:
        return None, "not_single_creator"
    creator_name = creators[0]
    if re.search(r"\b(translator|translated by|editor|edited by|illustrator|compiler)\b", creator_name, re.I):
        return None, "creator_role_not_original_author"
    creator_details = _creator_dates(creators)
    birth_year = creator_details[1] if creator_details else None
    death_year = creator_details[2] if creator_details else None
    if death_year is not None and death_year > DEATH_YEAR_CUTOFF:
        return None, "author_death_after_nigeria_cutoff"
    date_text = " ".join(dates)
    year_match = re.search(r"(?<!\d)(1[6-9]\d{2}|20\d{2})(?!\d)", date_text)
    if not year_match:
        return None, "missing_publication_year"
    publication_year = int(year_match.group(1))
    if publication_year > DEATH_YEAR_CUTOFF:
        return None, "publication_after_nigeria_cutoff"
    normalized_languages = {value.strip().casefold() for value in languages}
    if not normalized_languages.intersection({"english", "eng", "en", "en-us"}):
        return None, "not_english"
    rights_text = " ".join(rights).casefold()
    if rights and (
        "public domain" not in rights_text
        or not (
            "free to use" in rights_text
            or "no known restrictions" in rights_text
            or "no restrictions on use" in rights_text
        )
    ):
        return None, "item_rights_not_compatible"
    resources = row.get("resources", item.get("resources"))
    text_url = _fulltext_url(resources)
    if not text_url:
        return None, "no_metadata_declared_text_file"
    item_url = row.get("url") or row.get("id") or item.get("url") or item.get("id")
    authority_urls = []
    contributor_entries = row.get("contributor") if isinstance(row.get("contributor"), list) else []
    for value in contributor_entries:
        if isinstance(value, dict) and isinstance(value.get("id"), str):
            authority_urls.append(value["id"])
    return {
        "lccn_or_item_id": lccn,
        "title": title,
        "creator_name": creator_name,
        "creator_birth_year": birth_year,
        "creator_death_year": death_year,
        "creator_lifespan_status": "catalog_lifespan_present_pending_authority_check" if death_year is not None else "authority_lookup_required",
        "publication_year": publication_year,
        "language": languages,
        "item_rights_statement": rights,
        "rights_basis": "collection_level_public_domain_free_reuse_statement",
        "item_url": item_url,
        "creator_authority_urls": authority_urls,
        "fulltext_url": text_url,
        "resource_count": len(resources) if isinstance(resources, list) else 0,
        "candidate_status": "metadata_candidate_only_authority_and_edition_review_required",
    }, "candidate"


def discover_loc_candidates(output_dir: Path, *, limit: int = 200) -> dict[str, Any]:
    if limit < 10 or limit > 1000:
        raise LOCDiscoveryError("candidate limit must be between 10 and 1000")
    metadata_raw = _fetch(METADATA_URL, "application/json")
    manifest_raw = _fetch(MANIFEST_URL, "application/json")
    readme_raw = _fetch(README_URL, "text/html")
    readme_text = readme_raw.decode("utf-8", errors="replace").casefold()
    if "public domain" not in readme_text or "free to use and reuse" not in readme_text:
        raise LOCDiscoveryError("official LOC README did not confirm public-domain/free-reuse collection scope")
    metadata = _json(metadata_raw, "metadata")
    manifest = _json(manifest_raw, "manifest")
    rows = _records(metadata)
    candidates = []
    rejected = Counter()
    for row in rows:
        candidate, reason = _candidate(row)
        if candidate is None:
            rejected[reason] += 1
            continue
        candidates.append(candidate)
    # Deterministic selection by item ID, not a claim of statistical representativeness.
    candidates.sort(
        key=lambda row: (
            row["publication_year"],
            row["creator_death_year"] if row["creator_death_year"] is not None else 9999,
            row["lccn_or_item_id"],
        )
    )
    candidates = candidates[:limit]
    if len(candidates) < 5:
        sample = rows[0] if rows else {}
        item_sample = sample.get("item") if isinstance(sample, dict) else {}
        raise LOCDiscoveryError(
            f"only {len(candidates)} items passed conservative metadata filters; "
            f"rejected={dict(rejected)}; "
            f"sample_keys={list(sample)[:20] if isinstance(sample, dict) else []}; "
            f"item_keys={list(item_sample)[:30] if isinstance(item_sample, dict) else []}; "
            f"sample_values={ {key: sample.get(key) for key in ('id','number_lccn','title','contributor','contributor_names','date','dates','language','rights','resources') if key in sample} }; "
            f"item_values={ {key: item_sample.get(key) for key in ('call_number','contributors','created_published','date','format','language','medium','notes','title') if key in item_sample} }"
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    jsonl = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in candidates).encode("utf-8")
    (output_dir / "loc-book-candidates.jsonl").write_bytes(jsonl)
    (output_dir / "loc-collection-readme.html").write_bytes(readme_raw)
    manifest_out = {
        "schema_version": "aurions.loc-book-candidate-discovery.v1",
        "discovered_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "collection": "Library of Congress Selected Digitized Books",
            "metadata_url": METADATA_URL,
            "manifest_url": MANIFEST_URL,
            "readme_url": README_URL,
            "metadata_sha256": hashlib.sha256(metadata_raw).hexdigest(),
            "manifest_sha256": hashlib.sha256(manifest_raw).hexdigest(),
            "readme_sha256": hashlib.sha256(readme_raw).hexdigest(),
            "rights_evidence": "collection README states public domain and free to use and reuse",
        },
        "filter_policy": {
            "language": "English only",
            "creator": "exactly one catalog creator; lifespan dates are captured when present and otherwise require authority lookup",
            "nigeria_term_screen": f"exclude known death years after {DEATH_YEAR_CUTOFF}; unknown lifespans remain candidates pending authority verification",
            "publication_year": f"<= {DEATH_YEAR_CUTOFF}",
            "rights": "explicit public-domain and free-to-use/no-known-restrictions wording",
            "content": "metadata only; no OCR/full text acquired",
            "limitations": "collection-level rights statement applies; any item-specific restrictive rights field causes exclusion; unknown author lifespans require authority lookup; translations/editorial additions require separate review",
        },
        "discovery": {
            "metadata_records_scanned": len(rows),
            "candidate_count": len(candidates),
            "rejected_by_reason": dict(rejected),
            "manifest_top_level_type": type(manifest).__name__,
            "candidate_jsonl_bytes": len(jsonl),
            "candidate_jsonl_sha256": hashlib.sha256(jsonl).hexdigest(),
        },
        "review_state": {
            "item_level_rights_review": "pending",
            "creator_authority_verification": "pending",
            "edition_and_third_party_contribution_review": "pending",
            "source_authorization": "not_created",
            "text_acquisition": "not_started",
            "dataset_admission": "not_admitted",
            "training_authorized": False,
        },
    }
    (output_dir / "discovery-manifest.json").write_text(
        json.dumps(manifest_out, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest_out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--limit", type=int, default=200)
    args = parser.parse_args(argv)
    try:
        manifest = discover_loc_candidates(args.output_dir, limit=args.limit)
    except (LOCDiscoveryError, OSError, UnicodeDecodeError) as error:
        print(f"LOC collection discovery failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "metadata_records_scanned": manifest["discovery"]["metadata_records_scanned"],
        "candidate_count": manifest["discovery"]["candidate_count"],
        "candidate_jsonl_sha256": manifest["discovery"]["candidate_jsonl_sha256"],
        "text_acquired": False,
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
