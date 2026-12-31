from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "format_candidate.py"
SPEC = importlib.util.spec_from_file_location("format_candidate", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load formatter implementation for tests")
FORMAT_CANDIDATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FORMAT_CANDIDATE)


class FormatCandidateTests(unittest.TestCase):
    def test_rejects_requested_path_through_symlinked_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "actual"
            target.mkdir()
            (target / "source.py").write_text("value = 1\n", encoding="utf-8")
            (root / "alias").symlink_to(target, target_is_directory=True)

            with patch.object(FORMAT_CANDIDATE, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "symbolic link"):
                    FORMAT_CANDIDATE.scoped_python_files(["alias/source.py"])


if __name__ == "__main__":
    unittest.main()
