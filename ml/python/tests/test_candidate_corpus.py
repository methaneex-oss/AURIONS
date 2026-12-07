from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from aurions_ml.candidate_corpus import (
    CandidateCorpusError,
    from_gsm8k,
    from_aqua_rat,
    from_svamp,
    from_loc_book,
    from_openalex,
    from_strategyqa,
    from_wikidata,
    write_candidate_jsonl,
)


SOURCE_REF = "https://example.org/source/split.jsonl"
SOURCE_DIGEST = "a" * 64


class CandidateCorpusTests(unittest.TestCase):
    def test_gsm8k_preserves_problem_solution_and_final_answer(self):
        record = from_gsm8k(
            {
                "question": "What is 40 plus 2?",
                "answer": "Add 40 + 2 = <<40+2=42>>42.\n#### 42",
            },
            source_ref=SOURCE_REF,
            source_content_sha256=SOURCE_DIGEST,
            split="train",
        )
        self.assertEqual(record["record_type"], "reasoning")
        self.assertEqual(record["expected_output"], "42")
        self.assertIn("Worked solution", record["text"])
        self.assertEqual(record["quality"]["status"], "pending")

    def test_gsm8k_rejects_missing_final_answer_marker(self):
        with self.assertRaises(CandidateCorpusError):
            from_gsm8k(
                {"question": "Question?", "answer": "No checked final marker."},
                source_ref=SOURCE_REF,
                source_content_sha256=SOURCE_DIGEST,
                split="train",
            )

    def test_strategyqa_preserves_boolean_and_unlabeled_test_state(self):
        labeled = from_strategyqa(
            {"qid": "abc123", "question": "Is water wet?", "answer": True, "decomposition": ["Define water.", "Assess wetness."]},
            source_ref=SOURCE_REF,
            source_content_sha256=SOURCE_DIGEST,
            split="train",
        )
        blind = from_strategyqa(
            {"qid": "def456", "question": "Can this be done offline?", "answer": None, "decomposition": []},
            source_ref=SOURCE_REF,
            source_content_sha256=SOURCE_DIGEST,
            split="held_out",
        )
        self.assertEqual(labeled["expected_output"], "Yes")
        self.assertIn("Reasoning decomposition", labeled["text"])
        self.assertNotIn("expected_output", blind)
        self.assertNotIn("reasoning_evidence", blind)

    def test_wikidata_keeps_structured_claims_without_prose_expansion(self):
        record = from_wikidata(
            {
                "entity_id": "Q42",
                "label_en": "Douglas Adams",
                "description_en": "English writer and humorist",
                "sourced_claims": [
                    {"property_id": "P31", "statement": {"value": "Q5"}},
                    {"property_id": "P106", "statement": {"value": "Q6625963"}},
                    {"property_id": "P569", "statement": {"value": "+1952-03-11T00:00:00Z"}},
                ],
            },
            source_ref=SOURCE_REF,
            source_content_sha256=SOURCE_DIGEST,
        )
        self.assertEqual(record["record_type"], "knowledge")
        self.assertIn("Referenced structured claims (JSON)", record["text"])
        self.assertEqual(record["record_id"], "wikidata-q42")

    def test_openalex_excludes_author_abstract_and_fulltext_fields(self):
        record = from_openalex(
            {
                "title": "A Study of Systems",
                "doi": "https://doi.org/10.1234/example",
                "publication_year": 2020,
                "primary_topic": {"display_name": "Systems Science", "domain": "Physical Sciences", "field": "Engineering"},
                "source_name": "Example Journal",
                "cited_by_count": 17,
                "is_open_access": True,
                "referenced_works": ["https://openalex.org/W1"],
                "abstract": "This must not be copied.",
                "authorships": [{"author": {"display_name": "Private Author"}}],
            },
            source_ref=SOURCE_REF,
            source_content_sha256=SOURCE_DIGEST,
        )
        self.assertIn("A Study of Systems", record["text"])
        self.assertNotIn("must not be copied", record["text"])
        self.assertNotIn("Private Author", record["text"])

    def test_loc_book_candidate_preserves_source_text_and_provenance_identity(self):
        record = from_loc_book(
            "A complete source text.",
            source_id="unk83015035",
            source_ref="https://www.loc.gov/item/unk83015035/",
            source_content_sha256=SOURCE_DIGEST,
        )
        self.assertEqual(record["record_id"], "loc-unk83015035")
        self.assertEqual(record["text"], "A complete source text.")

    def test_aqua_rat_preserves_options_rationale_and_correct_option(self):
        record = from_aqua_rat(
            {
                "question": "What is 3 times 4?",
                "options": ["A) 7", "B) 12", "C) 9", "D) 16", "E) 24"],
                "rationale": "Multiply 3 by 4 to obtain 12. Answer is B.",
                "correct": "B",
            },
            source_ref=SOURCE_REF,
            source_content_sha256=SOURCE_DIGEST,
            split="train",
        )
        self.assertEqual(record["record_type"], "reasoning")
        self.assertEqual(record["expected_output"], "B: 12")
        self.assertIn("Worked rationale", record["text"])
        self.assertIn("B) 12", record["text"])
        self.assertEqual(record["quality"]["status"], "pending")

    def test_aqua_rat_rejects_duplicate_or_missing_option_labels(self):
        with self.assertRaises(CandidateCorpusError):
            from_aqua_rat(
                {
                    "question": "Question?",
                    "options": ["A) 1", "A) 2", "C) 3", "D) 4", "E) 5"],
                    "rationale": "Reason.",
                    "correct": "A",
                },
                source_ref=SOURCE_REF,
                source_content_sha256=SOURCE_DIGEST,
                split="train",
            )

    def test_svamp_is_held_out_and_preserves_equation_as_evidence(self):
        record = from_svamp(
            {
                "ID": "chal-1",
                "Body": "There are 12 apples.",
                "Question": "How many remain after 5 are eaten?",
                "Equation": "(12.0 - 5.0)",
                "Answer": 7.0,
                "Type": "Subtraction",
            },
            source_ref=SOURCE_REF,
            source_content_sha256=SOURCE_DIGEST,
        )
        self.assertEqual(record["split"], "held_out")
        self.assertEqual(record["expected_output"], "7")
        self.assertEqual(record["reasoning_evidence"], "(12.0 - 5.0)")
        self.assertIn("structural_robustness", record["domain_tags"])

    def test_svamp_cannot_be_converted_to_training_split(self):
        with self.assertRaises(CandidateCorpusError):
            from_svamp(
                {
                    "ID": "chal-3",
                    "Body": "Body",
                    "Question": "Question?",
                    "Equation": "1 + 1",
                    "Answer": 2,
                    "Type": "Addition",
                },
                source_ref=SOURCE_REF,
                source_content_sha256=SOURCE_DIGEST,
                split="train",
            )

    def test_svamp_rejects_non_numeric_answer(self):
        with self.assertRaises(CandidateCorpusError):
            from_svamp(
                {
                    "ID": "chal-2",
                    "Body": "Body",
                    "Question": "Question?",
                    "Equation": "1 + 1",
                    "Answer": "2",
                    "Type": "Addition",
                },
                source_ref=SOURCE_REF,
                source_content_sha256=SOURCE_DIGEST,
            )

    def test_candidate_writer_is_deterministic_and_rejects_duplicate_ids(self):
        record = from_gsm8k(
            {"question": "What is 1+1?", "answer": "1+1 = <<1+1=2>>2.\n#### 2"},
            source_ref=SOURCE_REF,
            source_content_sha256=SOURCE_DIGEST,
            split="train",
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidates.jsonl"
            first = write_candidate_jsonl([record], path)
            raw = path.read_bytes()
            second = write_candidate_jsonl([record], path)
            self.assertEqual(first["sha256"], second["sha256"])
            self.assertEqual(raw, path.read_bytes())
            parsed = json.loads(raw.decode("utf-8"))
            self.assertEqual(parsed["record_id"], record["record_id"])
            self.assertFalse(first["training_authorized"])
            with self.assertRaises(CandidateCorpusError):
                write_candidate_jsonl([record, record], path)


if __name__ == "__main__":
    unittest.main()
