from __future__ import annotations

import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurions_ml.loc_source_inspection import (
    LOCInspectionError,
    fetch_item_metadata,
    inspect_local_metadata,
)


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


class LOCSourceInspectionTests(unittest.TestCase):
    def test_metadata_preflight_fingerprints_record_without_content_download(self):
        payload = {
            "item": {
                "id": "http://www.loc.gov/item/unk83015035/",
                "title": "Thomas Jefferson,",
                "contributor_names": ["Morse, John Torrey, 1840-1937."],
                "date": "1884",
                "language": ["english"],
                "library_of_congress_control_number": "unk83015035",
            },
            "resources": [{"url": "https://www.loc.gov/resource/example/", "files": []}],
        }
        raw = json.dumps(payload).encode("utf-8")
        with patch(
            "aurions_ml.loc_source_inspection.urlopen",
            return_value=_Response(raw),
        ) as mocked:
            result = fetch_item_metadata("unk83015035")
        self.assertEqual(result["requested_lccn"], "unk83015035")
        self.assertEqual(result["response_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertTrue(result["metadata_only"])
        self.assertFalse(result["content_downloaded"])
        self.assertFalse(result["training_authorized"])
        self.assertEqual(result["item_record"]["title"], "Thomas Jefferson,")
        self.assertEqual(len(result["resources"]), 1)
        self.assertEqual(mocked.call_count, 1)
        request = mocked.call_args.args[0]
        self.assertTrue(request.full_url.endswith("/item/unk83015035/?fo=json"))


    def test_inspects_previously_downloaded_metadata_without_network(self):
        payload = {
            "item": {
                "id": "http://www.loc.gov/item/unk83015035/",
                "title": "Thomas Jefferson,",
                "library_of_congress_control_number": "unk83015035",
            },
            "resources": [],
        }
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "loc-item.json"
            source.write_text(json.dumps(payload), encoding="utf-8")
            with patch("aurions_ml.loc_source_inspection.urlopen") as mocked:
                result = inspect_local_metadata(source, "unk83015035")
            mocked.assert_not_called()
        self.assertEqual(result["item_record"]["title"], "Thomas Jefferson,")
        self.assertTrue(result["api_url"].startswith("local-file:"))
        self.assertFalse(result["content_downloaded"])

    def test_rejects_invalid_item_identifier_before_network(self):
        with patch("aurions_ml.loc_source_inspection.urlopen") as mocked:
            with self.assertRaises(LOCInspectionError):
                fetch_item_metadata("../private")
        mocked.assert_not_called()

    def test_rejects_response_for_different_item(self):
        raw = json.dumps({"item": {"id": "https://www.loc.gov/item/different/"}}).encode("utf-8")
        with patch(
            "aurions_ml.loc_source_inspection.urlopen",
            return_value=_Response(raw),
        ):
            with self.assertRaisesRegex(LOCInspectionError, "does not match"):
                fetch_item_metadata("unk83015035")

    def test_rejects_non_json_response(self):
        with patch(
            "aurions_ml.loc_source_inspection.urlopen",
            return_value=_Response(b"not-json"),
        ):
            with self.assertRaisesRegex(LOCInspectionError, "valid UTF-8 JSON"):
                fetch_item_metadata("unk83015035")


if __name__ == "__main__":
    unittest.main()
