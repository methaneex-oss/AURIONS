from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurions_ml.loc_collection_discovery import (
    LOCDiscoveryError,
    _candidate,
    discover_loc_candidates,
)


def _row(index: int):
    return {
        "item": {
            "id": f"https://www.loc.gov/item/unk{index:08d}/",
            "url": f"https://www.loc.gov/item/unk{index:08d}/",
            "title": f"Historical work {index}",
            "contributor_names": [f"Author {index}, 1880-1930."],
            "contributor": [{"id": f"https://id.loc.gov/authorities/names/n{index}.json"}],
            "date": ["1885"],
            "language": ["eng"],
            "rights": ["Public domain. No restrictions on use."],
        },
        "resources": [{"fulltext_file": f"https://data.labs.loc.gov/books/{index}.txt"}],
    }


class LOCCollectionDiscoveryTests(unittest.TestCase):
    def test_accepts_single_english_public_domain_author_with_lifespan(self):
        candidate, reason = _candidate(_row(1))
        self.assertEqual(reason, "candidate")
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["creator_death_year"], 1930)
        self.assertTrue(candidate["fulltext_url"].endswith(".txt"))

    def test_accepts_actual_loc_metadata_envelope_with_unknown_author_lifespan(self):
        row = {
            "id": "http://www.loc.gov/item/17017123/",
            "number_lccn": ["17017123"],
            "title": 'Spiritual visitors. By the author of "Musings of an invalid."',
            "contributor": ["townsend, frederic"],
            "date": "1854",
            "dates": ["1854-01-01T00:00:00Z"],
            "language": ["english"],
            "resources": [{
                "djvu_text_file": "https://tile.loc.gov/storage-services/public/gdcmassbookdig/spiritualvisitor00town/spiritualvisitor00town_djvu.txt"
            }],
            "item": {
                "title": 'Spiritual visitors. By the author of "Musings of an invalid."',
                "call_number": "PR",
                "contributors": [],
            },
        }
        candidate, reason = _candidate(row)
        self.assertEqual(reason, "candidate")
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["publication_year"], 1854)
        self.assertEqual(candidate["creator_name"], "townsend, frederic")
        self.assertIsNone(candidate["creator_death_year"])
        self.assertEqual(candidate["creator_lifespan_status"], "authority_lookup_required")

    def test_rejects_late_death_multiple_creators_and_non_english(self):
        late = _row(1)
        late["item"]["contributor_names"] = ["Author, 1880-1960."]
        self.assertEqual(_candidate(late)[1], "author_death_after_nigeria_cutoff")
        multiple = _row(2)
        multiple["item"]["contributor_names"].append("Second Author, 1880-1930.")
        self.assertEqual(_candidate(multiple)[1], "not_single_known_author")
        french = _row(3)
        french["item"]["language"] = ["fre"]
        self.assertEqual(_candidate(french)[1], "not_english")

    def test_discovers_metadata_candidates_without_downloading_text(self):
        metadata = json.dumps([_row(index) for index in range(1, 6)]).encode("utf-8")
        manifest = json.dumps({"files": []}).encode("utf-8")
        readme = b"<html>Collection books are public domain and free to use and reuse.</html>"
        with tempfile.TemporaryDirectory() as directory:
            with patch(
                "aurions_ml.loc_collection_discovery._fetch",
                side_effect=[metadata, manifest, readme],
            ):
                result = discover_loc_candidates(Path(directory) / "out", limit=10)
            output = Path(directory) / "out"
            candidates = [
                json.loads(line)
                for line in (output / "loc-book-candidates.jsonl").read_text().splitlines()
            ]
            self.assertEqual(len(candidates), 5)
            self.assertFalse(result["review_state"]["training_authorized"])
            self.assertEqual(result["review_state"]["text_acquisition"], "not_started")
            self.assertTrue((output / "loc-collection-readme.html").exists())


if __name__ == "__main__":
    unittest.main()
