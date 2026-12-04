from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurions_ml.openalex_source_staging import (
    OpenAlexStagingError,
    _project_work,
    stage_openalex,
)


def _topic(name: str):
    return {
        "id": "https://openalex.org/T123",
        "display_name": name,
        "subfield": {"display_name": "Subfield"},
        "field": {"display_name": "Field"},
        "domain": {"display_name": "Domain"},
    }


def _work(index: int):
    return {
        "id": f"https://openalex.org/W{index}",
        "doi": f"https://doi.org/10.1234/example.{index}",
        "title": f"Research work {index}",
        "publication_year": 2020,
        "type": "article",
        "language": "en",
        "cited_by_count": 500 - index,
        "primary_topic": _topic("Research topic"),
        "topics": [_topic("Research topic")],
        "referenced_works": ["https://openalex.org/W1"],
        "open_access": {"is_oa": True, "oa_status": "gold"},
        "primary_location": {"source": {"display_name": "Research Journal"}},
        "is_retracted": False,
    }


class OpenAlexSourceStagingTests(unittest.TestCase):
    def test_projects_metadata_without_abstract_or_author_fields(self):
        record = _project_work(_work(1))
        self.assertIsNotNone(record)
        self.assertNotIn("authorships", record)
        self.assertNotIn("abstract_inverted_index", record)
        self.assertEqual(record["source_name"], "Research Journal")
        self.assertEqual(record["primary_topic"]["domain"], "Domain")

    def test_rejects_retracted_or_incomplete_work(self):
        retracted = _work(1)
        retracted["is_retracted"] = True
        self.assertIsNone(_project_work(retracted))
        incomplete = _work(2)
        incomplete["primary_topic"] = None
        self.assertIsNone(_project_work(incomplete))

    def test_stages_cc0_metadata_and_deduplicates_dois(self):
        results = [_work(index) for index in range(1, 6)]
        duplicate = _work(6)
        duplicate["doi"] = results[0]["doi"]
        results.append(duplicate)
        payload = {
            "meta": {"count": 1000, "cost_usd": 0.0001},
            "results": results,
        }
        with tempfile.TemporaryDirectory() as directory:
            with patch(
                "aurions_ml.openalex_source_staging._fetch",
                return_value=b"# License\\nOpenAlex data is made available under the CC0 license. That means it's in the public domain, and free to use in any way you like.\\nThere is one exception: the MAG Format snapshot is released under ODC-BY.\\n",
            ), patch(
                "aurions_ml.openalex_source_staging._fetch_json",
                return_value=(payload, b'{"results":[]}'),
            ):
                manifest = stage_openalex(Path(directory) / "out", limit=5)
            output = Path(directory) / "out"
            records = [
                json.loads(line)
                for line in (output / "openalex-works.jsonl").read_text().splitlines()
            ]
            self.assertEqual(len(records), 5)
            self.assertEqual(manifest["sample"]["excluded_records"]["duplicate_doi"], 1)
            self.assertFalse(manifest["review_state"]["training_authorized"])
            self.assertTrue((output / "openalex-license-evidence.html").exists())
            self.assertNotIn("abstract_inverted_index", records[0])
            self.assertNotIn("authorships", records[0])

    def test_fails_closed_when_cc0_evidence_is_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch(
                "aurions_ml.openalex_source_staging._fetch",
                return_value=b"<html>Open data under unknown terms.</html>",
            ):
                with self.assertRaisesRegex(OpenAlexStagingError, "did not confirm CC0"):
                    stage_openalex(Path(directory) / "out", limit=5)


if __name__ == "__main__":
    unittest.main()
