"""Stage a small CC0 Wikidata structured-data sample.

Only English labels/descriptions and referenced, non-deprecated structured claims
are retained. Wiki article prose and external source contents are never fetched.
No source authorization or training admission is created.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from typing import Any

WIKIDATA_LICENSE_URL = "https://www.wikidata.org/wiki/Wikidata:Licensing?action=raw"
SPARQL_URL = "https://query.wikidata.org/sparql"
ENTITY_API_URL = "https://www.wikidata.org/w/api.php"
USER_AGENT = "AURIONS-Foundation-Corpus-Staging/1.0 (CC0 structured-data preflight)"
MAX_RESPONSE_BYTES = 24 * 1024 * 1024
QID_PATTERN = re.compile(r"^Q[1-9][0-9]*$")


class WikidataStagingError(RuntimeError):
    """Wikidata structured-data staging failed closed."""


def _fetch(url: str, *, accept: str = "application/json", timeout: float = 120.0) -> bytes:
    request = Request(url, headers={"Accept": accept, "User-Agent": USER_AGENT}, method="GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            data = response.read(MAX_RESPONSE_BYTES + 1)
    except Exception as error:
        raise WikidataStagingError(f"request failed for {url}: {error}") from error
    if len(data) > MAX_RESPONSE_BYTES:
        raise WikidataStagingError("Wikidata response exceeds 24 MiB limit")
    return data


def _fetch_json(url: str) -> tuple[dict[str, Any], bytes]:
    raw = _fetch(url)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise WikidataStagingError("Wikidata endpoint returned invalid UTF-8 JSON") from error
    if not isinstance(payload, dict):
        raise WikidataStagingError("Wikidata response must be a JSON object")
    return payload, raw


def _extract_qids(sparql_payload: dict[str, Any], limit: int) -> list[str]:
    bindings = sparql_payload.get("results", {}).get("bindings", [])
    qids = []
    for binding in bindings:
        uri = str(binding.get("item", {}).get("value", ""))
        qid = uri.rsplit("/", 1)[-1]
        if QID_PATTERN.fullmatch(qid) and qid not in qids:
            qids.append(qid)
        if len(qids) >= limit:
            break
    if not qids:
        raise WikidataStagingError("SPARQL query returned no usable entity IDs")
    return qids


def _is_human(entity: dict[str, Any]) -> bool:
    for statement in entity.get("claims", {}).get("P31", []):
        value = statement.get("mainsnak", {}).get("datavalue", {}).get("value", {})
        if isinstance(value, dict) and value.get("id") == "Q5":
            return True
    return False


def _referenced_claims(entity: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    selected = []
    total = 0
    for property_id, statements in entity.get("claims", {}).items():
        for statement in statements:
            total += 1
            if statement.get("rank") == "deprecated":
                continue
            references = statement.get("references")
            if not isinstance(references, list) or not references:
                continue
            selected.append({
                "property_id": property_id,
                "statement": statement,
            })
    return selected, total


def stage_wikidata(output_dir: Path, *, limit: int = 25) -> dict[str, Any]:
    if limit < 5 or limit > 50:
        raise WikidataStagingError("sample limit must be between 5 and 50")
    rights_bytes = _fetch(WIKIDATA_LICENSE_URL, accept="text/plain")
    rights_text = rights_bytes.decode("utf-8", errors="strict")
    rights_lower = rights_text.casefold()
    if "cc0" not in rights_lower or "structured data" not in rights_lower:
        raise WikidataStagingError("official Wikidata licensing page did not confirm CC0 structured-data terms")

    query = """
SELECT ?item WHERE {
  ?item wikibase:statements ?statementCount .
  FILTER(?statementCount >= 20)
  ?article schema:about ?item ;
           schema:isPartOf <https://en.wikipedia.org/> .
  FILTER NOT EXISTS { ?item wdt:P31 wd:Q5 . }
}
LIMIT 100
"""
    query_url = SPARQL_URL + "?" + urlencode({"query": query, "format": "json"})
    sparql_payload, sparql_raw = _fetch_json(query_url)
    qids = _extract_qids(sparql_payload, limit)
    entity_url = ENTITY_API_URL + "?" + urlencode({
        "action": "wbgetentities",
        "ids": "|".join(qids),
        "props": "labels|descriptions|claims",
        "languages": "en",
        "format": "json",
    })
    entity_payload, entity_raw = _fetch_json(entity_url)
    entities = entity_payload.get("entities", {})
    records = []
    excluded_humans = 0
    excluded_no_source = 0
    for qid in qids:
        entity = entities.get(qid)
        if not isinstance(entity, dict) or entity.get("missing") is not None:
            continue
        if _is_human(entity):
            excluded_humans += 1
            continue
        label = entity.get("labels", {}).get("en", {}).get("value")
        description = entity.get("descriptions", {}).get("en", {}).get("value", "")
        if not isinstance(label, str) or not label.strip():
            continue
        claims, total_claims = _referenced_claims(entity)
        if len(claims) < 3:
            excluded_no_source += 1
            continue
        records.append({
            "entity_id": qid,
            "label_en": label,
            "description_en": description if isinstance(description, str) else "",
            "entity_url": f"https://www.wikidata.org/wiki/{qid}",
            "sourced_claims": claims,
            "sourced_claim_count": len(claims),
            "total_claim_count": total_claims,
            "record_type": "knowledge",
            "language": "en",
        })
    if len(records) < 5:
        raise WikidataStagingError(f"only {len(records)} entities passed the source-quality filters")

    output_dir.mkdir(parents=True, exist_ok=True)
    jsonl = "".join(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in records).encode("utf-8")
    (output_dir / "wikidata-structured.jsonl").write_bytes(jsonl)
    (output_dir / "wikidata-license-source.txt").write_bytes(rights_bytes)
    manifest = {
        "schema_version": "aurions.wikidata-cc0-staging.v1",
        "staged_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "dataset": "Wikidata structured data only",
            "license": "CC0",
            "license_url": WIKIDATA_LICENSE_URL,
            "license_evidence_sha256": hashlib.sha256(rights_bytes).hexdigest(),
            "sparql_endpoint": SPARQL_URL,
            "entity_api": ENTITY_API_URL,
            "sparql_response_sha256": hashlib.sha256(sparql_raw).hexdigest(),
            "entity_response_sha256": hashlib.sha256(entity_raw).hexdigest(),
            "query_sha256": hashlib.sha256(query.encode("utf-8")).hexdigest(),
        },
        "sample": {
            "requested_limit": limit,
            "sampling_method": "first results from a bounded non-random SPARQL query; exploratory and not statistically representative",
            "retrieved_entity_ids": len(qids),
            "accepted_entities": len(records),
            "excluded_human_entities": excluded_humans,
            "excluded_entities_with_insufficient_referenced_claims": excluded_no_source,
            "referenced_claim_count": sum(record["sourced_claim_count"] for record in records),
            "jsonl_bytes": len(jsonl),
            "jsonl_sha256": hashlib.sha256(jsonl).hexdigest(),
        },
        "quality_checks": {
            "english_labels": "pass",
            "referenced_non_deprecated_claims_only": "pass",
            "minimum_three_referenced_claims_per_entity": "pass",
            "human_entities_excluded": "pass",
            "wiki_article_prose_not_acquired": "pass",
            "semantic_fact_verification": "pending",
            "external_reference_verification": "pending",
            "duplicate_entity_and_claim_audit": "pending",
        },
        "review_state": {
            "rights_screen": "official_CC0_structured_data_terms_captured_pending_independent_review",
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
    parser.add_argument("--limit", type=int, default=25)
    args = parser.parse_args(argv)
    try:
        manifest = stage_wikidata(args.output_dir, limit=args.limit)
    except (WikidataStagingError, OSError, UnicodeDecodeError) as error:
        print(f"Wikidata staging failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "accepted_entities": manifest["sample"]["accepted_entities"],
        "referenced_claim_count": manifest["sample"]["referenced_claim_count"],
        "jsonl_sha256": manifest["sample"]["jsonl_sha256"],
        "dataset_admission": "not_admitted",
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
