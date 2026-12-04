from __future__ import annotations

import unittest

from aurions_ml.loc_source_acquisition import (
    LOCSourceAcquisitionError,
    clean_ocr_text,
    validate_metadata,
)


def _metadata():
    return {
        "schema_version": "aurions.loc-item-preflight.v1",
        "requested_lccn": "unk83015035",
        "response_sha256": "a" * 64,
        "content_downloaded": False,
        "training_authorized": False,
        "item_record": {
            "id": "http://www.loc.gov/item/unk83015035/",
            "title": "Thomas Jefferson,",
            "date": "1884",
            "contributor_names": ["Morse, John Torrey, 1840-1937."],
            "language": ["english"],
            "partof": [{"title": "selected digitized books"}],
            "rights": [
                "<p>The books in this collection are in the public domain and are free to use and reuse.</p>"
            ],
        },
        "resources": [{
            "fulltext_file": (
                "https://tile.loc.gov/storage-services/public/gdcmassbookdig/"
                "thomasjefferson03mors/thomasjefferson03mors.text.txt"
            )
        }],
    }


class LOCSourceAcquisitionTests(unittest.TestCase):
    def test_metadata_gate_accepts_only_the_reviewed_public_item(self):
        item, rights = validate_metadata(_metadata())
        self.assertEqual(item["title"], "Thomas Jefferson,")
        self.assertIn("public domain", rights.casefold())

    def test_metadata_gate_rejects_creator_or_rights_mismatch(self):
        metadata = _metadata()
        metadata["item_record"]["contributor_names"] = ["Unknown contributor"]
        with self.assertRaisesRegex(LOCSourceAcquisitionError, "creator list"):
            validate_metadata(metadata)

        metadata = _metadata()
        metadata["item_record"]["rights"] = ["All rights reserved."]
        with self.assertRaisesRegex(LOCSourceAcquisitionError, "rights statement"):
            validate_metadata(metadata)

    def test_cleaner_removes_only_pinned_front_matter_and_index(self):
        body = (
            "The historical account describes the political events and the people involved. "
            "It provides evidence, context, and commentary in complete English sentences. "
        ) * 80
        raw = (
            "OCR COVER NOISE AND BAD CONTENTS\n"
            "THOMAS JEFFERSON.\n\nCHAPTER I.\nYOUTH.\n"
            + body
            + "\nINDEX.\n"
            + "ADAMS, John; Jefferson, Thomas; Washington, George.\n"
        ).encode("utf-8")
        cleaned, metrics = clean_ocr_text(raw)
        value = cleaned.decode("utf-8")
        self.assertTrue(value.startswith("THOMAS JEFFERSON.\n\nCHAPTER I.\nYOUTH."))
        self.assertNotIn("OCR COVER NOISE", value)
        self.assertNotIn("\nINDEX.", value)
        self.assertEqual(metrics["excluded_prefix_characters"], len("OCR COVER NOISE AND BAD CONTENTS\n"))
        self.assertEqual(metrics["windows_alpha_below_0_85"], 0)
        self.assertEqual(metrics["clean_sha256"], __import__("hashlib").sha256(cleaned).hexdigest())


    def test_cleaner_keeps_text_when_index_heading_is_not_reliably_detected(self):
        body = (
            "The historical account describes the political events and the people involved. "
            "It provides evidence, context, and commentary in complete English sentences. "
        ) * 80
        raw = ("THOMAS JEFFERSON.\\n\\nCHAPTER I.\\nYOUTH.\\n" + body).encode("utf-8")
        cleaned, metrics = clean_ocr_text(raw)
        self.assertIn("commentary in complete English sentences", cleaned.decode("utf-8"))
        self.assertFalse(metrics["index_removed"])
        self.assertEqual(metrics["excluded_index_characters"], 0)

    def test_cleaner_fails_closed_when_structural_markers_are_missing(self):
        with self.assertRaisesRegex(LOCSourceAcquisitionError, "first-chapter marker"):
            clean_ocr_text(b"Unstructured OCR content without the reviewed book markers")


if __name__ == "__main__":
    unittest.main()
