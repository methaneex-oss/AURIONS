"""Convert vetted source-specific rows into unadmitted corpus candidate records.

Candidate records are not canonical admitted records. They carry only the
source identity and digest needed for later binding to an AdmissionResult.
They do not create source authorization, quality approval, or training rights.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SPLITS = {"train", "validation", "held_out"}
_FINAL_ANSWER = re.compile(r"####\s*(.+?)\s*$", re.MULTILINE)


class CandidateCorpusError(ValueError):
    """Source row cannot be converted into a safe candidate record."""


_CANDIDATE_REQUIRED = {
    "record_id", "record_type", "language", "text", "source_ref",
    "source_content_sha256", "split", "synthetic_status", "quality",
}
_CANDIDATE_OPTIONAL = {
    "task", "context", "expected_output", "reasoning_evidence",
    "outcome", "feedback", "domain_tags",
}


def validate_candidate_record(record: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(record, Mapping):
        raise CandidateCorpusError("candidate record must be an object")
    keys = set(record)
    missing = _CANDIDATE_REQUIRED - keys
    unknown = keys - _CANDIDATE_REQUIRED - _CANDIDATE_OPTIONAL
    if missing:
        raise CandidateCorpusError(f"candidate record is missing fields: {', '.join(sorted(missing))}")
    if unknown:
        raise CandidateCorpusError(f"candidate record has unknown fields: {', '.join(sorted(unknown))}")
    record_id = record["record_id"]
    if not isinstance(record_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", record_id):
        raise CandidateCorpusError("record_id is invalid")
    if record["record_type"] not in {"knowledge", "instruction", "reasoning", "experience", "feedback"}:
        raise CandidateCorpusError("record_type is invalid")
    if record["language"] != "en":
        raise CandidateCorpusError("Foundation Corpus v1 candidates must be English")
    if not isinstance(record["text"], str) or not record["text"].strip() or len(record["text"].encode("utf-8")) > 1_000_000:
        raise CandidateCorpusError("candidate text must be non-empty and at most one megabyte")
    if not isinstance(record["source_ref"], str) or not record["source_ref"].strip() or len(record["source_ref"]) > 512:
        raise CandidateCorpusError("source_ref must be non-empty and at most 512 characters")
    if not isinstance(record["source_content_sha256"], str) or _SHA256.fullmatch(record["source_content_sha256"]) is None:
        raise CandidateCorpusError("source_content_sha256 must be a lowercase SHA-256 digest")
    if record["split"] not in _SPLITS:
        raise CandidateCorpusError("split must be train, validation or held_out")
    if record["synthetic_status"] not in {"original_source", "simulation", "synthetic_example"}:
        raise CandidateCorpusError("synthetic_status is invalid")
    for field in ("task", "context", "expected_output", "reasoning_evidence", "outcome", "feedback"):
        if field in record and record[field] is not None and not isinstance(record[field], str):
            raise CandidateCorpusError(f"{field} must be a string or null")
    tags = record.get("domain_tags", [])
    if (not isinstance(tags, list) or len(tags) > 64 or
            any(not isinstance(tag, str) or not tag.strip() or len(tag) > 128 for tag in tags) or
            len(set(tags)) != len(tags)):
        raise CandidateCorpusError("domain_tags must be unique non-empty strings (maximum 64)")
    quality = record["quality"]
    if not isinstance(quality, Mapping) or set(quality) != {"status", "score", "review_ref"}:
        raise CandidateCorpusError("quality must contain exactly status, score and review_ref")
    if quality["status"] not in {"pending", "approved", "rejected"}:
        raise CandidateCorpusError("quality.status is invalid")
    if (isinstance(quality["score"], bool) or not isinstance(quality["score"], (int, float))
            or not 0 <= quality["score"] <= 1):
        raise CandidateCorpusError("quality.score must be between 0 and 1")
    if quality["review_ref"] is not None and not isinstance(quality["review_ref"], str):
        raise CandidateCorpusError("quality.review_ref must be a string or null")
    if quality["status"] == "approved" and not quality["review_ref"]:
        raise CandidateCorpusError("approved quality requires a review_ref")
    return dict(record)


def _base_candidate(
    *,
    record_id: str,
    record_type: str,
    text: str,
    source_ref: str,
    source_content_sha256: str,
    split: str,
    **optional: Any,
) -> dict[str, Any]:
    if not isinstance(record_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", record_id):
        raise CandidateCorpusError("record_id is invalid")
    if record_type not in {"knowledge", "instruction", "reasoning", "experience", "feedback"}:
        raise CandidateCorpusError("record_type is invalid")
    if not isinstance(text, str) or not text.strip():
        raise CandidateCorpusError("candidate text must be non-empty")
    if not isinstance(source_ref, str) or not source_ref.strip():
        raise CandidateCorpusError("source_ref must be non-empty")
    if not isinstance(source_content_sha256, str) or _SHA256.fullmatch(source_content_sha256) is None:
        raise CandidateCorpusError("source_content_sha256 must be a lowercase SHA-256 digest")
    if split not in _SPLITS:
        raise CandidateCorpusError("split must be train, validation or held_out")
    candidate = {
        "record_id": record_id,
        "record_type": record_type,
        "language": "en",
        "text": text,
        "source_ref": source_ref,
        "source_content_sha256": source_content_sha256,
        "split": split,
        "synthetic_status": "original_source",
        "quality": {"status": "pending", "score": 0.0, "review_ref": None},
    }
    for key, value in optional.items():
        if value is not None:
            candidate[key] = value
    return candidate


def from_gsm8k(
    row: Mapping[str, Any],
    *,
    source_ref: str,
    source_content_sha256: str,
    split: str,
) -> dict[str, Any]:
    question, answer = row.get("question"), row.get("answer")
    if not isinstance(question, str) or not question.strip() or not isinstance(answer, str) or not answer.strip():
        raise CandidateCorpusError("GSM8K row requires question and answer strings")
    final = _FINAL_ANSWER.search(answer)
    if final is None:
        raise CandidateCorpusError("GSM8K answer lacks its checked final-answer marker")
    record_id = "gsm8k-" + hashlib.sha256(question.encode("utf-8")).hexdigest()[:24]
    return _base_candidate(
        record_id=record_id,
        record_type="reasoning",
        text=f"Problem:\n{question.strip()}\n\nWorked solution:\n{answer.strip()}",
        task=question.strip(),
        expected_output=final.group(1).strip(),
        reasoning_evidence=answer.strip(),
        domain_tags=["mathematics", "arithmetic", "multi_step_reasoning"],
        source_ref=source_ref,
        source_content_sha256=source_content_sha256,
        split=split,
    )


def from_strategyqa(
    row: Mapping[str, Any],
    *,
    source_ref: str,
    source_content_sha256: str,
    split: str,
) -> dict[str, Any]:
    qid, question = row.get("qid"), row.get("question")
    answer = row.get("answer")
    decomposition = row.get("decomposition")
    if not isinstance(qid, str) or not qid.strip() or not isinstance(question, str) or not question.strip():
        raise CandidateCorpusError("StrategyQA row requires qid and question")
    if answer is not None and not isinstance(answer, bool):
        raise CandidateCorpusError("StrategyQA answer must be boolean or null")
    if not isinstance(decomposition, list) or any(not isinstance(step, str) for step in decomposition):
        raise CandidateCorpusError("StrategyQA decomposition must be an array of strings")
    steps = "\n".join(f"{index}. {step}" for index, step in enumerate(decomposition, start=1))
    text = f"Question:\n{question.strip()}"
    if steps:
        text += f"\n\nReasoning decomposition:\n{steps}"
    expected = None if answer is None else ("Yes" if answer else "No")
    return _base_candidate(
        record_id="strategyqa-" + qid,
        record_type="reasoning",
        text=text,
        task=question.strip(),
        expected_output=expected,
        reasoning_evidence=steps or None,
        domain_tags=["multi_hop_reasoning", "general_knowledge"],
        source_ref=source_ref,
        source_content_sha256=source_content_sha256,
        split=split,
    )


def from_wikidata(
    row: Mapping[str, Any],
    *,
    source_ref: str,
    source_content_sha256: str,
    split: str = "train",
) -> dict[str, Any]:
    entity_id = row.get("entity_id")
    label = row.get("label_en")
    description = row.get("description_en")
    claims = row.get("sourced_claims")
    if not isinstance(entity_id, str) or not re.fullmatch(r"Q[1-9][0-9]*", entity_id):
        raise CandidateCorpusError("Wikidata entity_id is invalid")
    if not isinstance(label, str) or not label.strip():
        raise CandidateCorpusError("Wikidata label_en is required")
    if not isinstance(description, str) or not description.strip():
        raise CandidateCorpusError("Wikidata description_en is required")
    if not isinstance(claims, list) or len(claims) < 3:
        raise CandidateCorpusError("Wikidata candidate requires at least three sourced claims")
    claims_json = json.dumps(claims, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    text = (
        f"Entity: {label.strip()}\n"
        f"Description: {description.strip()}\n"
        f"Referenced structured claims (JSON):\n{claims_json}"
    )
    return _base_candidate(
        record_id=f"wikidata-{entity_id.lower()}",
        record_type="knowledge",
        text=text,
        domain_tags=["structured_knowledge", "wikidata"],
        source_ref=source_ref,
        source_content_sha256=source_content_sha256,
        split=split,
    )


def from_openalex(
    row: Mapping[str, Any],
    *,
    source_ref: str,
    source_content_sha256: str,
    split: str = "train",
) -> dict[str, Any]:
    title, doi, year = row.get("title"), row.get("doi"), row.get("publication_year")
    topic = row.get("primary_topic")
    if not isinstance(title, str) or not title.strip():
        raise CandidateCorpusError("OpenAlex title is required")
    if not isinstance(doi, str) or not doi.startswith("https://doi.org/"):
        raise CandidateCorpusError("OpenAlex DOI is invalid")
    if not isinstance(year, int):
        raise CandidateCorpusError("OpenAlex publication_year must be an integer")
    if not isinstance(topic, Mapping) or not isinstance(topic.get("display_name"), str):
        raise CandidateCorpusError("OpenAlex primary_topic is required")
    source_name = row.get("source_name")
    domain = topic.get("domain")
    field = topic.get("field")
    references = row.get("referenced_works")
    if not isinstance(references, list):
        references = []
    text = (
        f"Scholarly work: {title.strip()}\n"
        f"Publication year: {year}\n"
        f"Primary topic: {topic['display_name']}\n"
        f"Research domain: {domain or 'unspecified'}\n"
        f"Research field: {field or 'unspecified'}\n"
        f"Publication source: {source_name or 'unspecified'}\n"
        f"Open access: {bool(row.get('is_open_access'))}\n"
        f"Citation count at acquisition: {row.get('cited_by_count', 0)}\n"
        f"Referenced work count: {len(references)}"
    )
    tags = ["scholarly_metadata"]
    if isinstance(domain, str) and domain:
        tags.append(domain.casefold().replace(" ", "_"))
    if isinstance(field, str) and field:
        tags.append(field.casefold().replace(" ", "_"))
    # OpenAlex domain and field labels can normalize to the same tag.
    tags = list(dict.fromkeys(tags))
    return _base_candidate(
        record_id="openalex-" + hashlib.sha256(doi.encode("utf-8")).hexdigest()[:24],
        record_type="knowledge",
        text=text,
        domain_tags=tags,
        source_ref=source_ref,
        source_content_sha256=source_content_sha256,
        split=split,
    )


def from_loc_book(
    text: str,
    *,
    source_id: str,
    source_ref: str,
    source_content_sha256: str,
    split: str = "train",
) -> dict[str, Any]:
    if not isinstance(source_id, str) or not source_id.strip():
        raise CandidateCorpusError("LOC source_id is required")
    return _base_candidate(
        record_id="loc-" + re.sub(r"[^A-Za-z0-9._:-]", "-", source_id)[:80],
        record_type="knowledge",
        text=text,
        domain_tags=["history", "biography", "long_form_prose"],
        source_ref=source_ref,
        source_content_sha256=source_content_sha256,
        split=split,
    )



def from_aqua_rat(
    row: Mapping[str, Any],
    *,
    source_ref: str,
    source_content_sha256: str,
    split: str,
) -> dict[str, Any]:
    question = row.get("question")
    options = row.get("options")
    rationale = row.get("rationale")
    correct = row.get("correct")
    if not isinstance(question, str) or not question.strip():
        raise CandidateCorpusError("AQuA-RAT row requires a question")
    if not isinstance(options, list) or len(options) != 5:
        raise CandidateCorpusError("AQuA-RAT row requires exactly five options")
    normalized_options = []
    for option in options:
        if not isinstance(option, str):
            raise CandidateCorpusError("AQuA-RAT options must be strings")
        match = re.match(r"^([A-E])[)\].:-]\s*(.+)$", option.strip())
        if match is None or not match.group(2).strip():
            raise CandidateCorpusError("AQuA-RAT options must have A-E labels and non-empty values")
        normalized_options.append((match.group(1), match.group(2).strip()))
    if {label for label, _ in normalized_options} != set("ABCDE"):
        raise CandidateCorpusError("AQuA-RAT option labels must be exactly A, B, C, D and E")
    if len({value.casefold() for _, value in normalized_options}) != 5:
        raise CandidateCorpusError("AQuA-RAT options must be distinct")
    if not isinstance(correct, str) or correct not in set("ABCDE"):
        raise CandidateCorpusError("AQuA-RAT correct option must be A-E")
    if not isinstance(rationale, str) or not rationale.strip():
        raise CandidateCorpusError("AQuA-RAT row requires a worked rationale")
    options_text = "\\n".join(f"{label}) {value}" for label, value in normalized_options)
    correct_value = dict(normalized_options)[correct]
    return _base_candidate(
        record_id="aqua-rat-" + hashlib.sha256(question.strip().encode("utf-8")).hexdigest()[:24],
        record_type="reasoning",
        text=f"Problem:\\n{question.strip()}\\n\\nOptions:\\n{options_text}\\n\\nWorked rationale:\\n{rationale.strip()}",
        task=question.strip(),
        expected_output=f"{correct}: {correct_value}",
        reasoning_evidence=rationale.strip(),
        domain_tags=["mathematics", "algebra", "multi_step_reasoning", "multiple_choice"],
        source_ref=source_ref,
        source_content_sha256=source_content_sha256,
        split=split,
    )


def from_svamp(
    row: Mapping[str, Any],
    *,
    source_ref: str,
    source_content_sha256: str,
    split: str = "held_out",
) -> dict[str, Any]:
    record_id, body, question = row.get("ID"), row.get("Body"), row.get("Question")
    equation, answer, problem_type = row.get("Equation"), row.get("Answer"), row.get("Type")
    if not isinstance(record_id, str) or not re.fullmatch(r"chal-[0-9]+", record_id):
        raise CandidateCorpusError("SVAMP ID is invalid")
    if not isinstance(body, str) or not body.strip() or not isinstance(question, str) or not question.strip():
        raise CandidateCorpusError("SVAMP row requires non-empty Body and Question")
    if not isinstance(equation, str) or not equation.strip():
        raise CandidateCorpusError("SVAMP row requires its annotated equation")
    if isinstance(answer, bool) or not isinstance(answer, (int, float)):
        raise CandidateCorpusError("SVAMP Answer must be numeric")
    from decimal import Decimal, InvalidOperation
    try:
        numeric_answer = Decimal(str(answer))
    except InvalidOperation as error:
        raise CandidateCorpusError("SVAMP Answer is not a finite decimal") from error
    if not numeric_answer.is_finite():
        raise CandidateCorpusError("SVAMP Answer is not finite")
    normalized_answer = format(numeric_answer.normalize(), "f")
    if not isinstance(problem_type, str) or not problem_type.strip():
        raise CandidateCorpusError("SVAMP Type is required")
    task = f"{body.strip()}\\nQuestion: {question.strip()}"
    return _base_candidate(
        record_id="svamp-" + record_id,
        record_type="reasoning",
        text=f"Problem:\\n{task}\\n\\nAnnotated equation:\\n{equation.strip()}",
        task=task,
        expected_output=normalized_answer,
        reasoning_evidence=equation.strip(),
        domain_tags=["mathematics", "arithmetic", "word_problems", "structural_robustness", problem_type.casefold().replace(" ", "_")],
        source_ref=source_ref,
        source_content_sha256=source_content_sha256,
        split=split,
    )

def write_candidate_jsonl(
    records: Iterable[Mapping[str, Any]],
    path: Path,
) -> dict[str, Any]:
    """Write deterministic unadmitted candidate JSONL with duplicate-ID rejection."""
    seen: set[str] = set()
    digest = hashlib.sha256()
    count = 0
    size = 0
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        with temporary.open("wb") as stream:
            for record in records:
                record = validate_candidate_record(record)
                record_id = record.get("record_id")
                if not isinstance(record_id, str) or record_id in seen:
                    raise CandidateCorpusError("candidate JSONL contains a missing or duplicate record_id")
                seen.add(record_id)
                raw = (json.dumps(dict(record), ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
                stream.write(raw)
                digest.update(raw)
                count += 1
                size += len(raw)
            stream.flush()
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return {
        "path": str(destination),
        "record_count": count,
        "size_bytes": size,
        "sha256": digest.hexdigest(),
        "admission_state": "not_admitted",
        "training_authorized": False,
    }
