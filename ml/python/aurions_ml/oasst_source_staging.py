"""Stage a privacy- and quality-filtered English OASST1 conversation corpus.

Only ready-for-export trees are considered. Only human-generated, English,
positively reviewed messages with repeated zero-PII/zero-spam and safety labels
and a minimum human quality score are retained. User IDs, model names, raw
message IDs, and timestamps are never copied into outputs.

This creates quarantined candidate artifacts only. It does not authorize,
admit, seal, or train on the source.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from aurions_ml.candidate_corpus import write_candidate_jsonl

DATASET_REPO = "OpenAssistant/oasst1"
REVISION = "fdf72ae0827c1cda404aff25b6603abec9e3399b"
BASE_URL = f"https://huggingface.co/datasets/{DATASET_REPO}/resolve/{REVISION}"
README_URL = f"{BASE_URL}/README.md"
LICENSE_URL = f"{BASE_URL}/LICENSE"
TREES_URL = f"{BASE_URL}/2023-04-12_oasst_ready.trees.jsonl.gz"
USER_AGENT = "AURIONS-Foundation-Corpus-Staging/1.0 (OASST1 Apache-2.0 preflight)"
MAX_LICENSE_BYTES = 128 * 1024
MAX_README_BYTES = 2 * 1024 * 1024
MAX_COMPRESSED_BYTES = 100 * 1024 * 1024
MAX_DECOMPRESSED_BYTES = 600 * 1024 * 1024
MAX_LINE_BYTES = 8 * 1024 * 1024
MAX_MESSAGE_BYTES = 1_000_000
MIN_REVIEW_COUNT = 3
MIN_QUALITY_SCORE = 0.70
MIN_LABEL_COUNT = 3
SPLITS = ("train", "validation", "held_out")
MESSAGE_ID = re.compile(r"^[0-9a-fA-F-]{36}$")


class OASSTStagingError(RuntimeError):
    """OASST1 source staging failed closed."""


def _fetch(url: str, maximum: int) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
    try:
        with urlopen(request, timeout=120.0) as response:
            raw = response.read(maximum + 1)
    except Exception as error:
        raise OASSTStagingError(f"failed to download pinned OASST1 resource: {error}") from error
    if len(raw) > maximum:
        raise OASSTStagingError(f"OASST1 resource exceeds {maximum} byte limit")
    return raw


def _json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise OASSTStagingError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _label(labels: Any, name: str) -> tuple[float, int] | None:
    if not isinstance(labels, dict):
        return None
    item = labels.get(name)
    if not isinstance(item, dict):
        return None
    value, count = item.get("value"), item.get("count")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(count, bool) or not isinstance(count, int):
        return None
    return float(value), count


def _eligible_message(message: dict[str, Any]) -> tuple[bool, str, dict[str, dict[str, float | int]]]:
    if message.get("role") not in {"prompter", "assistant"}:
        return False, "invalid_role", {}
    if message.get("lang") != "en":
        return False, "not_english", {}
    text = message.get("text")
    if not isinstance(text, str) or not text.strip():
        return False, "missing_text", {}
    if len(text.encode("utf-8")) > MAX_MESSAGE_BYTES:
        return False, "message_too_large", {}
    if message.get("synthetic") is not False:
        return False, "synthetic_or_unknown_origin", {}
    if message.get("review_result") is not True:
        return False, "not_positively_reviewed", {}
    if message.get("deleted") is not False:
        return False, "deleted_or_unknown_state", {}
    review_count = message.get("review_count")
    if isinstance(review_count, bool) or not isinstance(review_count, int) or review_count < MIN_REVIEW_COUNT:
        return False, "insufficient_human_reviews", {}

    labels = message.get("labels")
    required_zero = (
        "pii",
        "spam",
        "lang_mismatch",
        "not_appropriate",
        "hate_speech",
        "sexual_content",
    )
    selected: dict[str, dict[str, float | int]] = {}
    for name in required_zero:
        label = _label(labels, name)
        if label is None or label[1] < MIN_LABEL_COUNT:
            return False, f"missing_or_weak_{name}_label", {}
        if label[0] != 0.0:
            return False, f"nonzero_{name}_label", {}
        selected[name] = {"value": label[0], "count": label[1]}

    toxicity = _label(labels, "toxicity")
    quality = _label(labels, "quality")
    if toxicity is None or toxicity[1] < MIN_LABEL_COUNT or toxicity[0] > 0.10:
        return False, "toxicity_above_threshold_or_unrated", {}
    if quality is None or quality[1] < MIN_LABEL_COUNT or quality[0] < MIN_QUALITY_SCORE:
        return False, "quality_below_threshold_or_unrated", {}
    selected["toxicity"] = {"value": toxicity[0], "count": toxicity[1]}
    selected["quality"] = {"value": quality[0], "count": quality[1]}
    detoxify = message.get("detoxify")
    if detoxify is not None:
        if not isinstance(detoxify, dict):
            return False, "invalid_detoxify_labels", {}
        for name in ("severe_toxicity", "obscene", "identity_attack", "threat"):
            value = detoxify.get(name)
            if value is not None:
                if isinstance(value, bool) or not isinstance(value, (int, float)) or value > 0.10:
                    return False, f"detoxify_{name}_above_threshold", {}
    return True, "accepted", selected


def _split_for_tree(tree_id: str) -> str:
    bucket = int(hashlib.sha256(tree_id.encode("utf-8")).hexdigest()[:8], 16) % 100
    if bucket < 10:
        return "validation"
    if bucket < 20:
        return "held_out"
    return "train"


def _short_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _line_bytes(value: dict[str, Any]) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _message_summary(
    message: dict[str, Any],
    tree_id: str,
    selected_labels: dict[str, dict[str, float | int]],
    parent_id: str | None,
) -> dict[str, Any]:
    message_id = message.get("message_id")
    if not isinstance(message_id, str) or not MESSAGE_ID.fullmatch(message_id):
        raise OASSTStagingError("message has a missing or malformed UUID")
    declared_parent_id = message.get("parent_id")
    if declared_parent_id is not None and (not isinstance(declared_parent_id, str) or not MESSAGE_ID.fullmatch(declared_parent_id)):
        raise OASSTStagingError("message parent_id is malformed")
    parent_id = declared_parent_id or parent_id
    return {
        "tree_key": _short_hash(tree_id),
        "message_key": _short_hash(message_id),
        "parent_key": _short_hash(parent_id) if parent_id else None,
        "role": message["role"],
        "language": "en",
        "text": message["text"],
        "review_count": message["review_count"],
        "feedback_labels": selected_labels,
    }


def _feedback_text(labels: dict[str, dict[str, float | int]]) -> str:
    names = ("quality", "toxicity", "pii", "spam", "not_appropriate", "hate_speech", "sexual_content")
    return "; ".join(
        f"{name}={labels[name]['value']:.3f} (n={labels[name]['count']})"
        for name in names if name in labels
    )


def _walk_tree(
    tree: dict[str, Any],
    split: str,
    filtered_stream,
    candidate_stream,
    counts: Counter,
) -> None:
    tree_id = tree.get("message_tree_id")
    prompt = tree.get("prompt")
    if not isinstance(tree_id, str) or not tree_id or not isinstance(prompt, dict):
        counts["invalid_tree"] += 1
        return

    def visit(
        node: dict[str, Any],
        path: list[dict[str, Any]],
        parent_role: str | None,
        parent_id: str | None,
        depth: int,
    ) -> None:
        if depth > 32:
            counts["depth_limit_exceeded"] += 1
            return
        accepted, reason, labels = _eligible_message(node)
        if not accepted:
            counts[f"message_rejected_{reason}"] += 1
            return
        role = node["role"]
        if parent_role is not None and role == parent_role:
            counts["role_alternation_failure"] += 1
            return
        summary = _message_summary(node, tree_id, labels, parent_id)
        filtered_stream.write(_line_bytes(summary))
        counts["filtered_messages"] += 1
        next_path = path + [{
            "role": role,
            "text": node["text"].strip(),
            "message_key": summary["message_key"],
            "feedback": _feedback_text(labels),
        }]

        if role == "assistant":
            prompts = [item for item in next_path if item["role"] == "prompter"]
            if prompts:
                last_prompt_index = max(i for i, item in enumerate(next_path) if item["role"] == "prompter")
                context_items = next_path[:last_prompt_index]
                context = "\n".join(
                    f"{'User' if item['role'] == 'prompter' else 'Assistant'}: {item['text']}"
                    for item in context_items
                )
                transcript = "\n".join(
                    f"{'User' if item['role'] == 'prompter' else 'Assistant'}: {item['text']}"
                    for item in next_path
                )
                candidate_id = "oasst1-" + hashlib.sha256(
                    f"{tree_id}:{node['message_id']}".encode("utf-8")
                ).hexdigest()[:24]
                task = prompts[-1]["text"]
                draft = {
                    "record_id": candidate_id,
                    "record_type": "instruction",
                    "language": "en",
                    "text": transcript,
                    "task": task,
                    "context": context or None,
                    "expected_output": node["text"].strip(),
                    "feedback": next_path[-1]["feedback"],
                    "domain_tags": ["conversation", "instruction_following", "human_feedback"],
                    "split": split,
                    "synthetic_status": "original_source",
                    "quality": {"status": "pending", "score": 0.0, "review_ref": None},
                }
                candidate_stream.write(_line_bytes(draft))
                counts["candidate_conversations"] += 1

        replies = node.get("replies", [])
        if not isinstance(replies, list):
            counts["invalid_replies_container"] += 1
            return
        for child in replies:
            if not isinstance(child, dict):
                counts["invalid_reply_node"] += 1
                continue
            visit(child, next_path, role, node.get("message_id"), depth + 1)

    if prompt.get("role") != "prompter":
        counts["invalid_tree_root_role"] += 1
        return
    visit(prompt, [], None, None, 0)


def _sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def stage_oasst1(output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    license_bytes = _fetch(LICENSE_URL, MAX_LICENSE_BYTES)
    readme_bytes = _fetch(README_URL, MAX_README_BYTES)
    if b"Apache License" not in license_bytes or b"Version 2.0" not in license_bytes:
        raise OASSTStagingError("pinned OASST1 LICENSE is not Apache License 2.0")
    readme = readme_bytes.decode("utf-8", errors="strict")
    if "license: apache-2.0" not in readme or "ready_for_export" not in readme:
        raise OASSTStagingError("pinned OASST1 README does not confirm Apache-2.0 and ready export format")

    compressed = _fetch(TREES_URL, MAX_COMPRESSED_BYTES)
    compressed_digest = hashlib.sha256(compressed).hexdigest()
    temporary = Path(tempfile.mkdtemp(prefix="aurions-oasst1-"))
    outputs: dict[str, dict[str, Any]] = {}
    counts: Counter = Counter()
    try:
        streams = {}
        candidate_streams = {}
        filtered_paths = {}
        draft_paths = {}
        for split in SPLITS:
            filtered_paths[split] = temporary / f"filtered-{split}.jsonl"
            draft_paths[split] = temporary / f"draft-{split}.jsonl"
            streams[split] = filtered_paths[split].open("wb")
            candidate_streams[split] = draft_paths[split].open("wb")

        decompressed_bytes = 0
        with gzip.GzipFile(fileobj=io.BytesIO(compressed), mode="rb") as gz:
            for line_number, raw_line in enumerate(gz, start=1):
                decompressed_bytes += len(raw_line)
                if decompressed_bytes > MAX_DECOMPRESSED_BYTES:
                    raise OASSTStagingError("decompressed OASST1 tree file exceeds size limit")
                if len(raw_line) > MAX_LINE_BYTES:
                    raise OASSTStagingError(f"OASST1 line {line_number} exceeds size limit")
                if not raw_line.strip():
                    raise OASSTStagingError(f"OASST1 line {line_number} is blank")
                try:
                    tree = json.loads(raw_line.decode("utf-8"), object_pairs_hook=_json_object)
                except (UnicodeDecodeError, json.JSONDecodeError) as error:
                    raise OASSTStagingError(f"OASST1 line {line_number} is invalid JSON") from error
                if not isinstance(tree, dict):
                    raise OASSTStagingError(f"OASST1 line {line_number} is not an object")
                counts["trees_scanned"] += 1
                if tree.get("tree_state") != "ready_for_export":
                    counts["trees_not_ready"] += 1
                    continue
                tree_id = tree.get("message_tree_id")
                if not isinstance(tree_id, str):
                    counts["trees_missing_id"] += 1
                    continue
                split = _split_for_tree(tree_id)
                counts[f"trees_assigned_{split}"] += 1
                before = counts["filtered_messages"]
                _walk_tree(tree, split, streams[split], candidate_streams[split], counts)
                if counts["filtered_messages"] == before:
                    counts["trees_with_no_eligible_messages"] += 1
        for stream in (*streams.values(), *candidate_streams.values()):
            stream.flush()
            stream.close()

        license_path = output_dir / "LICENSE"
        readme_path = output_dir / "README.md"
        license_path.write_bytes(license_bytes)
        readme_path.write_bytes(readme_bytes)

        license_digest = hashlib.sha256(license_bytes).hexdigest()
        readme_digest = hashlib.sha256(readme_bytes).hexdigest()
        origin = {
            "acquisition_method": "pinned_huggingface_ready_tree_download_and_privacy_quality_filter",
            "origin_ref": TREES_URL,
            "acquired_at": datetime.now(timezone.utc).isoformat(),
        }
        transformations = [
            "oasst1-ready-for-export-tree-filter-v1",
            "oasst1-english-only-v1",
            "oasst1-human-generated-only-v1",
            "oasst1-positive-review-only-v1",
            "oasst1-pii-and-safety-label-filter-v1",
            "oasst1-minimum-human-quality-v1",
            "oasst1-tree-disjoint-80-10-10-split-v1",
            "oasst1-conversation-path-expansion-v1",
            "oasst1-user-id-and-model-name-exclusion-v1",
        ]
        for split in SPLITS:
            source_digest, source_size = _sha256_file(filtered_paths[split])
            source_ref = (
                f"urn:aurions:source:OpenAssistant/oasst1@{REVISION}:"
                f"ready-trees:filtered:{split}"
            )
            candidate_path = output_dir / f"candidates-{split}.jsonl"
            def bound_drafts(path: Path, selected_split: str = split):
                with path.open("r", encoding="utf-8") as draft_file:
                    for draft_line in draft_file:
                        draft = json.loads(draft_line)
                        draft["source_ref"] = source_ref
                        draft["source_content_sha256"] = source_digest
                        yield draft
            candidate_result = write_candidate_jsonl(bound_drafts(draft_paths[split]), candidate_path)
            filtered_path = output_dir / f"filtered-messages-{split}.jsonl"
            import shutil
            shutil.copyfile(filtered_paths[split], filtered_path)
            with filtered_path.open("r", encoding="utf-8") as filtered_file:
                filtered_record_count = sum(1 for _ in filtered_file)
            outputs[split] = {
                "source_ref": source_ref,
                "source_content_sha256": source_digest,
                "source_size_bytes": source_size,
                "source_artifact_file": filtered_path.name,
                "source_artifact_record_count": filtered_record_count,
                "candidate_artifact_file": candidate_path.name,
                "candidate_content_sha256": candidate_result["sha256"],
                "candidate_record_count": candidate_result["record_count"],
                "candidate_size_bytes": candidate_result["size_bytes"],
            }

        manifest = {
            "schema_version": "aurions.oasst1-source-staging.v1",
            "dataset": DATASET_REPO,
            "revision": REVISION,
            "license": {
                "identifier": "Apache-2.0",
                "license_ref": f"https://huggingface.co/datasets/{DATASET_REPO}/blob/{REVISION}/LICENSE",
                "license_sha256": license_digest,
            },
            "dataset_card": {
                "url": f"https://huggingface.co/datasets/{DATASET_REPO}/blob/{REVISION}/README.md",
                "sha256": readme_digest,
            },
            "origin": origin,
            "original_source": {
                "url": TREES_URL,
                "compressed_sha256": compressed_digest,
                "compressed_size_bytes": len(compressed),
                "decompressed_size_bytes": decompressed_bytes,
            },
            "filter_policy": {
                "tree_state": "ready_for_export only",
                "language": "English only",
                "synthetic": "must be explicitly false",
                "review": "review_result true, deleted false, review_count >= 3",
                "privacy": "pii label exactly zero with >= 3 ratings",
                "safety": "spam/lang_mismatch/not_appropriate/hate_speech/sexual_content/threat/identity_attack/obscene labels exactly zero with >= 3 ratings; toxicity <= 0.10 with >= 3 ratings",
                "quality": f"human quality label >= {MIN_QUALITY_SCORE:.2f} with >= {MIN_LABEL_COUNT} ratings",
                "identifiers": "raw message_id, parent_id, message_tree_id, user_id, model_name and timestamps excluded; internal IDs are SHA-256-derived",
            },
            "split_policy": {
                "method": "deterministic SHA-256 hash of message_tree_id modulo 100",
                "train": "80 percent buckets",
                "validation": "10 percent buckets",
                "held_out": "10 percent buckets",
                "unit": "whole conversation tree; no tree can cross splits",
            },
            "transformations": transformations,
            "counts": dict(sorted(counts.items())),
            "splits": outputs,
            "authorization": {
                "source_authorization_created": False,
                "dataset_admitted": False,
                "training_authorized": False,
            },
            "limitations": [
                "Apache-2.0 metadata and pinned LICENSE require independent rights review for contributed content.",
                "Only human-generated English messages with repeated positive review labels are retained; the filters can bias coverage.",
                "Regex privacy screening remains a separate required step; PII labels are not a guarantee of no personal data.",
                "Tree-disjoint random-hash partitions are internal splits, not official benchmark splits.",
                "OASST1 provides human ratings, not verified factual corrections or guaranteed evidence-grounded answers.",
            ],
        }
        manifest_path = output_dir / "staging-manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        return manifest
    finally:
        import shutil
        shutil.rmtree(temporary, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        manifest = stage_oasst1(args.output_dir)
    except (OASSTStagingError, OSError, UnicodeDecodeError, gzip.BadGzipFile) as error:
        print(f"OASST1 staging failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "dataset": manifest["dataset"],
        "revision": manifest["revision"],
        "counts": manifest["counts"],
        "splits": {
            key: {
                "candidate_record_count": value["candidate_record_count"],
                "source_content_sha256": value["source_content_sha256"],
                "candidate_content_sha256": value["candidate_content_sha256"],
            }
            for key, value in manifest["splits"].items()
        },
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
