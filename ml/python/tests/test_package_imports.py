from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path


class PackageImportTests(unittest.TestCase):
    def test_dataset_utilities_do_not_import_pytorch(self):
        python_root = Path(__file__).resolve().parents[1]
        env = dict(os.environ)
        env["PYTHONPATH"] = str(python_root)
        script = (
            "import sys; "
            "import aurions_ml.candidate_corpus; "
            "import aurions_ml.corpus_quality; "
            "assert 'torch' not in sys.modules"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_model_classes_remain_available_through_lazy_exports(self):
        python_root = Path(__file__).resolve().parents[1]
        env = dict(os.environ)
        env["PYTHONPATH"] = str(python_root)
        script = (
            "from aurions_ml import ByteTokenizer, DecoderConfig, DecoderOnlyTransformer; "
            "assert ByteTokenizer and DecoderConfig and DecoderOnlyTransformer"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
