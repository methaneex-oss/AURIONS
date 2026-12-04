"""Stage a CC0 OpenAlex scholarly-metadata sample without abstracts or author PII."""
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
from urllib.parse import urlencode
from urllib.request import Request, urlopen

LICENSE_URL = "https://raw.githubusercontent.com/ourresearch/openalex-docs/8cec9dba1ee17af56e5de4666f63650a02fb798b/license.md"
API_URL = "https://api.openalex.org/works"
USER_AGENT = "AURIONS-Foundation-Corpus-Staging/1.0 (CC0 scholarly metadata preflight)"
MAX_RESPONSE_BYTES = 24 * 1024 * 1024


class OpenAlexStagingError(RuntimeError):
    """OpenAlex source staging failed closed."""


def _fetch(url: str, *, accept: str, timeout: float = 90.0) -> bytes:
    request = Request(url, headers={"Accept": accept, "User-Agent": USER_AGENT}, method="GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except Exception as error:
        raise OpenAlexStagingError(f"request failed for {url}: {error}") from error
    if len(raw) > MAX_RESPONSE_BYTES:
        raise OpenAlexStagingError("OpenAlex response exceeds 24 MiB limit")
    return raw


def _fetch_json(url: str) -> tuple[dict[str, Any], bytes]:
    raw = _fetch(url, accept="application/json")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise OpenAlexStagingError("OpenAlex API returned invalid UTF-8 JSON") from error
    if not isinstance(payload, dict):
        raise OpenAlexStagingError("OpenAlex API response must be a JSON object")
    return payload, raw


def _topic(topic: Any) -> dict[str, Any] | None:
    if not isinstance(topic, dict):
        return None
    name = topic.get("display_name")
    if not isinstance(name, str) or not name.strip():
        return None
    def display(key: str) -> str | None:
        value = topic.get(key)
        if isinstance(value, dict) and isinstance(value.get("display_name"), str):
            return value["display_name"]
        return None
    return {
        "id": topic.get("id"),
        "display_name": name,
        "subfield": display("subfield"),
        "field": display("field"),
        "domain": display("domain"),
    }


def _project_work(work: dict[str, Any]) -> dict[str, Any] | None:
    if work.get("is_retracted") is True:
        return None
    title = work.get("title")
    doi = work.get("doi")
    year = work.get("publication_year")
    topic = _topic(work.get("primary_topic"))
    if not isinstance(title, str) or not title.strip():
        return None
    if not isinstance(doi, str) or not doi.startswith("https://doi.org/"):
        return None
    if not isinstance(year, int) or year < 1900 or year > 2026:
        return None
    if topic is None:
        return None
    topics = []
    for item in work.get("topics", []):
        projected = _topic(item)
        if projected is not None:
            topics.append(projected)
    primary_location = work.get("primary_location") or {}
    source = primary_location.get("source") if isinstance(primary_location, dict) else None
    source_name = source.get("display_name") if isinstance(source, dict) else None
    open_access = work.get("open_access") or {}
    if not isinstance(open_access, dict):
        open_access = {}
    return {
        "work_id": work.get("id"),
        "doi": doi,
        "title": title,
        "publication_year": year,
        "work_type": work.get("type"),
        "language": work.get("language"),
        "cited_by_count": work.get("cited_by_count", 0),
        "primary_topic": topic,
        "topics": topics,
        "source_name": source_name if isinstance(source_name, str) else None,
        "is_open_access": open_access.get("is_oa") if isinstance(open_access.get("is_oa"), bool) else None,
        "referenced_works": work.get("referenced_works", []),
        "record_type": "knowledge",
    }


def stage_openalex(output_dir: Path, *, limit: int = 100) -> dict[str, Any]:
    if limit < 5 or limit > 100:
        raise OpenAlexStagingError("sample limit must be between 5 and 100")
    license_bytes = _fetch(LICENSE_URL, accept="text/plain")
    license_text = license_bytes.decode("utf-8", errors="strict")
    if "CC0" not in license_text or "free to use in any way you like" not in license_text:
        raise OpenAlexStagingError("pinned official OpenAlex licence file did not confirm CC0 data terms")
    if "MAG Format snapshot" not in license_text or "ODC-BY" not in license_text:
        raise OpenAlexStagingError("OpenAlex MAG snapshot exception was not captured; refusing an ambiguous scope")

    query = {
        "filter": "is_retracted:false,has_doi:true,cited_by_count:>50,from_publication_date:1900-01-01,to_publication_date:2025-12-31",
        "sort": "cited_by_count:desc",
        "per-page": str(limit),
        "select": ",".join([
            "id", "doi", "title", "publication_year", "type", "language",
            "primary_topic", "topics", "cited_by_count", "referenced_works",
            "open_access", "primary_location", "is_retracted",
        ]),
    }
    request_url = API_URL + "?" + urlencode(query)
    payload, response_bytes = _fetch_json(request_url)
    meta = payload.get("meta", {})
    results = payload.get("results")
    if not isinstance(results, list) or not results:
        raise OpenAlexStagingError("OpenAlex returned no works for the reviewed metadata query")

    records = []
    seen_dois = set()
    excluded = Counter()
    for work in results:
        if not isinstance(work, dict):
            excluded["invalid_object"] += 1
            continue
        if "abstract_inverted_index" in work or "authorships" in work:
            raise OpenAlexStagingError("API returned a field outside the metadata-only selection")
        projected = _project_work(work)
        if projected is None:
            excluded["missing_required_metadata_or_retracted"] += 1
            continue
        doi_key = projected["doi"].casefold()
        if doi_key in seen_dois:
            excluded["duplicate_doi"] += 1
            continue
        seen_dois.add(doi_key)
        records.append(projected)
    if len(records) < 5:
        raise OpenAlexStagingError(f"only {len(records)} works passed metadata quality filters")

    topic_counts = Counter(record["primary_topic"]["domain"] or "unknown" for record in records)
    jsonl = "".join(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in records).encode("utf-8")
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "openalex-works.jsonl").write_bytes(jsonl)
    (output_dir / "openalex-license-evidence.html").write_bytes(license_bytes)
    manifest = {
        "schema_version": "aurions.openalex-cc0-metadata-staging.v1",
        "staged_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "dataset": "OpenAlex scholarly metadata only",
            "license": "CC0",
            "license_url": LICENSE_URL,
            "license_source_repository": "https://github.com/ourresearch/openalex-docs",
            "license_source_commit": "8cec9dba1ee17af56e5de4666f63650a02fb798b",
            "license_source_blob_sha": "eb42d224f37aadc2e4346dab46103f08040eca6b",
            "mag_format_snapshot_excluded": True,
            "license_evidence_sha256": hashlib.sha256(license_bytes).hexdigest(),
            "api_url": API_URL,
            "api_key_used": False,
            "billing_policy": "unauthenticated public API tier; no paid key or service used",
            "query": query,
            "query_sha256": hashlib.sha256(json.dumps(query, sort_keys=True).encode("utf-8")).hexdigest(),
            "response_sha256": hashlib.sha256(response_bytes).hexdigest(),
            "api_reported_cost_usd": meta.get("cost_usd") if isinstance(meta, dict) else None,
        },
        "sample": {
            "requested_limit": limit,
            "returned_api_records": len(results),
            "accepted_records": len(records),
            "excluded_records": dict(excluded),
            "unique_doi_count": len(seen_dois),
            "primary_domain_distribution": dict(topic_counts),
            "jsonl_bytes": len(jsonl),
            "jsonl_sha256": hashlib.sha256(jsonl).hexdigest(),
        },
        "field_policy": {
            "retained": [
                "work_id", "doi", "title", "publication_year", "work_type", "language",
                "cited_by_count", "primary_topic", "topics", "source_name",
                "is_open_access", "referenced_works",
            ],
            "excluded": ["abstracts", "author names", "ORCIDs", "affiliation strings", "full-text URLs"],
        },
        "quality_checks": {
            "CC0_data_terms_captured": "pass",
            "non_retracted_filter": "pass",
            "DOI_required": "pass",
            "primary_topic_required": "pass",
            "duplicate_DOI_check": "pass",
            "abstracts_not_acquired": "pass",
            "author_personal_fields_not_acquired": "pass",
            "representative_sampling": "not_claimed; top-cited non-random pilot",
            "semantic_metadata_verification": "pending",
        },
        "review_state": {
            "rights_screen": "official_CC0_data_terms_captured_pending_independent_review",
            "source_authorization": "not_created",
            "dataset_admission": "not_admitted",
            "training_authorized": False,
        },
    }
    (output_dir / "staging-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args(argv)
    try:
        manifest = stage_openalex(args.output_dir, limit=args.limit)
    except (OpenAlexStagingError, OSError, UnicodeDecodeError) as error:
        print(f"OpenAlex staging failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "accepted_records": manifest["sample"]["accepted_records"],
        "jsonl_sha256": manifest["sample"]["jsonl_sha256"],
        "api_key_used": False,
        "dataset_admission": "not_admitted",
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
