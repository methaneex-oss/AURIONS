from __future__ import annotations

import unittest

from aurions_ml.corpus_quality import CorpusQualityError, normalize_text, screen_corpus, screen_privacy_signals


class CorpusQualityTests(unittest.TestCase):
    def test_normalization_is_unicode_case_and_whitespace_stable(self):
        self.assertEqual(normalize_text("  ＡURIONS\n  DATA "), "aurions data")

    def test_privacy_signals_are_counted_without_emitting_matched_values(self):
        report = screen_corpus([{
            "record_id": "privacy-1",
            "text": "Contact jane.doe@example.org or call +1 212 555 0198. SSN 123-45-6789. api_key=sk_test_secret_value_12345",
        }])
        self.assertEqual(report["privacy_flagged_record_count"], 1)
        signals = report["privacy_flags"][0]["signal_counts"]
        self.assertEqual(signals["email_like"], 1)
        self.assertEqual(signals["ssn_like"], 1)
        self.assertGreaterEqual(signals["phone_or_numeric_identifier_like"], 1)
        self.assertEqual(signals["credential_assignment_like"], 1)
        serialized = str(report)
        self.assertNotIn("jane.doe@example.org", serialized)
        self.assertNotIn("123-45-6789", serialized)
        self.assertNotIn("sk_test_secret_value_12345", serialized)
        self.assertEqual(report["approval_state"], "blocked_pending_review")

    def test_plain_numeric_runs_in_math_are_not_phone_flags(self):
        report = screen_corpus([{
            "record_id": "math-1",
            "text": "A calculation gives 252000000, 10440000 and 6000-600-150-1200-2000 as intermediate values.",
        }])
        self.assertEqual(report["privacy_flagged_record_count"], 0)

    def test_privacy_only_screen_flags_without_simhash_and_never_emits_values(self):
        report = screen_privacy_signals([
            {"record_id": "safe", "text": "A plain mathematical reasoning record."},
            {"record_id": "flagged", "text": "Call +1 212 555 0198 for the result."},
        ])
        self.assertEqual(report["record_count"], 2)
        self.assertEqual(report["privacy_flagged_record_count"], 1)
        self.assertEqual(report["privacy_flags"][0]["record_id"], "flagged")
        self.assertNotIn("212 555 0198", str(report))
        self.assertEqual(report["approval_state"], "blocked_pending_review")

    def test_privacy_only_screen_rejects_duplicate_ids_and_missing_text(self):
        with self.assertRaises(CorpusQualityError):
            screen_privacy_signals([
                {"record_id": "same", "text": "first"},
                {"record_id": "same", "text": "second"},
            ])
        with self.assertRaises(CorpusQualityError):
            screen_privacy_signals([{"record_id": "missing", "text": ""}])

    def test_exact_duplicates_are_detected_after_normalization(self):
        report = screen_corpus([
            {"record_id": "a", "text": "A short source passage with enough words to make a useful record."},
            {"record_id": "b", "text": "  A SHORT source passage with enough words to make a useful record.  "},
        ])
        self.assertEqual(report["exact_duplicate_group_count"], 1)
        self.assertEqual(report["exact_duplicate_groups"][0]["record_ids"], ["a", "b"])
        self.assertEqual(report["approval_state"], "blocked_pending_review")

    def test_near_duplicates_are_flagged_for_human_review(self):
        first = " ".join(f"token{i}" for i in range(80))
        second_tokens = [f"token{i}" for i in range(80)]
        second_tokens[40] = "replacement"
        report = screen_corpus([
            {"record_id": "near-a", "text": first},
            {"record_id": "near-b", "text": " ".join(second_tokens)},
        ])
        self.assertEqual(report["near_duplicate_pair_count"], 1)
        self.assertLessEqual(report["near_duplicate_pairs"][0]["simhash_hamming_distance"], 10)

    def test_pair_budget_overflow_marks_scan_incomplete(self):
        shared_text = " ".join(["common"] * 60)
        records = [
            {"record_id": f"r{i}", "text": shared_text}
            for i in range(8)
        ]
        report = screen_corpus(
            records,
            max_candidate_pairs=1,
            max_band_document_frequency=200,
        )
        self.assertFalse(report["scan_complete"])
        self.assertEqual(report["approval_state"], "blocked_pending_review")

    def test_short_text_and_skipped_common_bands_block_approval(self):
        short = screen_corpus([{"record_id": "short", "text": "too brief"}])
        self.assertEqual(short["records_with_text"], 1)
        self.assertEqual(short["records_below_near_duplicate_minimum_length"], ["short"])
        self.assertEqual(short["approval_state"], "blocked_pending_review")

        shared = " ".join(f"word{i}" for i in range(80))
        common = screen_corpus(
            [{"record_id": f"c{i}", "text": shared} for i in range(3)],
            max_band_document_frequency=2,
        )
        self.assertFalse(common["scan_complete"])
        self.assertGreater(common["near_duplicate_method"]["skipped_common_band_count"], 0)
        self.assertEqual(common["approval_state"], "blocked_pending_review")

    def test_jsonl_cli_writes_report_without_exposing_source_text(self):
        import json
        import tempfile
        from pathlib import Path
        from aurions_ml.corpus_quality import main

        text = " ".join(f"word{i}" for i in range(80))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "candidate.jsonl"
            report_path = Path(directory) / "quality.json"
            source.write_text(
                json.dumps({"record_id": "cli-record", "text": text}) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(main(["--input", str(source), "--output", str(report_path)]), 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["record_count"], 1)
            self.assertNotIn(text, report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["approval_state"], "screen_only_not_quality_approval")

    def test_duplicate_ids_and_invalid_bounds_fail_closed(self):
        with self.assertRaises(CorpusQualityError):
            screen_corpus([
                {"record_id": "same", "text": "one two three"},
                {"record_id": "same", "text": "four five six"},
            ])
        with self.assertRaises(CorpusQualityError):
            screen_corpus([], shingle_size=2)


if __name__ == "__main__":
    unittest.main()
