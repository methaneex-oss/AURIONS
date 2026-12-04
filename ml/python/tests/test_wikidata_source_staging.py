from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurions_ml.wikidata_source_staging import (
    _extract_qids,
    _is_human,
    _referenced_claims,
    stage_wikidata,
)


def _statement(target: str):
    return {
        "rank": "normal",
        "mainsnak": {"datavalue": {"value": {"id": target}}},
        "references": [{"snaks": {"P854": {"datavalue": {"value": "https://example.org/source"}}}}],
    }


class WikidataSourceStagingTests(unittest.TestCase):
    def test_extracts_only_valid_qids_and_respects_limit(self):
        payload = {
            "results": {
                "bindings": [
                    {"item": {"value": "http://www.wikidata.org/entity/Q42"}},
                    {"item": {"value": "http://www.wikidata.org/entity/not-an-id"}},
                    {"item": {"value": "http://www.wikidata.org/entity/Q123"}},
                ]
            }
        }
        self.assertEqual(_extract_qids(payload, 1), ["Q42"])
        self.assertEqual(_extract_qids(payload, 5), ["Q42", "Q123"])

    def test_excludes_human_entities_and_unreferenced_or_deprecated_claims(self):
        human = {"claims": {"P31": [_statement("Q5")]}}
        self.assertTrue(_is_human(human))
        claims, total = _referenced_claims({
            "claims": {
                "P31": [_statement("Q5"), {"rank": "deprecated", "references": [_statement("Q1")]}],
                "P17": [{"rank": "normal", "references": []}],
            }
        })
        self.assertEqual(total, 3)
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["property_id"], "P31")

    def test_stages_only_cc0_referenced_structured_entities(self):
        qids = [f"Q{index}" for index in range(1, 6)]
        sparql = {
            "results": {
                "bindings": [
                    {"item": {"value": f"http://www.wikidata.org/entity/{qid}"}}
                    for qid in qids
                ]
            }
        }
        entities = {}
        for qid in qids:
            entities[qid] = {
                "id": qid,
                "labels": {"en": {"value": f"Entity {qid}"}},
                "descriptions": {"en": {"value": "A test structured entity"}},
                "claims": {
                    "P31": [_statement("Q1")],
                    "P17": [_statement("Q2")],
                    "P36": [_statement("Q3")],
                },
            }
        with tempfile.TemporaryDirectory() as directory:
            with patch(
                "aurions_ml.wikidata_source_staging._fetch",
                return_value=b"Wikidata structured data is released under CC0.",
            ), patch(
                "aurions_ml.wikidata_source_staging._fetch_json",
                side_effect=[
                    (sparql, b'{"sparql":"response"}'),
                    ({"entities": entities}, b'{"entities":"response"}'),
                ],
            ):
                manifest = stage_wikidata(Path(directory) / "out", limit=5)
            output = Path(directory) / "out"
            records = [
                json.loads(line)
                for line in (output / "wikidata-structured.jsonl").read_text().splitlines()
            ]
            self.assertEqual(len(records), 5)
            self.assertEqual(manifest["sample"]["referenced_claim_count"], 15)
            self.assertFalse(manifest["review_state"]["training_authorized"])
            self.assertTrue((output / "wikidata-license-source.txt").exists())


if __name__ == "__main__":
    unittest.main()
