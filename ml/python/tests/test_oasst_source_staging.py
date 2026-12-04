from __future__ import annotations

import gzip
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurions_ml.oasst_source_staging import (
    LICENSE_URL,
    README_URL,
    TREES_URL,
    _eligible_message,
    _split_for_tree,
    stage_oasst1,
)


def _message(message_id, role, text, *, parent_id=None, synthetic=False, pii=0.0):
    labels = {
        name: {"value": 0.0, "count": 3}
        for name in (
            "spam", "lang_mismatch", "pii", "not_appropriate",
            "hate_speech", "sexual_content",
        )
    }
    labels["pii"]["value"] = pii
    labels["quality"] = {"value": 0.9, "count": 3}
    labels["toxicity"] = {"value": 0.0, "count": 3}
    return {
        "message_id": message_id,
        "parent_id": parent_id,
        "user_id": "private-user-uuid-must-not-be-exported",
        "model_name": "private-model-metadata-must-not-be-exported",
        "text": text,
        "role": role,
        "lang": "en",
        "review_count": 3,
        "review_result": True,
        "deleted": False,
        "synthetic": synthetic,
        "labels": labels,
        "replies": [],
    }


class OASSTSourceStagingTests(unittest.TestCase):
    def test_message_filter_requires_human_origin_reviews_and_zero_pii(self):
        accepted = _message("11111111-1111-4111-8111-111111111111", "prompter", "Explain gravity.")
        self.assertTrue(_eligible_message(accepted)[0])
        synthetic = dict(accepted, synthetic=True)
        self.assertEqual(_eligible_message(synthetic)[1], "synthetic_or_unknown_origin")
        pii = _message(
            "22222222-2222-4222-8222-222222222222",
            "assistant",
            "PII-bearing message",
            pii=0.25,
        )
        self.assertEqual(_eligible_message(pii)[1], "nonzero_pii_label")

    def test_stages_tree_disjoint_english_candidates_without_user_identifiers(self):
        root_id = "11111111-1111-4111-8111-111111111111"
        answer_id = "22222222-2222-4222-8222-222222222222"
        synthetic_id = "33333333-3333-4333-8333-333333333333"
        root = _message(root_id, "prompter", "Explain gravity.")
        answer = _message(answer_id, "assistant", "Gravity attracts masses.")
        answer["parent_id"] = root_id
        synthetic = _message(synthetic_id, "assistant", "Synthetic branch.", parent_id=root_id, synthetic=True)
        root["replies"] = [answer, synthetic]
        tree = {
            "message_tree_id": root_id,
            "tree_state": "ready_for_export",
            "prompt": root,
        }
        compressed = gzip.compress(
            (json.dumps(tree, separators=(",", ":")) + "\n").encode("utf-8"),
            mtime=0,
        )
        license_bytes = b"Apache License\nVersion 2.0, January 2004\n"
        readme_bytes = b"license: apache-2.0\nready_for_export trees\n"
        with tempfile.TemporaryDirectory() as directory:
            with patch(
                "aurions_ml.oasst_source_staging._fetch",
                side_effect=[license_bytes, readme_bytes, compressed],
            ) as fetch:
                manifest = stage_oasst1(Path(directory))
            self.assertEqual(
                [call.args[0] for call in fetch.call_args_list],
                [LICENSE_URL, README_URL, TREES_URL],
            )
            split = _split_for_tree(root_id)
            filtered_path = Path(directory) / f"filtered-messages-{split}.jsonl"
            candidate_path = Path(directory) / f"candidates-{split}.jsonl"
            filtered_raw = filtered_path.read_bytes()
            filtered_rows = [json.loads(line) for line in filtered_raw.splitlines()]
            candidates = [json.loads(line) for line in candidate_path.read_text().splitlines()]
            self.assertEqual(len(filtered_rows), 2)
            self.assertEqual(len(candidates), 1)
            self.assertEqual(candidates[0]["expected_output"], "Gravity attracts masses.")
            self.assertEqual(candidates[0]["task"], "Explain gravity.")
            self.assertIn("quality=0.900", candidates[0]["feedback"])
            self.assertEqual(
                candidates[0]["source_content_sha256"],
                hashlib.sha256(filtered_raw).hexdigest(),
            )
            serialized = filtered_raw.decode("utf-8")
            self.assertNotIn("private-user-uuid", serialized)
            self.assertNotIn("private-model-metadata", serialized)
            self.assertNotIn(root_id, serialized)
            self.assertNotIn(answer_id, serialized)
            self.assertNotIn(synthetic_id, serialized)
            self.assertNotIn("synthetic", serialized)
            self.assertEqual(manifest["authorization"]["training_authorized"], False)
            self.assertEqual(manifest["splits"][split]["candidate_record_count"], 1)
            self.assertEqual(manifest["splits"][split]["source_artifact_record_count"], 2)

    def test_non_ready_tree_is_not_exported(self):
        root_id = "11111111-1111-4111-8111-111111111111"
        root = _message(root_id, "prompter", "Do not export this tree.")
        tree = {"message_tree_id": root_id, "tree_state": "aborted_low_grade", "prompt": root}
        compressed = gzip.compress((json.dumps(tree) + "\n").encode("utf-8"), mtime=0)
        with tempfile.TemporaryDirectory() as directory:
            with patch(
                "aurions_ml.oasst_source_staging._fetch",
                side_effect=[
                    b"Apache License\nVersion 2.0",
                    b"license: apache-2.0 ready_for_export",
                    compressed,
                ],
            ):
                manifest = stage_oasst1(Path(directory))
            self.assertEqual(manifest["counts"]["trees_not_ready"], 1)
            self.assertEqual(sum(v["candidate_record_count"] for v in manifest["splits"].values()), 0)


if __name__ == "__main__":
    unittest.main()
